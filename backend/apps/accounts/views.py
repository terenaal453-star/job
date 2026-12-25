import shutil
from pathlib import Path
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import permissions, status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit
from .models import User, UserPreference
from .serializers import (
    LoginSerializer,
    RegisterSerializer,
    UserPreferenceSerializer,
    UserSerializer,
)


class CsrfTokenView(APIView):
    permission_classes = [permissions.AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        login(request, user)
        token, _ = Token.objects.get_or_create(user=user)
        log_audit(user, "user.register", "User", str(user.id), request=request)
        return Response(
            {"user": UserSerializer(user).data, "token": token.key},
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["identifier"].strip()
        password = serializer.validated_data["password"]

        username = identifier
        if "@" in identifier:
            matched = User.objects.filter(email=identifier.lower()).first()
            if matched:
                username = matched.username

        user = authenticate(request, username=username, password=password)
        if not user:
            log_audit(None, "user.login_failed", "User", identifier, request=request)
            return Response(
                {"detail": "Invalid credentials."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        login(request, user)
        token, _ = Token.objects.get_or_create(user=user)
        log_audit(user, "user.login", "User", str(user.id), request=request)
        return Response({"user": UserSerializer(user).data, "token": token.key})


class LogoutView(APIView):
    def post(self, request):
        log_audit(request.user, "user.logout", "User", str(request.user.id), request=request)
        logout(request)
        return Response({"detail": "Logged out."})


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_audit(request.user, "user.update", "User", str(request.user.id), request=request)
        return Response(serializer.data)


class UserPreferenceView(APIView):
    def get(self, request):
        prefs, _ = UserPreference.objects.get_or_create(user=request.user)
        return Response(UserPreferenceSerializer(prefs).data)

    def patch(self, request):
        prefs, _ = UserPreference.objects.get_or_create(user=request.user)
        serializer = UserPreferenceSerializer(prefs, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_audit(
            request.user,
            "preferences.update",
            "UserPreference",
            str(prefs.id),
            {"fields": list(request.data.keys())},
            request=request,
        )
        return Response(serializer.data)


class DataExportView(APIView):
    def get(self, request):
        from apps.applications.models import Application
        from apps.candidate_memory.models import CandidateMemory
        from apps.candidates.models import CandidateProfile
        from apps.candidates.serializers import CandidateProfileDetailSerializer
        from apps.resumes.models import Resume

        user = request.user
        profile = CandidateProfile.objects.filter(user=user).first()
        resumes = list(
            Resume.objects.filter(user=user).values(
                "id", "title", "role_tag", "original_filename", "file_format", "is_default", "created_at"
            )
        )
        memories = list(
            CandidateMemory.objects.filter(user=user).values(
                "id",
                "original_question",
                "normalized_question",
                "answer",
                "category",
                "verification_status",
                "reuse_permission",
                "last_confirmed_at",
            )
        )
        applications = list(
            Application.objects.filter(user=user).values(
                "id",
                "job__title",
                "job__company__name",
                "job__apply_url",
                "status",
                "match_score",
                "submitted_at",
                "confirmation_reference",
                "created_at",
            )
        )
        log_audit(user, "user.data_export", "User", str(user.id), request=request)
        return Response(
            {
                "user": UserSerializer(user).data,
                "candidate_profile": CandidateProfileDetailSerializer(profile).data if profile else None,
                "resumes": resumes,
                "candidate_memory": memories,
                "applications": applications,
            }
        )


class AccountDeleteView(APIView):
    def delete(self, request):
        user = request.user
        user_id = str(user.id)
        for resume in user.resumes.all():
            if resume.file and Path(resume.file.path).exists():
                Path(resume.file.path).unlink(missing_ok=True)
        browser_dir = Path(settings.BROWSER_PROFILE_ROOT) / user_id
        if browser_dir.exists():
            shutil.rmtree(browser_dir, ignore_errors=True)
        logout(request)
        user.delete()
        return Response({"detail": "Account and associated personal data deleted."})
