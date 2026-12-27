from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, FaceEmbedding


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("email", "username", "matric_no", "role", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        ("UPM Info", {"fields": ("matric_no", "role")}),
    )

@admin.register(FaceEmbedding)
class FaceEmbeddingAdmin(admin.ModelAdmin):
    """The face numbers are never shown. Admins can only see who registered, or delete a face."""
    list_display = fields = ("user", "model_name", "consent_given", "created_at")

    def get_queryset(self, request):
        return super().get_queryset(request).defer("vector")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
