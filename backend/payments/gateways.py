"""Payment gateways. The rest of the project only uses the methods of `Gateway`,
so a real Touch 'n Go sandbox can be added here without changing the booking code."""
import secrets

from django.conf import settings


class GatewayError(Exception):
    """The gateway could not be reached or refused the request."""


class Gateway:
    def create_checkout(self, payment):
        """Return (gateway_ref, url). The student is sent to the url to pay."""
        raise NotImplementedError

    def refund(self, payment):
        """Return the money to the student's wallet. Raise GatewayError if it fails.

        It may be called again for the same payment after an error, so a real gateway
        must send payment.id as the idempotency key to avoid refunding twice."""
        raise NotImplementedError


class MockGateway(Gateway):
    """A pretend Touch 'n Go: the website shows its own "Pay" page and no money moves."""

    def create_checkout(self, payment):
        ref = f"MOCK-{secrets.token_urlsafe(16)}"
        return ref, f"/pay/{ref}"

    def refund(self, payment):
        return None


GATEWAYS = {"mock": MockGateway}


def get_gateway():
    return GATEWAYS[settings.PAYMENT_GATEWAY]()
