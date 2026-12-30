from django.urls import path

from . import views

urlpatterns = [
    path("bookings/<int:pk>/pay/", views.PayView.as_view()),
    path("payments/<int:pk>/check/", views.CheckPaymentView.as_view()),
    path("payments/stripe/webhook/", views.StripeWebhookView.as_view()),
    path("payments/mock/<str:ref>/", views.MockPaymentView.as_view()),
]
