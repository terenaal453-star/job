from django.urls import path
from . import views

urlpatterns = [
    path("profile/", views.CandidateProfileView.as_view(), name="candidate-profile"),
    path("educations/", views.EducationListCreateView.as_view(), name="candidate-educations"),
    path("educations/<uuid:pk>/", views.EducationDetailView.as_view(), name="candidate-education-detail"),
    path("skills/", views.SkillListCreateView.as_view(), name="candidate-skills"),
    path("skills/<uuid:pk>/", views.SkillDetailView.as_view(), name="candidate-skill-detail"),
    path("projects/", views.ProjectListCreateView.as_view(), name="candidate-projects"),
    path("projects/<uuid:pk>/", views.ProjectDetailView.as_view(), name="candidate-project-detail"),
    path("experiences/", views.ExperienceListCreateView.as_view(), name="candidate-experiences"),
    path("experiences/<uuid:pk>/", views.ExperienceDetailView.as_view(), name="candidate-experience-detail"),
    path("certifications/", views.CertificationListCreateView.as_view(), name="candidate-certifications"),
    path("certifications/<uuid:pk>/", views.CertificationDetailView.as_view(), name="candidate-certification-detail"),
]
