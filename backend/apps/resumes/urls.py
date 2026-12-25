from django.urls import path
from . import views

urlpatterns = [
    path("", views.ResumeListView.as_view(), name="resume-list"),
    path("upload/", views.ResumeUploadView.as_view(), name="resume-upload"),
    path("<uuid:pk>/", views.ResumeDetailView.as_view(), name="resume-detail"),
    path("<uuid:pk>/reparse/", views.ResumeReparseView.as_view(), name="resume-reparse"),
    path("<uuid:pk>/download/", views.ResumeDownloadView.as_view(), name="resume-download"),
    path("<uuid:pk>/tailor/", views.TailorResumeView.as_view(), name="resume-tailor"),
    path("versions/<uuid:pk>/download/", views.ResumeVersionDownloadView.as_view(), name="resume-version-download"),
]
