import json

from django.db import migrations, models

import accounts.fields
from accounts.fields import decrypt, encrypt


def check_key(apps, schema_editor):
    """Stop before anything is changed if FACE_KEY is missing."""
    decrypt(encrypt([0.5]))


def encrypt_rows(apps, schema_editor):
    FaceEmbedding = apps.get_model("accounts", "FaceEmbedding")
    for row in FaceEmbedding.objects.all():
        if row.vector.startswith("["):          # not encrypted yet, so running this again is safe
            vector = json.loads(row.vector)
            row.vector = encrypt(vector)
            assert decrypt(row.vector) == vector
            row.save(update_fields=["vector"])


def decrypt_rows(apps, schema_editor):
    FaceEmbedding = apps.get_model("accounts", "FaceEmbedding")
    for row in FaceEmbedding.objects.all():
        if not row.vector.startswith("["):
            row.vector = json.dumps(decrypt(row.vector))
            row.save(update_fields=["vector"])


class Migration(migrations.Migration):

    dependencies = [("accounts", "0002_face_embedding")]

    operations = [
        migrations.RunPython(check_key, migrations.RunPython.noop),
        migrations.AlterField("faceembedding", "vector", models.TextField()),
        migrations.RunPython(encrypt_rows, decrypt_rows),
        migrations.AlterField("faceembedding", "vector", accounts.fields.EncryptedJSONField()),
    ]
