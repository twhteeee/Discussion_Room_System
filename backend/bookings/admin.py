from django.contrib import admin
from .models import AccessLog, Booking, Inspection


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("room", "user", "start_time", "end_time", "status")
    list_filter = ("status", "room")
    search_fields = ("user__email", "room__name")
    date_hierarchy = "start_time"


@admin.register(AccessLog)
class AccessLogAdmin(admin.ModelAdmin):
    list_display = ("scanned_at", "room", "camera", "user", "result", "door", "reason", "confidence")
    list_filter = ("result", "room")
    readonly_fields = ("event_id", "timestamp")


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    """Read-only: decisions are made on the website, so the deposit is always settled too."""
    list_display = ("booking", "result", "score", "reviewed_by", "decided_at")
    list_filter = ("result",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

