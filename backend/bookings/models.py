import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from rooms.models import Camera, Room


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pending payment"
        CONFIRMED = "CONFIRMED", "Confirmed"          # deposit paid
        CHECKED_IN = "CHECKED_IN", "Checked in"       # face recognised, door opened
        COMPLETED = "COMPLETED", "Completed"          # session ended, see Inspection for the deposit
        CANCELLED = "CANCELLED", "Cancelled"
        NO_SHOW = "NO_SHOW", "No show"                # never came, deposit forfeited
        EXPIRED = "EXPIRED", "Expired"                # did not pay in time

    # Statuses that "hold" the room, so no one else can book that time
    ACTIVE_STATUSES = [Status.PENDING_PAYMENT, Status.CONFIRMED, Status.CHECKED_IN]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="bookings")
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_PAYMENT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_time"]
        indexes = [
            models.Index(fields=["room", "start_time", "end_time"]),
            models.Index(fields=["status", "end_time"]),       # finding unpaid and finished bookings stays fast
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="booking_end_after_start",
            )
        ]

    def __str__(self):
        return f"{self.room.name} | {self.user.email} | {self.start_time:%d %b %Y %H:%M}"

    @classmethod
    def has_overlap(cls, room_id, start_time, end_time, exclude_pk=None):
        """True if the room already has an active booking that overlaps this time."""
        qs = cls.objects.filter(
            room_id=room_id,
            status__in=cls.ACTIVE_STATUSES,
            start_time__lt=end_time,
            end_time__gt=start_time,
        )
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        return qs.exists()

    def clean(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError("End time must be after start time.")
        if self.room_id and self.start_time and self.end_time and self.status in self.ACTIVE_STATUSES:
            if Booking.has_overlap(self.room_id, self.start_time, self.end_time, exclude_pk=self.pk):
                raise ValidationError("This room is already booked for the selected time.")


class AccessLog(models.Model):
    """Every time someone tries to open a door (recorded by the Raspberry Pi)."""
    class Result(models.TextChoices):
        GRANTED = "GRANTED", "Granted"
        DENIED = "DENIED", "Denied"

    class Door(models.TextChoices):
        OPENED = "OPENED", "Opened"              # open signal sent to the lock
        FAILED = "FAILED", "Failed"              # access allowed, but the signal could not be sent
        NOT_OPENED = "NOT_OPENED", "Not opened"  # access denied

    event_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)   # made by the Pi, stops duplicates
    camera = models.ForeignKey(Camera, on_delete=models.SET_NULL, null=True, blank=True)
    door = models.CharField(max_length=10, choices=Door.choices, default=Door.NOT_OPENED)
    snapshot = models.FileField(upload_to="snapshots/%Y/%m/", blank=True)
    scanned_at = models.DateTimeField(default=timezone.now)        # time on the Pi

    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="access_logs")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)  # null = unknown face
    booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, null=True, blank=True)
    result = models.CharField(max_length=10, choices=Result.choices)
    reason = models.CharField(max_length=100, blank=True)          # e.g. "No active booking", "Face not recognised"
    confidence = models.FloatField(null=True, blank=True)          # face match score
    timestamp = models.DateTimeField(auto_now_add=True)            # time the server received it

    class Meta:
        ordering = ["-scanned_at"]

    def __str__(self):
        who = self.user.email if self.user else "Unknown"
        return f"{self.scanned_at:%d %b %H:%M} | {self.room.name} | {who} | {self.result}"


class Inspection(models.Model):
    """The rubbish check after a session. It decides what happens to the deposit."""
    class Result(models.TextChoices):
        PENDING = "PENDING", "Waiting for photos"
        CLEAN = "CLEAN", "Clean"          # refund the deposit
        DIRTY = "DIRTY", "Rubbish found"  # keep the deposit
        UNSURE = "UNSURE", "Needs review" # an admin decides

    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="inspection")
    before_photo = models.FileField(upload_to="inspections/%Y/%m/", blank=True)
    after_photo = models.FileField(upload_to="inspections/%Y/%m/", blank=True)
    result = models.CharField(max_length=10, choices=Result.choices, default=Result.PENDING)
    score = models.FloatField(null=True, blank=True)               # confidence of the strongest rubbish detection
    detections = models.JSONField(null=True, blank=True)           # {"before": [...], "after": [...]}
    note = models.CharField(max_length=200, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)  # null = AI
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Booking {self.booking_id} | {self.result}"
