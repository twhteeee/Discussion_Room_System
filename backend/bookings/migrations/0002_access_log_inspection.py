import uuid

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def fill_existing_logs(apps, schema_editor):
    """Old rows need their own event_id, and their scan time is the time they were received."""
    AccessLog = apps.get_model("bookings", "AccessLog")
    for log in AccessLog.objects.all():
        log.event_id = uuid.uuid4()
        log.scanned_at = log.timestamp
        log.save(update_fields=["event_id", "scanned_at"])


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0001_initial"),
        ("rooms", "0002_room_code_camera"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterModelOptions(name="accesslog", options={"ordering": ["-scanned_at"]}),
        migrations.AddField("accesslog", "event_id", models.UUIDField(null=True, editable=False)),
        migrations.AddField(
            "accesslog", "camera",
            models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="rooms.camera"),
        ),
        migrations.AddField(
            "accesslog", "door",
            models.CharField(
                choices=[("OPENED", "Opened"), ("FAILED", "Failed"), ("NOT_OPENED", "Not opened")],
                default="NOT_OPENED", max_length=10,
            ),
        ),
        migrations.AddField("accesslog", "snapshot", models.FileField(blank=True, upload_to="snapshots/%Y/%m/")),
        migrations.AddField("accesslog", "scanned_at", models.DateTimeField(default=django.utils.timezone.now)),
        migrations.RunPython(fill_existing_logs, migrations.RunPython.noop),
        migrations.AlterField(
            "accesslog", "event_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.CreateModel(
            name="Inspection",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("before_photo", models.FileField(blank=True, upload_to="inspections/%Y/%m/")),
                ("after_photo", models.FileField(blank=True, upload_to="inspections/%Y/%m/")),
                ("result", models.CharField(
                    choices=[("PENDING", "Waiting for photos"), ("CLEAN", "Clean"),
                             ("DIRTY", "Rubbish found"), ("UNSURE", "Needs review")],
                    default="PENDING", max_length=10)),
                ("score", models.FloatField(blank=True, null=True)),
                ("detections", models.JSONField(blank=True, null=True)),
                ("note", models.CharField(blank=True, max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("booking", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,
                                                 related_name="inspection", to="bookings.booking")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                  to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
