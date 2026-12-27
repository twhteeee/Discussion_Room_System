import hashlib
import hmac
import secrets

from django.db import models


class Room(models.Model):
    code = models.SlugField(max_length=20, unique=True)          # e.g. "ROOM-A", must match ROOM_ID on the Pi
    name = models.CharField(max_length=50, unique=True)          # e.g. "Discussion Room A"
    location = models.CharField(max_length=100)                   # e.g. "Library Level 2"
    capacity = models.PositiveIntegerField()                      # max number of people
    description = models.TextField(blank=True)
    deposit_amount = models.DecimalField(max_digits=6, decimal_places=2, default=10.00)  # RM
    is_active = models.BooleanField(default=True)                 # False = closed for maintenance
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.location})"


class Device(models.Model):
    """The Raspberry Pi installed at a room's door."""
    room = models.OneToOneField(Room, on_delete=models.CASCADE, related_name="device")
    name = models.CharField(max_length=50)                        # e.g. "Pi-RoomA"
    api_key_hash = models.CharField(max_length=128, blank=True)   # the Pi's secret key (hashed)
    is_active = models.BooleanField(default=True)
    last_seen = models.DateTimeField(null=True, blank=True)       # last time the Pi contacted the server

    def __str__(self):
        return f"{self.name} → {self.room.name}"

    @staticmethod
    def hash_key(key):
        # The key is long and random (not a human password), so a plain SHA-256 is enough
        return hashlib.sha256(key.encode()).hexdigest()

    def issue_key(self):
        """Create a new secret key for the Pi. Only the hash is stored, so show the key once."""
        key = secrets.token_urlsafe(32)
        self.api_key_hash = self.hash_key(key)
        self.save(update_fields=["api_key_hash"])
        return key

    def check_key(self, key):
        return bool(self.api_key_hash) and hmac.compare_digest(self.api_key_hash, self.hash_key(key))


class Camera(models.Model):
    """A camera connected to the room's Pi."""
    class Kind(models.TextChoices):
        DOOR = "DOOR", "Door (face recognition)"
        ROOM = "ROOM", "Room (rubbish check)"

    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="cameras")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    name = models.CharField(max_length=50)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["room", "kind"]
        constraints = [models.UniqueConstraint(fields=["room", "kind"], name="one_camera_per_kind_per_room")]

    def __str__(self):
        return f"{self.room.code} | {self.get_kind_display()}"
