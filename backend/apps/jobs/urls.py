from django.urls import path
from . import views

urlpatterns = [
    path("", views.JobListView.as_view(), name="job-list"),
    path("portal-links/", views.PortalSearchLinksView.as_view(), name="job-portal-links"),
    path("import-url/", views.ImportJobUrlView.as_view(), name="job-import-url"),
    path("<uuid:pk>/", views.JobDetailView.as_view(), name="job-detail"),
    path("<uuid:pk>/state/", views.JobActionStateView.as_view(), name="job-state"),
]
