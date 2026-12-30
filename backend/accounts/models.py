from django.contrib.auth.models import AbstractUser
from django.db import models

from .fields import EncryptedJSONField


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        ADMIN = "ADMIN", "Admin"

    email = models.EmailField(unique=True)            # UPM email, used to log in
    matric_no = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)

    USERNAME_FIELD = "email"          # log in with email instead of username
    REQUIRED_FIELDS = ["username"]    # still asked when running createsuperuser

    def __str__(self):
        return self.email


class TryCount(models.Model):
    """How often something was tried in one minute or hour, see limits.py."""
    key = models.CharField(max_length=64, unique=True)
    count = models.PositiveIntegerField()
    ends_at = models.BigIntegerField(db_index=True)              # unix time, deleted after this


class FaceEmbedding(models.Model):
    """A face 'fingerprint' (list of numbers) produced by the face recognition model.
    We store the numbers, not the photo, which is better for privacy (PDPA)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="face_embeddings")
    vector = EncryptedJSONField()                                # 128 floats from OpenCV SFace, encrypted with FACE_KEY
    model_name = models.CharField(max_length=50, default="sface_2021dec")  # must match the model on the Pi
    consent_given = models.BooleanField(default=False)           # student agreed to biometric use
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.email} | {self.model_name} | {self.created_at:%d %b %Y}"
