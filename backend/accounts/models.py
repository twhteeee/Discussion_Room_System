from django.contrib.auth.models import AbstractUser
from django.db import models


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
