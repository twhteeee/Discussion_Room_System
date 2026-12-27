from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from bookings.models import Booking
from bookings.services import expire_unpaid

from . import services
from .models import Payment


class PayView(APIView):
    def post(self, request, pk):
        get_object_or_404(Booking, pk=pk, user=request.user)
        expire_unpaid()
        url = services.start_payment(pk)
        if url is None:
            raise ValidationError({"detail": "This booking is not waiting for payment."})
        return Response({"url": url})


class MockPaymentView(APIView):
    """The pretend Touch 'n Go page. It does not exist when a real gateway is used."""

    def get_payment(self, request, ref):
        if settings.PAYMENT_GATEWAY != "mock":
            raise Http404
        return get_object_or_404(Payment.objects.select_related("booking__room"),
                                 gateway_ref=ref, booking__user=request.user)

    def get(self, request, ref):
        payment = self.get_payment(request, ref)
        return Response({"amount": str(payment.amount), "status": payment.status,
                         "room": payment.booking.room.name})

    def post(self, request, ref):
        self.get_payment(request, ref)
        expire_unpaid()
        payment = services.record_result(ref, paid=request.data.get("paid") is True, raw={"mock": True})
        return Response({"status": payment.status})
