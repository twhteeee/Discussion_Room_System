from django.urls import path

from . import views

urlpatterns = [
    path("rooms/", views.RoomListView.as_view()),
    path("rooms/<int:pk>/slots/", views.SlotView.as_view()),
    path("bookings/", views.BookingView.as_view()),
    path("bookings/<int:pk>/cancel/", views.CancelView.as_view()),
]
