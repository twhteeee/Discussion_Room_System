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
    list_display = ("user", "model_name", "dimension", "consent_given", "created_at")
    readonly_fields = ("vector", "created_at")

    @admin.display(description="Vector size")
    def dimension(self, obj):
        return len(obj.vector) if obj.vector else 0