import hashlib
import hmac
import json
import time
from types import SimpleNamespace
from unittest.mock import patch

import stripe
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from bookings.services import expire_unpaid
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


class FakeStripe:
    """Keeps payments and refunds in memory, like Stripe does."""

    def __init__(self):
        self.status, self.refund_list, self.refund_status, self.offline = {}, {}, "succeeded", False
        self.v1 = SimpleNamespace(
            payment_intents=SimpleNamespace(create=self.create, retrieve=self.retrieve, cancel=self.cancel),
            refunds=SimpleNamespace(list=self.list_refunds, create=self.create_refund))

    def reach(self):
        if self.offline:
            raise stripe.APIConnectionError("offline")

    def create(self, params):
        self.reach()
        self.params, ref = params, f"pi_{len(self.status) + 1}"
        self.status[ref] = "requires_action"
        return SimpleNamespace(id=ref, next_action=SimpleNamespace(
            redirect_to_url=SimpleNamespace(url=f"https://stripe.test/{ref}")))

    def retrieve(self, ref):
        self.reach()
        return SimpleNamespace(status=self.status[ref])

    def cancel(self, ref):
        self.reach()
        if self.status[ref] in ("succeeded", "canceled"):
            raise stripe.InvalidRequestError("cannot cancel", None)
        self.status[ref] = "canceled"
        return self.retrieve(ref)

    def list_refunds(self, params):
        self.reach()
        return SimpleNamespace(data=self.refund_list.get(params["payment_intent"], []))

    def create_refund(self, params, options):
        refund = SimpleNamespace(status=self.refund_status, failure_reason=None)
        self.refund_list.setdefault(params["payment_intent"], []).append(refund)
        return refund


