from django.contrib import admin
from .models import Camera, Device, Room


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "location", "capacity", "deposit_amount", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "location")


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("name", "room", "is_active", "last_seen")
    readonly_fields = ("api_key_hash", "last_seen")


@admin.register(Camera)
class CameraAdmin(admin.ModelAdmin):
    list_display = ("room", "kind", "name", "is_active")
    list_filter = ("kind",)
