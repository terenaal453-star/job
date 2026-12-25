from django.urls import path
from . import views

urlpatterns = [
    path("", views.CandidateMemoryListCreateView.as_view(), name="memory-list"),
    path("resolve/", views.CandidateMemoryResolveView.as_view(), name="memory-resolve"),
    path("<uuid:pk>/", views.CandidateMemoryDetailView.as_view(), name="memory-detail"),
]