@override_settings(PAYMENT_GATEWAY="stripe")
class GrabPayTests(BookingCase):
    def setUp(self):
        super().setUp()
        self.stripe = FakeStripe()
        patcher = patch("payments.gateways.stripe_client", return_value=self.stripe)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.booking = self.book()

    def pay(self):
        response = self.client.post(f"/api/bookings/{self.booking.pk}/pay/", HTTP_ORIGIN="https://192.168.1.20:5173")
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["url"].rsplit("/", 1)[1]

    def come_back(self, ref):
        pk = self.booking.payments.get(gateway_ref=ref).pk
        return self.client.post(f"/api/payments/{pk}/check/").json()

    def message(self, kind, secret="whsec_test", **about):
        body = json.dumps({"id": "evt_1", "object": "event", "type": kind, "data": {"object": about}})
        now = int(time.time())
        signature = hmac.new(secret.encode(), f"{now}.{body}".encode(), hashlib.sha256).hexdigest()
        return APIClient().post("/api/payments/stripe/webhook/", body, content_type="application/json",
                                HTTP_STRIPE_SIGNATURE=f"t={now},v1={signature}").status_code

    def confirmed(self):
        ref = self.pay()
        self.stripe.status[ref] = "succeeded"
        self.come_back(ref)
        self.check(self.booking, "CONFIRMED", "SUCCESS")
        return ref

    def test_pay_and_come_back(self):
        ref = self.pay()
        self.assertEqual((self.stripe.params["amount"], self.stripe.params["currency"]), (1000, "myr"))
        pk = self.booking.payments.get().pk
        self.assertEqual(self.stripe.params["return_url"], f"https://192.168.1.20:5173/pay/check/{pk}")
        self.assertEqual(self.come_back(ref)["status"], "PENDING")       # came back without paying
        self.stripe.status[ref] = "succeeded"
        self.assertEqual(self.come_back(ref), {"status": "SUCCESS", "booking": self.booking.pk,
                                               "booking_status": "CONFIRMED"})

    def test_other_student_cannot_check_it(self):
        self.pay()
        other = APIClient()
        other.force_authenticate(self.make_user("mei"))
        self.assertEqual(other.post(f"/api/payments/{self.booking.payments.get().pk}/check/").status_code, 404)

    def test_failed_then_try_again(self):
        first = self.pay()
        self.stripe.status[first] = "requires_payment_method"
        self.assertEqual(self.come_back(first)["status"], "FAILED")
        self.assertEqual(self.stripe.status[first], "canceled")
        second = self.pay()
        self.stripe.status[second] = "succeeded"
        self.assertEqual(self.come_back(second)["booking_status"], "CONFIRMED")

    def test_message_from_stripe(self):
        ref = self.pay()
        self.assertEqual(self.message("payment_intent.succeeded", id=ref), 200)
        self.check(self.booking, "PENDING_PAYMENT", "PENDING")           # Stripe itself says it is not paid
        self.stripe.status[ref] = "succeeded"
        self.assertEqual(self.message("payment_intent.succeeded", secret="wrong", id=ref), 400)
        self.check(self.booking, "PENDING_PAYMENT", "PENDING")
        self.assertEqual(self.message("payment_intent.succeeded", id=ref), 200)
        self.check(self.booking, "CONFIRMED", "SUCCESS")
        self.assertEqual(self.message("payment_intent.succeeded", id="pi_unknown"), 200)

    def test_lost_message_is_found_by_the_job(self):
        ref = self.pay()
        self.stripe.status[ref] = "succeeded"
        self.stripe.offline = True
        services.check_payments()
        self.check(self.booking, "PENDING_PAYMENT", "PENDING")
        self.stripe.offline = False
        services.check_payments()
        self.check(self.booking, "CONFIRMED", "SUCCESS")

    def test_expired_booking_closes_the_payment(self):
        ref = self.pay()
        self.age(self.booking, minutes=11)
        call_command("process_bookings")
        call_command("process_bookings")
        self.assertEqual(self.stripe.status[ref], "canceled")
        call_command("process_bookings")
        self.assertFalse(self.booking.payments.filter(raw_response__isnull=True).exists())    # not asked for ever
        self.check(self.booking, "EXPIRED", "FAILED")

    def test_paid_too_late_is_refunded(self):
        ref = self.pay()
        self.age(self.booking, minutes=11)
        self.client.get("/api/bookings/")
        expire_unpaid()
        self.stripe.status[ref] = "succeeded"
        services.check_payments()
        services.process_refunds()
        self.check(self.booking, "EXPIRED", "REFUNDED")

    def test_paid_twice_returns_one(self):
        first, second = self.pay(), self.pay()
        self.stripe.status |= {first: "succeeded", second: "succeeded"}
        services.check_payments()
        self.assertEqual(sorted(self.booking.payments.values_list("status", flat=True)), ["REFUND_PENDING", "SUCCESS"])

    def test_slow_refund_is_only_sent_once(self):
        self.stripe.refund_status = "pending"
        ref = self.confirmed()
        services.request_refund(self.booking)
        services.process_refunds()
        services.process_refunds()
        self.check(self.booking, "CONFIRMED", "REFUND_PENDING")
        [refund] = self.stripe.refund_list[ref]
        refund.status = "succeeded"
        self.assertEqual(self.message("refund.updated", id="re_1", payment_intent=ref), 200)
        self.check(self.booking, "CONFIRMED", "REFUNDED")

    def test_rejected_refund_is_shown_to_the_admin(self):
        ref = self.confirmed()
        services.request_refund(self.booking)
        services.process_refunds()
        self.check(self.booking, "CONFIRMED", "REFUNDED")
        self.stripe.refund_list[ref][0].status = "failed"                # the wallet can still refuse it later
        self.message("refund.failed", id="re_1", payment_intent=ref)
        self.check(self.booking, "CONFIRMED", "REFUND_FAILED")
        self.client.force_authenticate(self.make_user("boss", role="ADMIN"))
        [failed] = self.client.get("/api/admin/summary/").json()["failed_refunds"]
        self.assertEqual((failed["person"]["name"], failed["amount"]), ("ali", "10.00"))

    def test_stripe_is_offline(self):
        self.stripe.offline = True
        response = self.client.post(f"/api/bookings/{self.booking.pk}/pay/")
        self.assertEqual(response.status_code, 503)
        self.check(self.booking, "PENDING_PAYMENT", "FAILED")

    def test_old_test_payments_do_not_go_to_stripe(self):
        with override_settings(PAYMENT_GATEWAY="mock"):
            booking = self.paid(hours=2)
        services.request_refund(booking)
        self.stripe.offline = True
        self.assertEqual(services.process_refunds(), 1)
