"""The booking rules: booking, cancelling, check-in at the door and settling the deposit."""
import functools
import logging
import random
import threading
from datetime import datetime, time, timedelta
from time import monotonic, sleep

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import OperationalError, connection, transaction
from django.utils import timezone

from payments import services as payments
from rooms.models import Camera, Room

from . import rubbish
from .models import AccessLog, Booking, Inspection

logger = logging.getLogger(__name__)
Status = Booking.Status
Result = Inspection.Result
PI_SILENT = timedelta(minutes=2)      # a working Pi contacts the server every 30 seconds


class BookingError(Exception):
    """A rule was broken. The message is shown to the student."""


def retry_deadlock(function):
    """MySQL stops one of two transactions that wait for each other. Nothing was saved, so it can simply run again."""
    @functools.wraps(function)
    def run(*args, **kwargs):
        for attempt in range(4):
            try:
                return function(*args, **kwargs)
            except OperationalError as error:
                if error.args[0] != 1213 or attempt == 3 or connection.in_atomic_block:
                    raise
                sleep(random.uniform(0.02, 0.1) * (attempt + 1))
    return run


# ---------- booking ----------
def lock_for_booking(user_ids, room_ids):
    """Everyone who books or changes a booking waits here for the same student or room, so two people cannot pass the
    overlap check together. Always students first and in this order, to avoid deadlocks. Needs a transaction."""
    list(get_user_model().objects.select_for_update().filter(pk__in=user_ids).order_by("pk").values_list("pk"))
    return list(Room.objects.select_for_update().filter(pk__in=room_ids).order_by("pk"))


def expire_unpaid(now=None):
    """Free the rooms held by bookings that were not paid in time."""
    now = now or timezone.now()
    limit = now - timedelta(minutes=settings.PAYMENT_MINUTES)
    late = Booking.objects.filter(status=Status.PENDING_PAYMENT, created_at__lte=limit)
    for pk in list(late.values_list("pk", flat=True)):
        with transaction.atomic():
            booking = Booking.objects.select_for_update().get(pk=pk)
            if booking.status == Status.PENDING_PAYMENT:
                _set_status(booking, Status.EXPIRED)
                payments.cancel_unpaid(booking)


def day_slots(room, day, now=None):
    """Every one-hour slot of the day and whether it can be booked."""
    now = now or timezone.now()
    tz = timezone.get_default_timezone()
    first = datetime.combine(day, time(settings.OPEN_HOUR), tzinfo=tz)
    last = datetime.combine(day, time(settings.CLOSE_HOUR), tzinfo=tz)
    taken = list(Booking.objects.filter(room=room, status__in=Booking.ACTIVE_STATUSES,
                                        start_time__lt=last, end_time__gt=first)
                 .values_list("start_time", "end_time"))
    slots = []
    start = first
    while start < last:
        end = start + timedelta(hours=1)
        free = start > now and not any(s < end and e > start for s, e in taken)
        slots.append({"start": start, "end": end, "available": free})
        start = end
    return slots


def _check_times(start, end, now):
    start, end = timezone.localtime(start), timezone.localtime(end)
    if any(t.minute or t.second or t.microsecond for t in (start, end)):
        raise BookingError("Bookings start and end on the hour.")
    if start <= now:
        raise BookingError("Choose a time in the future.")
    if end <= start:
        raise BookingError("End time must be after start time.")
    if end - start > timedelta(hours=settings.MAX_BOOKING_HOURS):
        raise BookingError(f"You can book at most {settings.MAX_BOOKING_HOURS} hours.")
    if start.date() != end.date() or start.hour < settings.OPEN_HOUR or end.hour > settings.CLOSE_HOUR:
        raise BookingError(f"Rooms are open from {settings.OPEN_HOUR}:00 to {settings.CLOSE_HOUR}:00.")
    if start.date() > timezone.localdate(now) + timedelta(days=settings.MAX_DAYS_AHEAD):
        raise BookingError(f"You can book at most {settings.MAX_DAYS_AHEAD} days ahead.")


