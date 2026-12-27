from unittest.mock import patch

from rest_framework.test import APIClient

from bookings.tests import BookingCase

from . import services
from .gateways import GatewayError


class PaymentTests(BookingCase):
    def pay_url(self, booking):
        return self.client.post(f"/api/bookings/{booking.pk}/pay/").json()["url"].removeprefix("/pay/")

    def test_pay(self):
        booking = self.book()
        ref = self.pay_url(booking)
        self.client.post(f"/api/payments/mock/{ref}/", {"paid": True}, format="json")
        self.check(booking, "CONFIRMED", "SUCCESS")

    def test_other_student_cannot_pay_or_see_it(self):
        ref = self.pay_url(self.book())
        other = APIClient()
        other.force_authenticate(self.make_user("mei"))
        self.assertEqual(other.get(f"/api/payments/mock/{ref}/").status_code, 404)

    def test_paying_too_late_is_refunded(self):
        booking = self.book()
        ref = self.pay_url(booking)
        self.age(booking, minutes=11)
        self.client.post(f"/api/payments/mock/{ref}/", {"paid": True}, format="json")
        self.check(booking, "EXPIRED", "REFUND_PENDING")
        services.process_refunds()
        self.check(booking, "EXPIRED", "REFUNDED")

    def test_paying_twice_refunds_the_second_payment(self):
        booking = self.book()
        first, second = self.pay_url(booking), self.pay_url(booking)
        services.record_result(second, paid=True)
        services.record_result(second, paid=True)          # the same answer again changes nothing
        services.record_result(first, paid=True)
        statuses = {p.gateway_ref: p.status for p in booking.payments.all()}
        self.assertEqual(statuses, {second: "SUCCESS", first: "REFUND_PENDING"})

    def test_failed_refund_is_tried_again(self):
        booking = self.paid()
        services.request_refund(booking)
        with patch("payments.gateways.MockGateway.refund", side_effect=GatewayError("offline")):
            self.assertEqual(services.process_refunds(), 0)
        self.assertEqual(services.process_refunds(), 1)
        self.check(booking, "CONFIRMED", "REFUNDED")
