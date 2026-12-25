from django.urls import path
from . import views

urlpatterns = [
    path("", views.JobSourceListView.as_view(), name="job-sources-list"),
    path("<uuid:pk>/", views.JobSourceToggleView.as_view(), name="job-source-toggle"),
    path("discover/", views.TriggerDiscoveryView.as_view(), name="job-sources-discover"),
]
