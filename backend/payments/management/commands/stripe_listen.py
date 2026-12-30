import os
import shutil
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

EVENTS = "payment_intent.succeeded,payment_intent.payment_failed,payment_intent.canceled,refund.updated,refund.failed"


class Command(BaseCommand):
    help = "Pass Stripe's messages to Django on this laptop. Needs the Stripe CLI and STRIPE_SECRET."

    def add_arguments(self, parser):
        parser.add_argument("--port", default="8000", help="the port of runserver")
        parser.add_argument("--print-secret", action="store_true", help="show the value for STRIPE_WEBHOOK_SECRET")

    def handle(self, port, print_secret, **options):
        program = shutil.which("stripe")
        if not program:
            raise CommandError("Install the Stripe CLI (winget install Stripe.StripeCli), then open a new terminal.")
        if not settings.STRIPE_SECRET.startswith(("sk_test_", "rk_test_")):
            raise CommandError("Put a Stripe test key in STRIPE_SECRET (backend/.env).")
        command = [program, "listen"]
        if print_secret:
            command.append("--print-secret")
        else:
            command += ["--events", EVENTS, "--forward-to", f"http://localhost:{port}/api/payments/stripe/webhook/"]
        # The key goes through the environment, so it does not appear in the list of running programs
        try:
            subprocess.run(command, env={**os.environ, "STRIPE_API_KEY": settings.STRIPE_SECRET}, check=True)
        except subprocess.CalledProcessError:
            raise CommandError("The Stripe CLI stopped with an error.")
        except KeyboardInterrupt:
            pass
