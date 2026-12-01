from django.db import models


class Room(models.Model):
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
