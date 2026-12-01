from django.contrib import admin
from .models import Room, Device


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("name", "location", "capacity", "deposit_amount", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "location")


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("name", "room", "is_active", "last_seen")