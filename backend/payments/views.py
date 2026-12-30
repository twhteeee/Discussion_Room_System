import logging
from datetime import timedelta

import stripe
from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from bookings.models import Booking
from bookings.services import expire_unpaid

from . import services
from .gateways import GatewayError
from .models import Payment

logger = logging.getLogger(__name__)


class Unavailable(APIException):
    status_code = 503
    default_detail = "The payment service does not answer. Please try again in a moment."


class PayView(APIView):
    def post(self, request, pk):
        get_object_or_404(Booking, pk=pk, user=request.user)
        expire_unpaid()
        # Come back to the address the student uses now (localhost or the laptop's IP).
        # Django's CSRF check only lets our own addresses through.
        site = request.headers.get("Origin") or settings.FRONTEND_URL
        try:
            url = services.start_payment(pk, site)
        except GatewayError as error:
            logger.error("Payment could not be started: %s", error)
            raise Unavailable
        if url is None:
            raise ValidationError({"detail": "This booking is not waiting for payment."})
        return Response({"url": url})


class CheckPaymentView(APIView):
    """The student came back from GrabPay. The answer comes from Stripe, never from the address bar."""

    def post(self, request, pk):
        payment = get_object_or_404(Payment, pk=pk, booking__user=request.user)
        try:
            payment = services.check_payment(payment)
        except GatewayError as error:
            logger.warning("Payment %s could not be checked: %s", pk, error)
        booking = Booking.objects.get(pk=payment.booking_id)
        return Response({"status": payment.status, "booking": booking.pk, "booking_status": booking.status})


class StripeWebhookView(APIView):
    """Stripe tells us that something changed. The signature proves that the message is from Stripe."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        if not settings.STRIPE_WEBHOOK_SECRET:
            raise Http404
        try:
            event = stripe.Webhook.construct_event(request.body, request.headers.get("Stripe-Signature", ""),
                                                   settings.STRIPE_WEBHOOK_SECRET)
        except (ValueError, stripe.SignatureVerificationError):
            raise ValidationError({"detail": "Bad signature."})
        about, is_refund = event.data.object, event.type.startswith("refund.")
        if is_refund or event.type.startswith("payment_intent."):
            payment = Payment.objects.filter(gateway_ref=about.payment_intent if is_refund else about.id).first()
            if payment and is_refund:
                services.update_refund(payment.pk)
            elif payment:
                try:
                    services.check_payment(payment)
                except GatewayError:
                    raise Unavailable           # Stripe sends the message again later
        return Response({"received": True})


class MockPaymentView(APIView):
    """The pretend payment page. It does not exist when a real gateway is used."""

    def get_payment(self, request, ref):
        if settings.PAYMENT_GATEWAY != "mock":
            raise Http404
        return get_object_or_404(Payment.objects.select_related("booking__room"),
                                 gateway_ref=ref, booking__user=request.user)

    def get(self, request, ref):
        payment = self.get_payment(request, ref)
        return Response({"amount": str(payment.amount), "status": payment.status,
                         "room": payment.booking.room.name,
                         "pay_before": payment.booking.created_at + timedelta(minutes=settings.PAYMENT_MINUTES)})

    def post(self, request, ref):
        self.get_payment(request, ref)
        expire_unpaid()
        payment = services.record_result(ref, paid=request.data.get("paid") is True, raw={"mock": True})
        return Response({"status": payment.status})
