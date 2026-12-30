from datetime import date

from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from rooms.models import Room

from . import services
from .models import Booking
from .serializers import BookingSerializer, NewBookingSerializer, RoomSerializer


def booking_data(booking_id):
    return BookingSerializer(Booking.objects.select_related("room", "inspection")
                             .prefetch_related("payments").get(pk=booking_id)).data


class RoomListView(APIView):
    def get(self, request):
        return Response(RoomSerializer(Room.objects.filter(is_active=True), many=True).data)


class SlotView(APIView):
    def get(self, request, pk):
        room = get_object_or_404(Room, pk=pk, is_active=True)
        try:
            day = date.fromisoformat(request.query_params.get("date", ""))
        except ValueError:
            raise ValidationError({"detail": "Use a date like 2026-12-31."})
        services.expire_unpaid()
        return Response(services.day_slots(room, day))


class BookingView(APIView):
    def get(self, request):
        services.expire_unpaid()
        services.finish_bookings()
        bookings = (request.user.bookings.select_related("room", "inspection").prefetch_related("payments")[:100])
        return Response(BookingSerializer(bookings, many=True).data)

    def post(self, request):
        serializer = NewBookingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            booking = services.create_booking(request.user, data["room"], data["start_time"], data["end_time"])
        except services.BookingError as error:
            raise ValidationError({"detail": str(error)})
        return Response(booking_data(booking.pk), status=201)


class CancelView(APIView):
    def post(self, request, pk):
        get_object_or_404(Booking, pk=pk, user=request.user)
        try:
            services.cancel_booking(pk)
        except services.BookingError as error:
            raise ValidationError({"detail": str(error)})
        return Response(booking_data(pk))
