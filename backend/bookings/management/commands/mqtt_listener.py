import logging
import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from bookings.serializers import ScanSerializer
from bookings.services import record_scan
from rooms import pi
from rooms.models import Device

logger = logging.getLogger(__name__)
TOPICS = [("rooms/+/scan", 1), ("rooms/+/heartbeat", 0)]
HEARTBEAT_AGE = 120      # seconds


def handle_message(topic, payload):
    """Only the Pi of this room has the key, so a message that can be decrypted really comes from it."""
    _, code, kind = topic.split("/")
    device = Device.objects.select_related("room").filter(room__code=code, is_active=True).first()
    if device is None:
        logger.warning("Ignored a message from %s, which has no registered Pi", code)
        return
    # A scan may be old, because the Pi keeps it while it is offline. event_id stops it from being saved twice.
    data = pi.decrypt(device.api_key_hash, kind, payload, max_age=HEARTBEAT_AGE if kind == "heartbeat" else None)
    if data is None:
        logger.warning("Ignored a %s from %s that is old or has the wrong key", kind, code)
        return
    Device.objects.filter(pk=device.pk).update(last_seen=timezone.now())
    if kind == "scan":
        serializer = ScanSerializer(data=data)
        if not serializer.is_valid():
            logger.warning("Ignored a bad scan from %s: %s", code, serializer.errors)
            return
        log = record_scan(device.room, serializer.validated_data)
        logger.info("%s", log)


class Command(BaseCommand):
    help = "Listen to the Raspberry Pis over MQTT and save every scan. Keep this running."

    def handle(self, **options):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        # A fixed id + clean_session=False: the broker keeps scans for us while this program is stopped.
        # manual_ack: a scan is only confirmed after it is saved in the database.
        client = pi.new_client("discussion-room-backend", clean_session=False, manual_ack=True)

        def on_connect(client, userdata, flags, reason, properties):
            if reason.is_failure:
                logger.error("The MQTT broker refused the connection: %s", reason)
                return
            logger.info("Connected to the MQTT broker")
            client.subscribe(TOPICS)

        def on_message(client, userdata, message):
            close_old_connections()
            try:
                handle_message(message.topic, message.payload)
            except Exception:
                # Not confirmed: the broker sends it again after the next reconnect
                logger.exception("Could not save a message from %s", message.topic)
                client.disconnect()
                return
            client.ack(message.mid, message.qos)

        client.on_connect = on_connect
        client.on_message = on_message
        client.connect_async(settings.MQTT_HOST, settings.MQTT_PORT, keepalive=60)
        while True:
            client.loop_forever(retry_first_connection=True)
            time.sleep(5)           # only reached after a message could not be saved
