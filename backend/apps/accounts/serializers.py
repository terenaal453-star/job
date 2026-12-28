import re
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers
from .models import User, UserPreference, UserSessionRecord


def validate_strong_password(value: str, user=None) -> str:
    """Enforce Django validators plus modern complexity checks."""
    validate_password(value, user=user)
    if not re.search(r"[A-Z]", value):
        raise serializers.ValidationError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", value):
        raise serializers.ValidationError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", value):
        raise serializers.ValidationError("Password must include at least one digit.")
    if not re.search(r"[^A-Za-z0-9]", value):
        raise serializers.ValidationError("Password must include at least one special character.")
    return value


class UserPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserPreference
        exclude = ("id", "user", "created_at", "updated_at")

    def validate(self, attrs):
        weights = {
            "technical": attrs.get("weight_technical", getattr(self.instance, "weight_technical", 30)),
            "role": attrs.get("weight_role", getattr(self.instance, "weight_role", 25)),
            "education": attrs.get("weight_education", getattr(self.instance, "weight_education", 15)),
            "experience": attrs.get("weight_experience", getattr(self.instance, "weight_experience", 15)),
            "location": attrs.get("weight_location", getattr(self.instance, "weight_location", 10)),
            "salary": attrs.get("weight_salary", getattr(self.instance, "weight_salary", 5)),
        }
        if sum(weights.values()) <= 0:
            raise serializers.ValidationError("Matching weights must sum to a positive number.")
        return attrs


class UserSerializer(serializers.ModelSerializer):
    preferences = UserPreferenceSerializer(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "full_name",
            "phone",
            "location",
            "email_verified",
            "mfa_enabled",
            "is_staff",
            "last_password_change_at",
            "date_joined",
            "preferences",
        )
        read_only_fields = (
            "id",
            "username",
            "email",
            "email_verified",
            "mfa_enabled",
            "is_staff",
            "last_password_change_at",
            "date_joined",
        )


class UserSessionRecordSerializer(serializers.ModelSerializer):
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = UserSessionRecord
        fields = ("id", "ip_address", "user_agent", "remember_me", "created_at", "last_seen_at", "expires_at", "is_current")
        read_only_fields = fields

    def get_is_current(self, obj):
        request = self.context.get("request")
        if not request or not hasattr(request, "session"):
            return False
        return bool(request.session.session_key) and obj.session_key == request.session.session_key


class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=10, max_length=128)
    confirm_password = serializers.CharField(write_only=True)
    accept_terms = serializers.BooleanField()

    def validate_full_name(self, value):
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Please enter your full name.")
        return cleaned

    def validate_email(self, value):
        return value.strip().lower()

    def validate_accept_terms(self, value):
        if not value:
            raise serializers.ValidationError("You must accept the Terms of Service and Privacy Policy.")
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        temp_user = User(email=attrs["email"], full_name=attrs["full_name"])
        validate_strong_password(attrs["password"], user=temp_user)
        return attrs

    def create(self, validated_data):
        email = validated_data["email"]
        base_username = re.sub(r"[^a-z0-9._-]+", "", email.split("@")[0].lower()) or "user"
        username = base_username[:120]
        counter = 1
        while User.objects.filter(username=username).exists():
            username = f"{base_username[:110]}{counter}"
            counter += 1
        return User.objects.create_user(
            username=username,
            email=email,
            password=validated_data["password"],
            full_name=validated_data["full_name"],
            email_verified=False,
            terms_accepted_at=timezone.now(),
            last_password_change_at=timezone.now(),
        )


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=True)
    identifier = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True)
    remember_me = serializers.BooleanField(required=False, default=False)
    mfa_code = serializers.CharField(required=False, allow_blank=True, max_length=12)

    def validate(self, attrs):
        email = (attrs.get("email") or attrs.get("identifier") or "").strip().lower()
        if not email:
            raise serializers.ValidationError({"email": "Email address is required."})
        attrs["email"] = email
        return attrs


class VerifyEmailSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=16, max_length=200)


class ResendVerificationSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class ResetPasswordSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=16, max_length=200)
    password = serializers.CharField(write_only=True, min_length=10, max_length=128)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        validate_strong_password(attrs["password"])
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=10, max_length=128)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        user = self.context.get("user")
        if user and not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Current password is incorrect."})
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError({"new_password": "New password must be different from your current password."})
        validate_strong_password(attrs["new_password"], user=user)
        return attrs


class MFAVerifySerializer(serializers.Serializer):
    code = serializers.CharField(min_length=6, max_length=8)


class MFADisableSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)
    code = serializers.CharField(required=False, allow_blank=True, max_length=8)


class AccountDeleteSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)
    confirm_delete = serializers.BooleanField()

    def validate_confirm_delete(self, value):
        if not value:
            raise serializers.ValidationError("Explicit confirmation is required to delete your account.")
        return value
