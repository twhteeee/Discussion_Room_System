import json
import re
from unittest.mock import patch

import cv2
import numpy as np
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from . import face_engine
from .models import FaceEmbedding, User

ACCOUNT = {"name": "Ali", "matric_no": "a123456", "email": "Ali@student.upm.edu.my", "password": "blue-River-77"}


def photos(count=3):
    return [SimpleUploadedFile(f"{i}.jpg", b"photo", "image/jpeg") for i in range(count)]


class AccountTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def register(self, **changes):
        return self.client.post("/api/auth/register/", ACCOUNT | changes)

    def login(self):
        return self.client.post("/api/auth/login/", {"email": ACCOUNT["email"], "password": ACCOUNT["password"]})

    def verify(self, message=-1):
        token = re.search(r"token=(\S+)", mail.outbox[message].body)[1]
        return self.client.post("/api/auth/verify/", {"token": token})

    def test_register_verify_login(self):
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.login().status_code, 400)          # not verified yet
        self.assertEqual(self.verify().status_code, 200)
        user = self.login().json()["user"]
        self.assertEqual((user["matric_no"], user["has_face"], user["is_admin"]), ("A123456", False, False))

    def test_only_upm_emails(self):
        self.assertEqual(self.register(email="ali@gmail.com").status_code, 400)
        self.assertEqual(self.register(email="ali@evil-upm.edu.my").status_code, 400)

    def test_old_link_cannot_verify_a_newer_sign_up(self):
        self.register(password="somebody-Else-1")
        self.register()
        self.assertEqual(self.verify(0).status_code, 400)
        self.assertEqual(self.verify(1).status_code, 200)

    def test_disabled_account_cannot_come_back(self):
        self.register()
        self.verify()
        self.login()
        User.objects.update(is_active=False)
        self.assertEqual(self.verify().status_code, 400)
        self.assertEqual(self.register().status_code, 400)

    def test_csrf_is_checked(self):
        self.assertEqual(APIClient(enforce_csrf_checks=True).post("/api/auth/login/", {}).status_code, 403)

    def test_face_needs_consent_and_can_be_removed(self):
        user = User.objects.create_user("ali", ACCOUNT["email"], "x")
        self.client.force_authenticate(user)
        with patch("accounts.face_engine.embed", return_value=np.eye(128)[0]):
            self.assertEqual(self.client.post("/api/face/", {"photos": photos()}).status_code, 400)
            self.assertEqual(self.client.post("/api/face/", {"photos": photos(1), "consent": "true"}).status_code, 400)
            response = self.client.post("/api/face/", {"photos": photos(), "consent": "true"})
        self.assertTrue(response.json()["user"]["has_face"])
        self.assertEqual(len(user.face_embeddings.get().vector), 128)
        self.assertFalse(self.client.delete("/api/face/").json()["user"]["has_face"])

    def test_photos_of_different_people_are_refused(self):
        with patch("accounts.face_engine.embed", side_effect=list(np.eye(128)[:3])):
            with self.assertRaises(face_engine.FaceError):
                face_engine.enrol([b"1", b"2", b"3"])

    def test_photo_without_a_face(self):
        if not (face_engine.settings.FACE_MODEL_DIR / "face_recognition_sface_2021dec.onnx").exists():
            self.skipTest("SFace model is not downloaded")
        blank = cv2.imencode(".jpg", np.zeros((300, 300, 3), np.uint8))[1].tobytes()
        with self.assertRaisesMessage(face_engine.FaceError, "No face found"):
            face_engine.embed(blank)
        with self.assertRaisesMessage(face_engine.FaceError, "cannot be read"):
            face_engine.embed(b"not a photo")


def raw_vector():
    """What somebody with a copy of the database would see."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT vector FROM accounts_faceembedding")
        return cursor.fetchone()[0]


class FaceEncryptionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ali", ACCOUNT["email"], "x")
        self.vector = [0.123456] * 128
        FaceEmbedding.objects.create(user=self.user, vector=self.vector, consent_given=True)

    def test_unreadable_in_the_database(self):
        self.assertNotIn("0.123456", raw_vector())
        self.assertEqual(FaceEmbedding.objects.get().vector, self.vector)

    def test_wrong_or_missing_key(self):
        for key in ("", "wrong", "b3RoZXIga2V5LCBub3QgdGhlIHJpZ2h0IG9uZSEhISE="):
            with override_settings(FACE_KEY=key), self.assertRaises(ImproperlyConfigured):
                FaceEmbedding.objects.get()

    def test_admin_hides_the_numbers(self):
        self.client.force_login(User.objects.create_superuser("boss", "boss@upm.edu.my", "x"))
        url = "/admin/accounts/faceembedding/"
        for page in (url, f"{url}{FaceEmbedding.objects.get().pk}/change/"):
            response = self.client.get(page)
            self.assertContains(response, "sface_2021dec")
            self.assertNotContains(response, "0.123456")

    def test_delete_and_date(self):
        client = APIClient()
        client.force_authenticate(self.user)
        self.assertTrue(client.get("/api/auth/me/").json()["user"]["face_registered_at"])
        self.assertIsNone(client.delete("/api/face/").json()["user"]["face_registered_at"])
        self.assertEqual(FaceEmbedding.objects.count(), 0)


class EncryptMigrationTest(TransactionTestCase):
    def migrate(self, name):
        executor = MigrationExecutor(connection)
        executor.migrate([("accounts", name)])
        return MigrationExecutor(connection).loader.project_state([("accounts", name)]).apps

    def test_existing_faces_survive_both_ways(self):
        vector = [round(i / 1000, 6) for i in range(128)]
        try:
            old = self.migrate("0002_face_embedding")
            user = old.get_model("accounts", "User").objects.create(username="a", email="a@upm.edu.my")
            old.get_model("accounts", "FaceEmbedding").objects.create(user=user, vector=vector, consent_given=True)
            self.migrate("0003_encrypt_face_vector")
            self.assertNotIn("0.127", raw_vector())
            self.assertEqual(FaceEmbedding.objects.get().vector, vector)
            self.migrate("0002_face_embedding")
            self.assertEqual(json.loads(raw_vector()), vector)
        finally:
            self.migrate("0003_encrypt_face_vector")
