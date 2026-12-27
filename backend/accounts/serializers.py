from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User


class RegisterSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    matric_no = serializers.CharField(max_length=20)
    email = serializers.EmailField(max_length=150)      # also used as the username
    password = serializers.CharField(max_length=128, trim_whitespace=False)

    def validate_email(self, value):
        value = value.lower()
        if value.split("@")[-1] not in settings.ALLOWED_EMAIL_DOMAINS:
            raise serializers.ValidationError("Use your UPM email address.")
        if User.objects.filter(email__iexact=value, is_active=True).exists():
            raise serializers.ValidationError("This email is already registered.")
        return value

    def validate_matric_no(self, value):
        value = value.strip().upper()
        # Only verified accounts count, so nobody can block a student ID with a fake sign-up
        if User.objects.filter(matric_no__iexact=value, is_active=True).exists():
            raise serializers.ValidationError("This student ID is already registered.")
        return value

    def validate(self, data):
        try:
            validate_password(data["password"], User(email=data["email"], first_name=data["name"]))
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages})
        return data
