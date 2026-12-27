import django.db.models.deletion
from django.db import migrations, models


def fill_codes(apps, schema_editor):
    """Give existing rooms a code: ROOM-A for "Discussion Room A", otherwise ROOM-<id>."""
    Room = apps.get_model("rooms", "Room")
    used = set()
    for room in Room.objects.order_by("id"):
        last = room.name.split()[-1].upper() if room.name.split() else ""
        code = f"ROOM-{last}"
        if not (last.isascii() and last.isalnum() and len(last) <= 5) or code in used:
            code = f"ROOM-ID{room.id}"
        used.add(code)
        room.code = code
        room.save(update_fields=["code"])


class Migration(migrations.Migration):

    dependencies = [("rooms", "0001_initial")]

    operations = [
        migrations.AddField("room", "code", models.SlugField(max_length=20, null=True, db_index=False)),
        migrations.RunPython(fill_codes, migrations.RunPython.noop),
        migrations.AlterField("room", "code", models.SlugField(max_length=20, unique=True)),
        migrations.CreateModel(
            name="Camera",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("DOOR", "Door (face recognition)"), ("ROOM", "Room (rubbish check)")], max_length=10)),
                ("name", models.CharField(max_length=50)),
                ("is_active", models.BooleanField(default=True)),
                ("room", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="cameras", to="rooms.room")),
            ],
            options={
                "ordering": ["room", "kind"],
                "constraints": [models.UniqueConstraint(fields=("room", "kind"), name="one_camera_per_kind_per_room")],
            },
        ),
    ]
