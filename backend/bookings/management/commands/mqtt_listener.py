import json
import logging
import ssl
import time

import paho.mqtt.client as mqtt
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from bookings.serializers import ScanSerializer
from bookings.services import record_scan
from rooms.models import Device, Room

logger = logging.getLogger(__name__)
TOPICS = [("rooms/+/scan", 1), ("rooms/+/heartbeat", 0)]


def handle_message(topic, payload):
    """The broker only lets each Pi publish under its own room, so the room code in the topic can be trusted."""
    _, code, kind = topic.split("/")
    room = Room.objects.filter(code=code).first()
    if room is None:
        logger.warning("Ignored a message from the unknown room %s", code)
        return
    Device.objects.filter(room=room).update(last_seen=timezone.now())
    if kind == "scan":
        try:
            serializer = ScanSerializer(data=json.loads(payload))
        except ValueError:
            logger.warning("Ignored a scan from %s that is not JSON", code)
            return
        if not serializer.is_valid():
            logger.warning("Ignored a bad scan from %s: %s", code, serializer.errors)
            return
        log = record_scan(room, serializer.validated_data)
        logger.info("%s", log)


class Command(BaseCommand):
    help = "Listen to the Raspberry Pis over MQTT and save every scan. Keep this running."

    def handle(self, **options):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        # A fixed id + clean_session=False: the broker keeps scans for us while this program is stopped.
        # manual_ack: a scan is only confirmed after it is saved in the database.
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="discussion-room-backend",
                             clean_session=False, manual_ack=True)
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)
        if settings.MQTT_TLS:
            client.tls_set(ca_certs=settings.MQTT_CA_CERT, tls_version=ssl.PROTOCOL_TLS_CLIENT)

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