@retry_deadlock
def create_booking(user, room_id, start, end, now=None):
    now = now or timezone.now()
    if not user.face_embeddings.filter(consent_given=True).exists():
        raise BookingError("Register your face before booking.")
    _check_times(start, end, now)
    expire_unpaid(now)
    taken = BookingError("This room is already booked for the selected time.")
    if Booking.has_overlap(room_id, start, end):
        raise taken                    # the quick answer when many want the same slot; the real check is below
    with transaction.atomic():
        room = next((r for r in lock_for_booking([user.pk], [room_id]) if r.is_active), None)
        if room is None:
            raise BookingError("This room is not available.")
        if Booking.has_overlap(room.pk, start, end):
            raise taken
        if Booking.objects.filter(user=user, status__in=Booking.ACTIVE_STATUSES,
                                  start_time__lt=end, end_time__gt=start).exists():
            raise BookingError("You already have a booking at this time.")
        return Booking.objects.create(user=user, room=room, start_time=start, end_time=end)


@retry_deadlock
@transaction.atomic
def cancel_booking(booking_id, now=None):
    """Cancelling before the start time returns the full deposit."""
    now = now or timezone.now()
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    if booking.status not in (Status.PENDING_PAYMENT, Status.CONFIRMED) or booking.start_time <= now:
        raise BookingError("This booking can no longer be cancelled.")
    payments.cancel_unpaid(booking)
    payments.request_refund(booking)
    _set_status(booking, Status.CANCELLED)
    return booking


def _set_status(booking, status):
    booking.status = status
    booking.save(update_fields=["status", "updated_at"])


# ---------- door ----------
def access_from(booking):
    """The door opens 10 minutes early, but never while the previous booking is still running."""
    early = booking.start_time - timedelta(minutes=settings.EARLY_ENTRY_MINUTES)
    previous_end = (Booking.objects.filter(room_id=booking.room_id, status__in=Booking.ACTIVE_STATUSES,
                                           end_time__gt=early, end_time__lte=booking.start_time)
                    .order_by("-end_time").values_list("end_time", flat=True).first())
    return max(early, previous_end) if previous_end else early


@transaction.atomic
def record_scan(room, scan):
    """Save one face scan sent by the Pi. `scan` is the validated data of ScanSerializer.
    The Pi may send the same scan twice, so event_id decides whether it is new."""
    booking = None
    if scan.get("booking_id"):
        booking = (Booking.objects.select_for_update()
                   .filter(pk=scan["booking_id"], room=room, user_id=scan.get("user_id")).first())
    granted = scan["granted"] and booking is not None
    log, created = AccessLog.objects.get_or_create(event_id=scan["event_id"], defaults={
        "room": room,
        "camera": Camera.objects.filter(room=room, kind=Camera.Kind.DOOR).first(),
        "user_id": booking.user_id if booking else _existing_user_id(scan.get("user_id")),
        "booking": booking,
        "result": AccessLog.Result.GRANTED if granted else AccessLog.Result.DENIED,
        "door": scan["door"],
        "reason": scan["reason"],
        "confidence": scan.get("confidence"),
        "scanned_at": scan["scanned_at"],
    })
    if created and granted:
        _check_in(booking, scan["scanned_at"])
    return log


def _existing_user_id(user_id):
    return user_id if user_id and get_user_model().objects.filter(pk=user_id).exists() else None


def _check_in(booking, scanned_at):
    # Arriving counts even if the lock failed, so the student is not punished for a broken door
    if not access_from(booking) - timedelta(minutes=1) <= scanned_at <= booking.end_time:
        return
    if booking.status == Status.CONFIRMED:
        _set_status(booking, Status.CHECKED_IN)
    elif booking.status == Status.NO_SHOW:      # the Pi was offline and the scan arrived late
        payments.undo_forfeit(booking)
        _set_status(booking, Status.COMPLETED)
        settle(booking)


