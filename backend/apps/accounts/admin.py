from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import AuthToken, User, UserPreference, UserSessionRecord


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("email", "username", "full_name", "email_verified", "mfa_enabled", "is_staff", "is_active", "date_joined")
    list_filter = ("email_verified", "mfa_enabled", "is_staff", "is_active")
    search_fields = ("email", "username", "full_name")
    ordering = ("-date_joined",)
    exclude = ("mfa_secret",)
    readonly_fields = ("date_joined", "last_login", "last_password_change_at", "terms_accepted_at")


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "primary_location", "target_experience_level", "search_schedule", "browser_engine")
    search_fields = ("user__email",)


@admin.register(AuthToken)
class AuthTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "purpose", "expires_at", "used_at", "created_at")
    list_filter = ("purpose",)
    readonly_fields = ("user", "purpose", "token_hash", "expires_at", "used_at", "created_at")


@admin.register(UserSessionRecord)
class UserSessionRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "ip_address", "remember_me", "created_at", "last_seen_at", "revoked_at")
    list_filter = ("remember_me",)
    readonly_fields = ("user", "session_key", "ip_address", "user_agent", "remember_me", "created_at", "last_seen_at", "expires_at", "revoked_at")
