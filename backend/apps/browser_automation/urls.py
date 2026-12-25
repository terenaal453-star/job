from django.urls import path
from . import views

urlpatterns = [
    path("sessions/", views.BrowserSessionListCreateView.as_view(), name="browser-sessions"),
    path("sessions/<uuid:pk>/", views.BrowserSessionDetailView.as_view(), name="browser-session-detail"),
]
