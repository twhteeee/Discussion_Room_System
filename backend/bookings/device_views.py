"""API for the Raspberry Pi. Every request needs:  Authorization: Device <room code>:<key>"""
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from rooms.models import Device

from . import services
from .models import AccessLog, Booking


class IsDevice(BasePermission):
    def has_permission(self, request, view):
        scheme, _, value = request.headers.get("Authorization", "").partition(" ")
        code, _, key = value.partition(":")
        if scheme != "Device" or not key:
            return False
        device = Device.objects.select_related("room").filter(room__code=code, is_active=True).first()
        if device is None or not device.check_key(key):
            return False
        Device.objects.filter(pk=device.pk).update(last_seen=timezone.now())
        request.device = device
        return True


class DeviceView(APIView):
    authentication_classes = []
    permission_classes = [IsDevice]
    parser_classes = [MultiPartParser]

    def get_photo(self, request):
        photo = request.FILES.get("photo")
        if photo is None or photo.size > settings.MAX_PHOTO_BYTES or photo.read(3) != b"\xff\xd8\xff":
            raise ValidationError({"detail": "Send a JPEG photo of at most 5 MB."})
        photo.seek(0)
        return photo


class SyncView(DeviceView):
    """What the Pi needs to work without internet: today's bookings and the faces of those students only."""

    def get(self, request):
        now = timezone.now()
        bookings = (Booking.objects
                    .filter(room=request.device.room, start_time__lte=now + timedelta(hours=24),
                            end_time__gte=now - timedelta(minutes=settings.INSPECTION_TIMEOUT_MINUTES))
                    .filter(Q(status__in=["CONFIRMED", "CHECKED_IN", "COMPLETED"]))
                    .select_related("user").prefetch_related("user__face_embeddings").order_by("start_time"))
        faces = {}
        for booking in bookings:
            if booking.end_time > now:
                faces[booking.user_id] = [f.vector for f in booking.user.face_embeddings.all()
                                          if f.consent_given and f.model_name == "sface_2021dec"]
        return Response({
            "server_time": now,
            "bookings": [{
                "id": b.id,
                "user_id": b.user_id,
                "name": b.user.first_name or b.user.username,
                "matric_no": b.user.matric_no,
                "access_from": services.access_from(b),
                "start": b.start_time,
                "end": b.end_time,
            } for b in bookings],
            "faces": faces,
        })


class SnapshotView(DeviceView):
    """The face photo of a scan. Answers 404 until the scan itself has arrived by MQTT; the Pi then tries again."""

    def post(self, request):
        photo = self.get_photo(request)
        try:
            log = get_object_or_404(AccessLog, room=request.device.room, event_id=request.data.get("event_id"))
        except (ValueError, TypeError):
            raise ValidationError({"detail": "Wrong event_id."})
        if not log.snapshot:
            log.snapshot.save(f"{log.event_id}.jpg", photo)
        return Response(status=204)


class RoomPhotoView(DeviceView):
    def post(self, request):
        photo = self.get_photo(request)
        moment = request.data.get("moment")
        if moment not in ("before", "after") or not str(request.data.get("booking_id", "")).isdigit():
            raise ValidationError({"detail": "Send booking_id and moment (before or after)."})
        booking = get_object_or_404(Booking, pk=request.data["booking_id"], room=request.device.room)
        if moment == "after" and timezone.now() < booking.end_time:
            raise ValidationError({"detail": "The session has not finished yet."})
        inspection = services.save_photo(booking, moment, photo)
        return Response({"result": inspection.result})
