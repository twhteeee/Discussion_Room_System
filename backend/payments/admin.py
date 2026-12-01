from django.contrib import admin
from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "booking", "amount", "method", "status", "paid_at", "refunded_at")
    list_filter = ("status", "method")
    search_fields = ("gateway_ref", "booking__user__email")
    readonly_fields = ("created_at", "raw_response")