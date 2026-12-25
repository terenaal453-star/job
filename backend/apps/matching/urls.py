from django.urls import path
from . import views

urlpatterns = [
    path("recompute/", views.RecomputeMatchesView.as_view(), name="matching-recompute"),
    path("<uuid:job_id>/explain/", views.JobMatchExplainView.as_view(), name="matching-explain"),
]
