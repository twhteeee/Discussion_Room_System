"""Everything that changes a deposit. Always lock the booking first, then the payment."""
import logging

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from bookings.models import Booking

from .gateways import GatewayError, RefundFailed, StripeGateway, gateway_of, get_gateway
from .models import Payment

logger = logging.getLogger(__name__)
Status = Payment.Status


def start_payment(booking_id, site=None):
    """Return the url where the student pays, or None if the booking is not waiting for payment.
    `site` is the address of the website the student comes back to."""
    gateway = get_gateway()
    with transaction.atomic():
        booking = Booking.objects.select_for_update(of=("self",)).select_related("room").get(pk=booking_id)
        if booking.status != Booking.Status.PENDING_PAYMENT:
            return None
        # Every attempt is a new row, so money paid on an older payment page is still recognised (and refunded)
        cancel_unpaid(booking)
        payment = Payment.objects.create(booking=booking, amount=booking.room.deposit_amount, method=gateway.method)
    # Not inside the transaction: other students should not wait for the gateway
    try:
        ref, url = gateway.create_checkout(payment, site or settings.FRONTEND_URL)
    except GatewayError:
        Payment.objects.filter(pk=payment.pk).update(status=Status.FAILED)
        raise
    Payment.objects.filter(pk=payment.pk).update(gateway_ref=ref)
    return url


def check_payment(payment):
    """Ask the gateway whether the student has paid, and save the answer."""
    if payment.gateway_ref and payment.status in (Status.PENDING, Status.FAILED):
        gateway = gateway_of(payment)
        paid = gateway.check(payment)
        if paid is not None:
            return record_result(payment.gateway_ref, paid, raw={"paid": paid})
        if payment.status == Status.FAILED:
            gateway.close(payment)
    return payment


def check_payments():
    """Find payments whose answer never reached us, and close those nobody should pay any more."""
    unsure = Q(status=Status.PENDING) | Q(status=Status.FAILED, raw_response__isnull=True)
    for payment in Payment.objects.filter(unsure, method=StripeGateway.method, gateway_ref__isnull=False):
        try:
            check_payment(payment)
        except GatewayError as error:
            logger.warning("Payment %s could not be checked, will retry: %s", payment.pk, error)


@transaction.atomic
def record_result(gateway_ref, paid, raw=None):
    """Save the gateway's answer. Safe to call twice with the same answer."""
    booking_id = Payment.objects.values_list("booking_id", flat=True).get(gateway_ref=gateway_ref)
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    payment = Payment.objects.select_for_update().get(gateway_ref=gateway_ref)
    # FAILED can still become SUCCESS: the student may pay just after the booking expired
    if payment.status not in (Status.PENDING, Status.FAILED):
        return payment

    payment.raw_response = raw
    if not paid:
        payment.status = Status.FAILED
    else:
        payment.status = Status.SUCCESS
        payment.paid_at = timezone.now()
        if booking.status == Booking.Status.PENDING_PAYMENT:
            booking.status = Booking.Status.CONFIRMED
            booking.save(update_fields=["status", "updated_at"])
        else:                               # paid too late: the room is no longer held, give the money back
            payment.status = Status.REFUND_PENDING
    payment.save()
    return payment


def cancel_unpaid(booking):
    booking.payments.filter(status=Status.PENDING).update(status=Status.FAILED)


def request_refund(booking):
    """Mark the deposit for refund. process_refunds() then asks the gateway."""
    return booking.payments.filter(status__in=[Status.SUCCESS, Status.FORFEITED]).update(status=Status.REFUND_PENDING)


def forfeit(booking):
    return booking.payments.filter(status=Status.SUCCESS).update(status=Status.FORFEITED)


def undo_forfeit(booking):
    return booking.payments.filter(status=Status.FORFEITED).update(status=Status.SUCCESS)


def process_refunds():
    """Send every pending refund to the gateway. Unfinished ones stay pending and are asked again next time."""
    pending = list(Payment.objects.filter(status=Status.REFUND_PENDING).values_list("pk", flat=True))
    return sum(update_refund(pk) for pk in pending)


@transaction.atomic
def update_refund(pk):
    """Start the refund, or ask how it is going. Return True if the money is back now."""
    payment = Payment.objects.select_for_update().get(pk=pk)
    # REFUNDED is asked too: the wallet can still reject a refund afterwards
    if payment.status not in (Status.REFUND_PENDING, Status.REFUNDED):
        return False
    try:
        done = gateway_of(payment).refund(payment)
    except GatewayError as error:
        logger.warning("Refund of payment %s failed, will retry: %s", pk, error)
        return False
    except RefundFailed as error:
        logger.error("Refund of payment %s was rejected: %s", pk, error)
        payment.status = Status.REFUND_FAILED
        payment.refunded_at = None
        payment.save(update_fields=["status", "refunded_at"])
        return False
    if done and payment.status == Status.REFUND_PENDING:
        payment.status = Status.REFUNDED
        payment.refunded_at = timezone.now()
        payment.save(update_fields=["status", "refunded_at"])
    return done
