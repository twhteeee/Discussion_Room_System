from django.contrib import admin
from .models import Booking, AccessLog


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("room", "user", "start_time", "end_time", "status")
    list_filter = ("status", "room")
    search_fields = ("user__email", "room__name")
    date_hierarchy = "start_time"


@admin.register(AccessLog)
class AccessLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "room", "user", "result", "reason", "confidence")
    list_filter = ("result", "room")
    readonly_fields = ("timestamp",)
