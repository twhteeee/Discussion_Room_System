"""Payment gateways. The rest of the project only uses the methods of `Gateway`,
so another gateway can be added here without changing the booking code."""
import secrets

import stripe
from django.conf import settings


class GatewayError(Exception):
    """The gateway could not be reached or refused the request. Try again later."""


class RefundFailed(Exception):
    """The gateway will not return this money. An admin has to return it another way."""


class Gateway:
    method = ""             # saved in Payment.method, so old payments keep their own gateway

    def create_checkout(self, payment, site):
        """Return (gateway_ref, url). The student is sent to the url to pay."""
        raise NotImplementedError

    def check(self, payment):
        """Return True if it is paid, False if it never will be, None if the student can still pay."""
        raise NotImplementedError

    def close(self, payment):
        """The room is no longer held, so stop the student from paying."""
        raise NotImplementedError

    def refund(self, payment):
        """Return the money to the student's wallet. True: done. False: still on its way.

        It is called again until it is done, so it must never refund twice."""
        raise NotImplementedError


class MockGateway(Gateway):
    """A pretend wallet: the website shows its own "Pay" page and no money moves."""
    method = "TEST"

    def create_checkout(self, payment, site):
        ref = f"MOCK-{secrets.token_urlsafe(16)}"
        return ref, f"/pay/{ref}"

    def check(self, payment):
        return None

    def close(self, payment):
        return None

    def refund(self, payment):
        return True


class StripeGateway(Gateway):
    """GrabPay through Stripe. gateway_ref is the id of the Stripe PaymentIntent."""
    method = "GRABPAY"

    @property
    def intents(self):
        return stripe_client().v1.payment_intents

    def create_checkout(self, payment, site):
        try:
            intent = self.intents.create({
                "amount": int(payment.amount * 100),        # Stripe counts in sen
                "currency": payment.currency.lower(),
                "allowed_payment_method_types": ["grabpay"],
                "payment_method_data": {"type": "grabpay"},
                "confirm": True,
                "return_url": f"{site}/pay/check/{payment.pk}",
                "description": "Discussion room deposit",
                "metadata": {"payment": payment.pk, "booking": payment.booking_id},
            })
            return intent.id, intent.next_action.redirect_to_url.url
        except (stripe.StripeError, AttributeError) as error:
            raise GatewayError(describe(error)) from error

    def check(self, payment):
        try:
            status = self.intents.retrieve(payment.gateway_ref).status
            if status == "requires_payment_method":         # refused at GrabPay; trying again makes a new payment
                status = self.intents.cancel(payment.gateway_ref).status
        except stripe.StripeError as error:
            raise GatewayError(describe(error)) from error
        return {"succeeded": True, "canceled": False}.get(status)

    def close(self, payment):
        try:
            self.intents.cancel(payment.gateway_ref)
        except stripe.StripeError as error:                 # for example paid a moment ago: the next check sees it
            raise GatewayError(describe(error)) from error

    def refund(self, payment):
        refunds = stripe_client().v1.refunds
        try:
            # Look first: a refund may exist although its answer never reached us
            found = refunds.list({"payment_intent": payment.gateway_ref, "limit": 1}).data
            refund = found[0] if found else refunds.create(
                {"payment_intent": payment.gateway_ref}, {"idempotency_key": f"refund-{payment.gateway_ref}"})
        except stripe.StripeError as error:
            raise GatewayError(describe(error)) from error
        if refund.status in ("failed", "canceled"):
            raise RefundFailed(getattr(refund, "failure_reason", None) or refund.status)
        return refund.status == "succeeded"


def stripe_client():
    if not settings.STRIPE_SECRET:
        raise GatewayError("STRIPE_SECRET is missing in backend/.env")
    return stripe.StripeClient(settings.STRIPE_SECRET, max_network_retries=1,
                               http_client=stripe.RequestsClient(timeout=10))


def describe(error):
    return f"{type(error).__name__} {getattr(error, 'code', None) or ''}".strip()


GATEWAYS = {"mock": MockGateway, "stripe": StripeGateway}


def get_gateway():
    """The gateway for new payments."""
    return GATEWAYS[settings.PAYMENT_GATEWAY]()


def gateway_of(payment):
    """The gateway this payment was made with."""
    return StripeGateway() if payment.method == StripeGateway.method else MockGateway()
