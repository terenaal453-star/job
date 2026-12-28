from django.urls import path
from . import views

urlpatterns = [
    path("sessions/", views.BrowserSessionListCreateView.as_view(), name="browser-sessions"),
    path("sessions/<uuid:pk>/", views.BrowserSessionDetailView.as_view(), name="browser-session-detail"),
    path("selenium/status/", views.SeleniumStatusView.as_view(), name="selenium-status"),
    path("selenium/scan-url/", views.SeleniumScanUrlView.as_view(), name="selenium-scan-url"),
    path("selenium/open-login/", views.SeleniumOpenLoginView.as_view(), name="selenium-open-login"),
    path("stop-managed/", views.BrowserStopManagedView.as_view(), name="browser-stop-managed"),
]
