"""API for the online admin page."""
import base64
from datetime import date

from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdmin
from payments.models import Payment
from rooms import pi
from rooms.models import Device, Room

from . import services
from .models import AccessLog, Inspection
from .serializers import BookingSerializer

PAGE_SIZE = 30


def paginate(request, queryset, to_data):
    page = request.query_params.get("page", "1")
    page = max(int(page), 1) if page.isdigit() else 1
    total = queryset.count()
    rows = queryset[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
    return Response({"results": [to_data(row) for row in rows], "total": total, "page": page,
                     "pages": max((total + PAGE_SIZE - 1) // PAGE_SIZE, 1)})


def photo_response(photo):
    if not photo:
        raise Http404
    try:
        response = FileResponse(photo.open("rb"), content_type="image/jpeg")
    except FileNotFoundError:
        raise Http404
    response["Cache-Control"] = "private, no-store"
    return response


def person(user):
    return {"name": user.first_name or user.username, "matric_no": user.matric_no} if user else None


class AdminView(APIView):
    permission_classes = [IsAdmin]


class AccessLogView(AdminView):
    def get(self, request):
        logs = AccessLog.objects.select_related("room", "camera", "user")
        params = request.query_params
        if params.get("room", "").isdigit():
            logs = logs.filter(room_id=params["room"])
        if params.get("camera", "").isdigit():
            logs = logs.filter(camera_id=params["camera"])
        if params.get("door"):
            logs = logs.filter(door=params["door"])
        if params.get("date"):
            try:
                logs = logs.filter(scanned_at__date=date.fromisoformat(params["date"]))
            except ValueError:
                raise ValidationError({"detail": "Use a date like 2026-12-31."})
        return paginate(request, logs, lambda log: {
            "id": log.id,
            "scanned_at": log.scanned_at,
            "room": log.room.name,
            "camera": log.camera.name if log.camera else None,
            "person": person(log.user),
            "confidence": log.confidence,
            "result": log.result,
            "door": log.door,
            "reason": log.reason,
            "has_photo": bool(log.snapshot),
        })


class AccessLogPhotoView(AdminView):
    def get(self, request, pk):
        return photo_response(get_object_or_404(AccessLog, pk=pk).snapshot)


def inspection_data(inspection):
    booking = BookingSerializer(inspection.booking).data
    return {
        "id": inspection.id,
        "booking": booking,
        "person": person(inspection.booking.user),
        "result": inspection.result,
        "score": inspection.score,
        "note": inspection.note,
        "reviewed_by": inspection.reviewed_by.email if inspection.reviewed_by else None,
        "has_before": bool(inspection.before_photo),
        "has_after": bool(inspection.after_photo),
        "can_review": booking["status"] in ("COMPLETED", "NO_SHOW")
        and booking["deposit_status"] in ("SUCCESS", "FORFEITED"),
    }


class InspectionView(AdminView):
    def get(self, request):
        rows = (Inspection.objects.select_related("booking__room", "booking__user", "reviewed_by")
                .prefetch_related("booking__payments"))
        if request.query_params.get("result"):
            rows = rows.filter(result=request.query_params["result"])
        return paginate(request, rows, inspection_data)


class ReviewView(AdminView):
    def post(self, request, pk):
        get_object_or_404(Inspection, pk=pk)
        clean = request.data.get("clean")
        if not isinstance(clean, bool):
            raise ValidationError({"detail": "Send clean: true or false."})
        try:
            services.review(pk, request.user, clean)
        except services.BookingError as error:
            raise ValidationError({"detail": str(error)})
        return Response(inspection_data(Inspection.objects.get(pk=pk)))


class InspectionPhotoView(AdminView):
    def get(self, request, pk, moment):
        if moment not in ("before", "after"):
            raise Http404
        return photo_response(getattr(get_object_or_404(Inspection, pk=pk), f"{moment}_photo"))


class SummaryView(AdminView):
    """Today's numbers for the top of the admin page."""

    def get(self, request):
        today = AccessLog.objects.filter(scanned_at__date=timezone.localdate())
        numbers = today.aggregate(scans=Count("id"), **{
            door.lower(): Count("id", filter=Q(door=door)) for door in AccessLog.Door.values})
        numbers["to_review"] = Inspection.objects.filter(result=Inspection.Result.UNSURE).count()
        failed = (Payment.objects.filter(status=Payment.Status.REFUND_FAILED)
                  .select_related("booking__room", "booking__user"))
        numbers["failed_refunds"] = [{
            "id": payment.id, "amount": str(payment.amount), "person": person(payment.booking.user),
            "room": payment.booking.room.name, "start_time": payment.booking.start_time} for payment in failed]
        return Response(numbers)


class RoomStatusView(AdminView):
    def get(self, request):
        data = []
        for room in Room.objects.select_related("device").prefetch_related("cameras"):
            device = getattr(room, "device", None)
            data.append({"id": room.id, "code": room.code, "name": room.name,
                         "has_pi": bool(device and device.is_active),
                         "last_seen": device.last_seen if device else None,
                         "cameras": [{"id": c.id, "name": c.name, "kind": c.kind} for c in room.cameras.all()]})
        return Response(data)


class PiUnavailable(APIException):
    status_code = 503


class PiView(AdminView):
    """What the admin page on the Pi itself shows. The Pi answers over MQTT, so it is not open to the Internet."""

    def ask(self, pk, what, **options):
        device = get_object_or_404(Device.objects.select_related("room"), room_id=pk, is_active=True)
        try:
            return device, pi.ask(device, what, **options)
        except pi.PiError as error:
            raise PiUnavailable(str(error))

    def get(self, request, pk):
        params = request.query_params
        day, page = params.get("date", ""), params.get("page", "1")
        try:
            day = day and date.fromisoformat(day).isoformat()
        except ValueError:
            raise ValidationError({"detail": "Use a date like 2026-12-31."})
        device, reply = self.ask(pk, "scans", date=day, status=params.get("status", ""),
                                 page=max(int(page), 1) if page.isdigit() else 1)
        return Response({"room": device.room.name, "code": device.room.code} | reply)


class PiPhotoView(PiView):
    def get(self, request, pk, scan):
        photo = self.ask(pk, "photo", scan=scan)[1].get("photo")
        if not photo:
            raise Http404
        response = HttpResponse(base64.b64decode(photo), content_type="image/jpeg")
        response["Cache-Control"] = "private, no-store"
        return response
