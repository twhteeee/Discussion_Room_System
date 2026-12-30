from django.contrib import admin
from django.db import transaction

from .models import AccessLog, Booking, Inspection
from .services import lock_for_booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("room", "user", "start_time", "end_time", "status")
    list_filter = ("status", "room")
    search_fields = ("user__email", "room__name")
    date_hierarchy = "start_time"

    @transaction.atomic
    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        if request.method == "POST":           # the form checks for overlaps, so lock before that, like create_booking
            ids = [[v for v in (request.POST.get(name, ""),) if v.isdigit()] for name in ("user", "room")]
            lock_for_booking(*ids)
        return super().changeform_view(request, object_id, form_url, extra_context)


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

