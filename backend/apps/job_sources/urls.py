from django.urls import path
from . import views

urlpatterns = [
    path("", views.JobSourceListView.as_view(), name="job-sources-list"),
    path("discover/", views.TriggerDiscoveryView.as_view(), name="job-sources-discover"),
    path("custom-portal/", views.CustomPortalCreateView.as_view(), name="job-source-custom-create"),
    path("custom-portal/<uuid:pk>/", views.CustomPortalDeleteView.as_view(), name="job-source-custom-delete"),
    path("<uuid:pk>/", views.JobSourceToggleView.as_view(), name="job-source-toggle"),
]
