"""Everything that changes a deposit. Always lock the booking first, then the payment."""
import logging

from django.db import transaction
from django.utils import timezone

from bookings.models import Booking

from .gateways import GatewayError, get_gateway
from .models import Payment

logger = logging.getLogger(__name__)
Status = Payment.Status


@transaction.atomic
def start_payment(booking_id):
    """Return the url where the student pays, or None if the booking is not waiting for payment."""
    booking = Booking.objects.select_for_update(of=("self",)).select_related("room").get(pk=booking_id)
    if booking.status != Booking.Status.PENDING_PAYMENT:
        return None
    # Every attempt is a new row, so money paid on an older payment page is still recognised (and refunded)
    cancel_unpaid(booking)
    payment = Payment.objects.create(booking=booking, amount=booking.room.deposit_amount)
    payment.gateway_ref, url = get_gateway().create_checkout(payment)
    payment.save(update_fields=["gateway_ref"])
    return url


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
    """Send every pending refund to the gateway. Failed ones stay pending and are tried again next time."""
    done = 0
    for pk in list(Payment.objects.filter(status=Status.REFUND_PENDING).values_list("pk", flat=True)):
        with transaction.atomic():
            payment = Payment.objects.select_for_update().get(pk=pk)
            if payment.status != Status.REFUND_PENDING:
                continue
            try:
                get_gateway().refund(payment)
            except GatewayError as error:
                logger.warning("Refund of payment %s failed, will retry: %s", pk, error)
                continue
            payment.status = Status.REFUNDED
            payment.refunded_at = timezone.now()
            payment.save(update_fields=["status", "refunded_at"])
            done += 1
    return done
