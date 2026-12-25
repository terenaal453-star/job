from django.urls import path
from . import views

urlpatterns = [
    path("", views.CompanyListCreateView.as_view(), name="company-list"),
    path("<uuid:pk>/", views.CompanyDetailView.as_view(), name="company-detail"),
    path("<uuid:pk>/scan/", views.CompanyScanNowView.as_view(), name="company-scan"),
]
