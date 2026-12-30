import logging
import time

from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from accounts.limits import delete_old_tries
from bookings import services
from payments.services import check_payments, process_refunds

logger = logging.getLogger(__name__)


def delete_old_sessions():
    Session.objects.filter(expire_date__lt=timezone.now()).delete()


class Command(BaseCommand):
    help = "Check payments, expire unpaid bookings, close finished sessions, send refunds and delete old photos and sessions."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="keep running, once every 30 seconds")

    def handle(self, loop, **options):
        while True:
            for job in (check_payments, services.expire_unpaid, services.finish_bookings, process_refunds,
                        services.delete_old_photos, delete_old_sessions, delete_old_tries):
                try:
                    job()
                except Exception:
                    if not loop:
                        raise
                    logger.exception("%s failed, trying again in 30 seconds", job.__name__)
            if not loop:
                return
            time.sleep(30)
            close_old_connections()
