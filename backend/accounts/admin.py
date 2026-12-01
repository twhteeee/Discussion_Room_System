from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("email", "username", "matric_no", "role", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        ("UPM Info", {"fields": ("matric_no", "role")}),
    )
