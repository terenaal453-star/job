import shutil
import time
from datetime import timedelta
from pathlib import Path

import pyotp
from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.db import transaction
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit
from .models import User, UserPreference, UserSessionRecord
from .serializers import (
    AccountDeleteSerializer,
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    MFADisableSerializer,
    MFAVerifySerializer,
    RegisterSerializer,
    ResendVerificationSerializer,
    ResetPasswordSerializer,
    UserPreferenceSerializer,
    UserSerializer,
    UserSessionRecordSerializer,
    VerifyEmailSerializer,
)
from .tokens import (
    consume_auth_token,
    issue_auth_token,
    record_user_session,
    revoke_other_sessions,
    revoke_session_by_key,
    send_password_changed_email,
    send_password_reset_email,
    send_verification_email,
)

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES_BASE = 5


class CsrfTokenView(APIView):
    permission_classes = [permissions.AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "register"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        # Generic non-enumerating response for duplicate emails
        existing = User.objects.filter(email=email).first()
        if existing:
            if not existing.email_verified:
                raw_token = issue_auth_token(existing, "email_verification", ttl_minutes=60 * 24)
                send_verification_email(existing, raw_token)
            log_audit(None, "user.register_duplicate_suppressed", "User", "", request=request)
            return Response(
                {
                    "detail": "If this email can be registered, a verification link has been sent. Please check your email inbox."
                },
                status=status.HTTP_202_ACCEPTED,
            )

        with transaction.atomic():
            user = serializer.save()
            UserPreference.objects.get_or_create(user=user)
            raw_token = issue_auth_token(user, "email_verification", ttl_minutes=60 * 24)

        send_verification_email(user, raw_token)
        log_audit(user, "user.register", "User", str(user.id), request=request)
        return Response(
            {
                "detail": "If this email can be registered, a verification link has been sent. Please check your email inbox."
            },
            status=status.HTTP_202_ACCEPTED,
        )


class VerifyEmailView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "verify_email"

    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = consume_auth_token(serializer.validated_data["token"], "email_verification")
        if not user:
            return Response(
                {"detail": "This verification link is invalid or has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.email_verified = True
        user.save(update_fields=["email_verified", "updated_at"])
        log_audit(user, "user.email_verified", "User", str(user.id), request=request)
        return Response({"detail": "Your email address has been verified. You can now sign in."})


class ResendVerificationView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "verify_email"

    def post(self, request):
        serializer = ResendVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        user = User.objects.filter(email=email, is_active=True).first()
        if user and not user.email_verified:
            raw_token = issue_auth_token(user, "email_verification", ttl_minutes=60 * 24)
            send_verification_email(user, raw_token)
        return Response({"detail": "If an unverified account exists for that email, a new verification link has been sent."})


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        password = serializer.validated_data["password"]
        remember_me = bool(serializer.validated_data.get("remember_me", False))
        mfa_code = (serializer.validated_data.get("mfa_code") or "").strip()

        matched_user = User.objects.filter(email=email).first()
        if not matched_user:
            # Also support username lookup only for legacy local/CLI compatibility
            matched_user = User.objects.filter(username=email).first()

        now = timezone.now()
        if matched_user and matched_user.locked_until and matched_user.locked_until > now:
            if not getattr(settings, "TESTING", False):
                time.sleep(0.4)
            log_audit(None, "user.login_locked", "User", "", request=request)
            return Response(
                {"detail": "Invalid email or password. Too many failed attempts may temporarily lock access."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        user = None
        if matched_user:
            user = authenticate(request, username=matched_user.username, password=password)

        if not user:
            if matched_user:
                matched_user.failed_login_attempts += 1
                if matched_user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
                    lock_mult = max(1, matched_user.failed_login_attempts - MAX_FAILED_ATTEMPTS + 1)
                    matched_user.locked_until = now + timedelta(minutes=min(60, LOCKOUT_MINUTES_BASE * lock_mult))
                matched_user.save(update_fields=["failed_login_attempts", "locked_until", "updated_at"])
            if not getattr(settings, "TESTING", False):
                time.sleep(min(1.5, 0.2 * (matched_user.failed_login_attempts if matched_user else 1)))
            log_audit(None, "user.login_failed", "User", "", request=request)
            return Response(
                {"detail": "Invalid email or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            return Response(
                {"detail": "Invalid email or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.email_verified:
            return Response(
                {
                    "detail": "Please verify your email address before signing in.",
                    "code": "email_not_verified",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if user.mfa_enabled:
            if not mfa_code:
                return Response(
                    {"detail": "Enter the 6-digit code from your authenticator app.", "code": "mfa_required"},
                    status=status.HTTP_403_FORBIDDEN,
                )
            totp = pyotp.TOTP(user.mfa_secret)
            if not totp.verify(mfa_code, valid_window=1):
                log_audit(user, "user.mfa_failed", "User", str(user.id), request=request)
                return Response(
                    {"detail": "Invalid authentication code.", "code": "mfa_invalid"},
                    status=status.HTTP_401_UNAUTHORIZED,
                )

        # Reset brute-force counters
        if user.failed_login_attempts or user.locked_until:
            user.failed_login_attempts = 0
            user.locked_until = None
            user.save(update_fields=["failed_login_attempts", "locked_until", "updated_at"])

        # Authenticate & protect against session fixation by rotating session key
        login(request, user)
        request.session.cycle_key()
        if remember_me:
            request.session.set_expiry(getattr(settings, "REMEMBER_ME_AGE_SECONDS", 60 * 60 * 24 * 14))
        else:
            # 0 => expires on browser close (and capped server-side in record_user_session)
            request.session.set_expiry(0)

        record_user_session(user, request, remember_me=remember_me)
        log_audit(user, "user.login", "User", str(user.id), {"remember_me": remember_me}, request=request)
        return Response({"user": UserSerializer(user).data})


class LogoutView(APIView):
    def post(self, request):
        sk = getattr(request.session, "session_key", None)
        if sk:
            revoke_session_by_key(request.user, sk)
        log_audit(request.user, "user.logout", "User", str(request.user.id), request=request)
        logout(request)
        resp = Response({"detail": "Logged out successfully."})
        resp.delete_cookie(settings.SESSION_COOKIE_NAME)
        return resp


class ForgotPasswordView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        user = User.objects.filter(email=email, is_active=True).first()
        if user:
            raw_token = issue_auth_token(user, "password_reset", ttl_minutes=30)
            send_password_reset_email(user, raw_token)
            log_audit(user, "user.password_reset_requested", "User", str(user.id), request=request)
        return Response(
            {"detail": "If an account exists for that email, a password reset link has been sent."}
        )


class ResetPasswordView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = consume_auth_token(serializer.validated_data["token"], "password_reset")
        if not user:
            return Response(
                {"detail": "This password reset link is invalid or has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.set_password(serializer.validated_data["password"])
        user.last_password_change_at = timezone.now()
        user.failed_login_attempts = 0
        user.locked_until = None
        user.save(update_fields=["password", "last_password_change_at", "failed_login_attempts", "locked_until", "updated_at"])
        revoke_other_sessions(user, keep_session_key=None)
        send_password_changed_email(user)
        log_audit(user, "user.password_reset_completed", "User", str(user.id), request=request)
        return Response({"detail": "Password has been reset successfully. Please sign in with your new password."})


class ChangePasswordView(APIView):
    throttle_scope = "auth"

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"user": request.user})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.last_password_change_at = timezone.now()
        user.save(update_fields=["password", "last_password_change_at", "updated_at"])
        update_session_auth_hash(request, user)
        revoked = revoke_other_sessions(user, keep_session_key=request.session.session_key)
        send_password_changed_email(user)
        log_audit(user, "user.password_changed", "User", str(user.id), {"revoked_sessions": revoked}, request=request)
        return Response({"detail": "Password changed successfully. Other sessions have been signed out.", "revoked_sessions": revoked})


class SessionsListView(APIView):
    def get(self, request):
        now = timezone.now()
        records = UserSessionRecord.objects.filter(
            user=request.user, revoked_at__isnull=True
        ).exclude(expires_at__lt=now)
        return Response(UserSessionRecordSerializer(records, many=True, context={"request": request}).data)


class RevokeSessionView(APIView):
    def delete(self, request, pk):
        rec = get_object_or_404(UserSessionRecord, pk=pk, user=request.user, revoked_at__isnull=True)
        is_current = bool(request.session.session_key) and rec.session_key == request.session.session_key
        revoke_session_by_key(request.user, rec.session_key)
        log_audit(request.user, "user.session_revoked", "UserSessionRecord", str(rec.id), request=request)
        if is_current:
            logout(request)
        return Response({"detail": "Session revoked.", "logged_out_current": is_current})


class LogoutAllSessionsView(APIView):
    def post(self, request):
        include_current = bool(request.data.get("include_current", False))
        keep_key = None if include_current else request.session.session_key
        count = revoke_other_sessions(request.user, keep_session_key=keep_key)
        log_audit(request.user, "user.sessions_logout_all", "User", str(request.user.id), {"revoked": count, "include_current": include_current}, request=request)
        if include_current:
            logout(request)
        resp = Response({"detail": f"Signed out {count} session(s).", "revoked_count": count})
        if include_current:
            resp.delete_cookie(settings.SESSION_COOKIE_NAME)
        return resp


class MFASetupView(APIView):
    throttle_scope = "mfa"

    def post(self, request):
        user = request.user
        if user.mfa_enabled:
            return Response({"detail": "MFA is already enabled."}, status=status.HTTP_400_BAD_REQUEST)
        secret = pyotp.random_base32()
        user.mfa_secret = secret
        user.save(update_fields=["mfa_secret", "updated_at"])
        otpauth_uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="JobPilot")
        return Response({"secret": secret, "otpauth_uri": otpauth_uri})


class MFAEnableView(APIView):
    throttle_scope = "mfa"

    def post(self, request):
        serializer = MFAVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.mfa_secret:
            return Response({"detail": "Run MFA setup first."}, status=status.HTTP_400_BAD_REQUEST)
        totp = pyotp.TOTP(user.mfa_secret)
        if not totp.verify(serializer.validated_data["code"].strip(), valid_window=1):
            return Response({"detail": "Invalid authenticator code."}, status=status.HTTP_400_BAD_REQUEST)
        user.mfa_enabled = True
        user.save(update_fields=["mfa_enabled", "updated_at"])
        log_audit(user, "user.mfa_enabled", "User", str(user.id), request=request)
        return Response({"detail": "Two-factor authentication (TOTP) enabled.", "mfa_enabled": True})


class MFADisableView(APIView):
    throttle_scope = "mfa"

    def post(self, request):
        serializer = MFADisableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["password"]):
            return Response({"detail": "Current password is incorrect."}, status=status.HTTP_400_BAD_REQUEST)
        code = (serializer.validated_data.get("code") or "").strip()
        if user.mfa_enabled and user.mfa_secret and code:
            if not pyotp.TOTP(user.mfa_secret).verify(code, valid_window=1):
                return Response({"detail": "Invalid authenticator code."}, status=status.HTTP_400_BAD_REQUEST)
        user.mfa_enabled = False
        user.mfa_secret = ""
        user.save(update_fields=["mfa_enabled", "mfa_secret", "updated_at"])
        log_audit(user, "user.mfa_disabled", "User", str(user.id), request=request)
        return Response({"detail": "Two-factor authentication disabled.", "mfa_enabled": False})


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
        serializer = AccountDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["password"]):
            return Response({"detail": "Incorrect password."}, status=status.HTTP_400_BAD_REQUEST)

        user_id = str(user.id)
        for resume in user.resumes.all():
            if resume.file and Path(resume.file.path).exists():
                Path(resume.file.path).unlink(missing_ok=True)
        for rv in user.resume_versions.all():
            if rv.file and Path(rv.file.path).exists():
                Path(rv.file.path).unlink(missing_ok=True)
        for folder in [
            Path(settings.MEDIA_ROOT) / "resumes" / user_id,
            Path(settings.EXPORT_ROOT) / user_id,
            Path(settings.BROWSER_PROFILE_ROOT) / user_id,
            Path(settings.BROWSER_PROFILE_ROOT) / "selenium" / user_id,
        ]:
            if folder.exists():
                shutil.rmtree(folder, ignore_errors=True)

        # Clean up live preview JPEG screenshots for this user's applications
        preview_dir = Path(settings.MEDIA_ROOT) / "live_previews"
        for app_id in user.applications.values_list("id", flat=True):
            img = preview_dir / f"{app_id}.jpg"
            if img.exists():
                img.unlink(missing_ok=True)

        revoke_other_sessions(user, keep_session_key=None)
        logout(request)
        user.delete()
        resp = Response({"detail": "Account and associated personal data deleted."})
        resp.delete_cookie(settings.SESSION_COOKIE_NAME)
        return resp
