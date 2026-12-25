from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from .models import User, UserPreference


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
            "date_joined",
            "preferences",
        )
        read_only_fields = ("id", "date_joined")


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    full_name = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        email = validated_data["email"]
        username = (validated_data.get("username") or "").strip() or email.split("@")[0]
        base_username = username
        counter = 1
        while User.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1
        user = User.objects.create_user(
            username=username,
            email=email,
            password=validated_data["password"],
            full_name=validated_data.get("full_name", "").strip(),
        )
        return user


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(help_text="Email or username")
    password = serializers.CharField(write_only=True)
