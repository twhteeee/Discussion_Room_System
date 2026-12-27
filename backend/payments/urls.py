from django.urls import path

from . import views

urlpatterns = [
    path("bookings/<int:pk>/pay/", views.PayView.as_view()),
    path("payments/mock/<str:ref>/", views.MockPaymentView.as_view()),
]
