from django.urls import path
from . import views

urlpatterns = [
    path("csrf/", views.CsrfTokenView.as_view(), name="auth-csrf"),
    path("register/", views.RegisterView.as_view(), name="auth-register"),
    path("verify-email/", views.VerifyEmailView.as_view(), name="auth-verify-email"),
    path("resend-verification/", views.ResendVerificationView.as_view(), name="auth-resend-verification"),
    path("login/", views.LoginView.as_view(), name="auth-login"),
    path("logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("forgot-password/", views.ForgotPasswordView.as_view(), name="auth-forgot-password"),
    path("reset-password/", views.ResetPasswordView.as_view(), name="auth-reset-password"),
    path("change-password/", views.ChangePasswordView.as_view(), name="auth-change-password"),
    path("sessions/", views.SessionsListView.as_view(), name="auth-sessions"),
    path("sessions/logout-all/", views.LogoutAllSessionsView.as_view(), name="auth-sessions-logout-all"),
    path("sessions/<uuid:pk>/", views.RevokeSessionView.as_view(), name="auth-session-revoke"),
    path("mfa/setup/", views.MFASetupView.as_view(), name="auth-mfa-setup"),
    path("mfa/enable/", views.MFAEnableView.as_view(), name="auth-mfa-enable"),
    path("mfa/disable/", views.MFADisableView.as_view(), name="auth-mfa-disable"),
    path("me/", views.MeView.as_view(), name="auth-me"),
    path("preferences/", views.UserPreferenceView.as_view(), name="auth-preferences"),
    path("export/", views.DataExportView.as_view(), name="auth-export"),
    path("account/", views.AccountDeleteView.as_view(), name="auth-delete"),
]
