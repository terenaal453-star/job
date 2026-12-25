from django.urls import path
from . import views

urlpatterns = [
    path("csrf/", views.CsrfTokenView.as_view(), name="auth-csrf"),
    path("register/", views.RegisterView.as_view(), name="auth-register"),
    path("login/", views.LoginView.as_view(), name="auth-login"),
    path("logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("me/", views.MeView.as_view(), name="auth-me"),
    path("preferences/", views.UserPreferenceView.as_view(), name="auth-preferences"),
    path("export/", views.DataExportView.as_view(), name="auth-export"),
    path("account/", views.AccountDeleteView.as_view(), name="auth-delete"),
]