# ---------- after the session ----------
def finish_bookings(now=None):
    """Close the sessions that have ended. Run by process_bookings and when a student opens their bookings."""
    now = now or timezone.now()
    timeout = timedelta(minutes=settings.INSPECTION_TIMEOUT_MINUTES)
    ended = Booking.objects.filter(end_time__lte=now, status__in=[Status.CONFIRMED, Status.CHECKED_IN])
    for pk in list(ended.values_list("pk", flat=True)):
        with transaction.atomic():
            booking = Booking.objects.select_for_update(of=("self",)).select_related("room").get(pk=pk)
            if booking.status == Status.CHECKED_IN:
                _set_status(booking, Status.COMPLETED)
            elif booking.status == Status.CONFIRMED:
                # No check-in, no refund. If the Pi was offline and did open the door, its late scan corrects this
                payments.forfeit(booking)
                _set_status(booking, Status.NO_SHOW)
                device = getattr(booking.room, "device", None)
                if not (device and device.last_seen and device.last_seen >= booking.end_time - PI_SILENT):
                    _ask_admin(booking, "No check-in, but the Pi was offline, so the door may not have worked.")

    silent = Booking.objects.filter(status=Status.COMPLETED, end_time__lte=now - timeout,
                                    payments__status="SUCCESS").exclude(inspection__result__in=[
                                        Result.CLEAN, Result.DIRTY, Result.UNSURE])
    for booking in silent.distinct():
        _ask_admin(booking, "No photo was received after the session.")


_tidy = {"lock": threading.Lock(), "last": 0.0}


def tidy():
    """Close old bookings before a page is shown. With many visitors, only one of them does it every few seconds."""
    if monotonic() - _tidy["last"] < settings.TIDY_SECONDS or not _tidy["lock"].acquire(blocking=False):
        return
    try:
        _tidy["last"] = monotonic()
        expire_unpaid()
        finish_bookings()
    except OperationalError:
        logger.exception("Old bookings could not be closed, process_bookings tries again")
    finally:
        _tidy["lock"].release()


def _ask_admin(booking, note):
    Inspection.objects.update_or_create(booking=booking, defaults={"result": Result.UNSURE, "note": note})


def save_photo(booking, moment, photo):
    """Store a room photo ("before" or "after"). The "after" photo starts the rubbish check."""
    with transaction.atomic():
        Booking.objects.select_for_update().get(pk=booking.pk)
        inspection, _ = Inspection.objects.get_or_create(booking=booking)
        field = getattr(inspection, f"{moment}_photo")
        if field or inspection.result in (Result.CLEAN, Result.DIRTY):
            return inspection                   # the Pi sent it twice, or an admin already decided
        field.save(f"{booking.pk}_{moment}.jpg", photo, save=False)
        inspection.save(update_fields=[f"{moment}_photo"])
    if moment != "after":
        return inspection

    verdict = rubbish.check(inspection.before_photo, inspection.after_photo)
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking.pk)
        inspection.refresh_from_db()
        if inspection.reviewed_by_id is None:
            for name, value in verdict.items():
                setattr(inspection, name, value)
            inspection.decided_at = None if inspection.result == Result.UNSURE else timezone.now()
            inspection.save()
            settle(booking)
    return inspection


def settle(booking):
    """Return or keep the deposit according to the inspection. Safe to call more than once."""
    inspection = Inspection.objects.filter(booking=booking).first()
    if inspection is None:
        return
    if booking.status == Status.NO_SHOW and inspection.reviewed_by_id is None:
        return                                  # only an admin can refund a no-show
    if inspection.result == Result.CLEAN:
        payments.request_refund(booking)
    elif inspection.result == Result.DIRTY:
        payments.forfeit(booking)


@transaction.atomic
def review(inspection_id, admin, clean):
    """An admin decides. A forfeited deposit can still be refunded, but not the other way round."""
    booking_id = Inspection.objects.values_list("booking_id", flat=True).get(pk=inspection_id)
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    inspection = Inspection.objects.get(pk=inspection_id)
    if not booking.payments.filter(status__in=["SUCCESS", "FORFEITED"]).exists():
        raise BookingError("There is no deposit left to decide on.")
    if booking.status not in (Status.COMPLETED, Status.NO_SHOW):
        raise BookingError("The session has not finished yet.")
    inspection.result = Result.CLEAN if clean else Result.DIRTY
    inspection.reviewed_by = admin
    inspection.decided_at = timezone.now()
    inspection.save()
    settle(booking)
    return inspection


def delete_old_photos(now=None):
    """Personal data is only kept for a limited time (PDPA)."""
    limit = (now or timezone.now()) - timedelta(days=settings.PHOTO_KEEP_DAYS)
    for log in AccessLog.objects.filter(timestamp__lt=limit).exclude(snapshot=""):
        log.snapshot.delete()
    for inspection in Inspection.objects.filter(created_at__lt=limit):
        for photo in (inspection.before_photo, inspection.after_photo):
            if photo:
                photo.delete()
