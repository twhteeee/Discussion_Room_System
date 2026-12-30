from django.db import models

from bookings.models import Booking


class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"            # waiting for student to pay
        SUCCESS = "SUCCESS", "Success"            # deposit received
        FAILED = "FAILED", "Failed"
        REFUND_PENDING = "REFUND_PENDING", "Refund pending"   # refund decided, waiting for the gateway
        REFUNDED = "REFUNDED", "Refunded"         # deposit returned after session
        REFUND_FAILED = "REFUND_FAILED", "Refund failed"      # rejected: an admin returns it another way
        FORFEITED = "FORFEITED", "Forfeited"      # kept due to no-show / rule violation

    # ForeignKey (not OneToOne) so a booking can have several attempts, e.g. one failed then one success
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    currency = models.CharField(max_length=3, default="MYR")
    method = models.CharField(max_length=20, default="TEST")  # GRABPAY, or TEST for the pretend payment page
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    gateway_ref = models.CharField(max_length=100, unique=True, null=True, blank=True)  # transaction ID from the gateway
    raw_response = models.JSONField(null=True, blank=True)    # full gateway callback, useful for debugging
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.booking_id} | RM{self.amount} | {self.status}"
