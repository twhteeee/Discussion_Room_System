from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.core import signing
from django.core.mail import send_mail
from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import face_engine
from .limits import Limit, client_address
from .models import FaceEmbedding, User
from .permissions import is_admin
from .serializers import RegisterSerializer

VERIFY_SALT = "verify-email"
VERIFY_MAX_AGE = 24 * 60 * 60


def user_data(user):
    face_date = user.face_embeddings.filter(consent_given=True).values_list("created_at", flat=True).first()
    return {
        "id": user.id,
        "name": user.first_name or user.username,
        "email": user.email,
        "matric_no": user.matric_no,
        "is_admin": is_admin(user),
        "has_face": face_date is not None,
        "face_registered_at": face_date,
        "idle_seconds": settings.SESSION_COOKIE_AGE,       # the website warns before this time is over
    }


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """The website calls this first to get the CSRF cookie and find out who is logged in."""
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"user": user_data(request.user) if request.user.is_authenticated else None})


@method_decorator(csrf_protect, name="dispatch")
class PublicView(APIView):
    permission_classes = [AllowAny]

    def get_throttles(self):
        # Many students share one address on campus Wi-Fi, so the strict limit is per account
        limits = [Limit("address", client_address(self.request))]
        email = str(self.request.data.get("email", "")).strip().lower()
        return limits + [Limit("account", email)] if email else limits


class RegisterView(PublicView):
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        # Signing up again before verifying replaces the first attempt. The account only
        # works after the owner of the email address opens the link.
        user = User.objects.filter(email=data["email"], is_active=False, last_login=None).first()
        if user is None:
            if User.objects.filter(username=data["email"]).exists():
                raise ValidationError({"email": ["This account is disabled. Ask an admin."]})
            user = User(email=data["email"], username=data["email"], is_active=False)
        user.first_name = data["name"]
        user.matric_no = data["matric_no"]
        user.set_password(data["password"])
        user.save()
        # The password hash is part of the token, so an older link cannot verify a newer sign-up
        token = signing.dumps([user.pk, user.password[-12:]], salt=VERIFY_SALT)
        send_mail(
            "Verify your Discussion Room account",
            f"Hi {user.first_name},\n\nOpen this link to verify your account (valid for 24 hours):\n"
            f"{settings.FRONTEND_URL}/verify?token={token}\n",
            None, [user.email],
        )
        return Response({"detail": "Check your UPM email to verify your account."}, status=201)


class VerifyView(PublicView):
    def post(self, request):
        try:
            pk, mark = signing.loads(str(request.data.get("token", "")), salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE)
        except signing.BadSignature:
            raise ValidationError({"detail": "This link is invalid or has expired. Please register again."})
        user = User.objects.filter(pk=pk).first()
        if user is None or user.password[-12:] != mark:
            raise ValidationError({"detail": "This link is invalid or has expired. Please register again."})
        if not user.is_active:
            if user.last_login is not None:
                raise ValidationError({"detail": "This account is disabled. Ask an admin."})
            if User.objects.filter(matric_no__iexact=user.matric_no, is_active=True).exists():
                raise ValidationError({"detail": "This student ID is already registered."})
            user.is_active = True
            user.save(update_fields=["is_active"])
        return Response({"detail": "Your account is verified. You can log in now."})


class LoginView(PublicView):
    def post(self, request):
        user = authenticate(request, username=str(request.data.get("email", "")).strip().lower(),
                            password=str(request.data.get("password", "")))
        if user is None:
            raise ValidationError({"detail": "Wrong email or password, or the email is not verified yet."})
        login(request, user)
        return Response({"user": user_data(user)})


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=204)


class MeView(APIView):
    def get(self, request):
        return Response({"user": user_data(request.user)})


class FaceView(APIView):
    """First-time users scan their face with the phone camera. Only the numbers are stored, not the photos."""
    parser_classes = [MultiPartParser]

    def get_throttles(self):
        return [Limit("face", self.request.user.pk)] if self.request.method == "POST" else []

    def post(self, request):
        if request.data.get("consent") != "true":
            raise ValidationError({"detail": "Your consent is needed to use face recognition."})
        photos = request.FILES.getlist("photos")
        if not 3 <= len(photos) <= 5:
            raise ValidationError({"detail": "Send 3 to 5 photos."})
        if any(photo.size > settings.MAX_PHOTO_BYTES for photo in photos):
            raise ValidationError({"detail": "A photo is too large."})
        try:
            vector = face_engine.enrol([photo.read() for photo in photos])
        except face_engine.FaceError as error:
            raise ValidationError({"detail": str(error)})
        with transaction.atomic():
            request.user.face_embeddings.all().delete()
            FaceEmbedding.objects.create(user=request.user, vector=vector, consent_given=True,
                                         model_name=face_engine.MODEL_NAME)
        return Response({"user": user_data(request.user)}, status=201)

    def delete(self, request):
        """Withdraw consent."""
        request.user.face_embeddings.all().delete()
        return Response({"user": user_data(request.user)})
