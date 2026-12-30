from datetime import timedelta

from django.conf import settings
from rest_framework import serializers

from rooms.models import Room

from .models import AccessLog, Booking
from .services import access_from


class RoomSerializer(serializers.ModelSerializer):
    class Meta:
        model = Room
        fields = ["id", "code", "name", "location", "capacity", "description", "deposit_amount"]


class NewBookingSerializer(serializers.Serializer):
    room = serializers.IntegerField()
    start_time = serializers.DateTimeField()
    end_time = serializers.DateTimeField()


class BookingSerializer(serializers.ModelSerializer):
    room = RoomSerializer()
    deposit_status = serializers.SerializerMethodField()
    inspection_result = serializers.SerializerMethodField()
    pay_before = serializers.SerializerMethodField()
    opens_at = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = ["id", "room", "start_time", "end_time", "status", "created_at", "deposit_status", "inspection_result",
                  "pay_before", "opens_at"]

    def get_deposit_status(self, booking):
        # With several attempts, the most important status wins
        statuses = {p.status for p in booking.payments.all()}
        order = ["SUCCESS", "FORFEITED", "REFUND_FAILED", "REFUND_PENDING", "REFUNDED", "PENDING", "FAILED"]
        return next((s for s in order if s in statuses), None)

    def get_pay_before(self, booking):
        if booking.status == Booking.Status.PENDING_PAYMENT:
            return booking.created_at + timedelta(minutes=settings.PAYMENT_MINUTES)

    def get_opens_at(self, booking):
        """When the door starts to open for this student."""
        if booking.status in (Booking.Status.CONFIRMED, Booking.Status.CHECKED_IN):
            return access_from(booking)

    def get_inspection_result(self, booking):
        inspection = getattr(booking, "inspection", None)
        return inspection.result if inspection else None


class ScanSerializer(serializers.Serializer):
    """One face scan sent by the Pi over MQTT."""
    event_id = serializers.UUIDField()
    scanned_at = serializers.DateTimeField()
    user_id = serializers.IntegerField(required=False, allow_null=True)
    booking_id = serializers.IntegerField(required=False, allow_null=True)
    granted = serializers.BooleanField()
    door = serializers.ChoiceField(choices=AccessLog.Door.choices)
    reason = serializers.CharField(max_length=100, allow_blank=True)
    confidence = serializers.FloatField(required=False, allow_null=True)
