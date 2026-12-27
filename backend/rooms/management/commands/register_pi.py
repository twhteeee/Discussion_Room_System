from django.core.management.base import BaseCommand, CommandError

from rooms.models import Camera, Device, Room


class Command(BaseCommand):
    help = "Register the Raspberry Pi of a room (with its two cameras) and print a new secret key."

    def add_arguments(self, parser):
        parser.add_argument("room_code", help="for example ROOM-A")

    def handle(self, room_code, **options):
        room = Room.objects.filter(code=room_code).first()
        if room is None:
            codes = ", ".join(Room.objects.values_list("code", flat=True)) or "none, add a room in /admin first"
            raise CommandError(f"No room has the code {room_code}. Rooms: {codes}")
        device, _ = Device.objects.get_or_create(room=room, defaults={"name": f"Pi {room.code}"})
        Camera.objects.get_or_create(room=room, kind=Camera.Kind.DOOR, defaults={"name": "Door camera"})
        Camera.objects.get_or_create(room=room, kind=Camera.Kind.ROOM, defaults={"name": "Room camera"})
        self.stdout.write("Put these lines in iot/pi_admin/.env on the Pi. The key is shown only once,\n"
                          "and any older key of this Pi stops working.\n")
        self.stdout.write(f"ROOM_ID={room.code}\nDEVICE_KEY={device.issue_key()}")
