from django.utils.text import slugify
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit
from core.permissions import IsCompanyOwnerOrReadOnly
from .models import Company
from .serializers import CompanySerializer
from .services import ensure_seed_companies, probe_company_careers


class CompanyListCreateView(generics.ListCreateAPIView):
    serializer_class = CompanySerializer
    filterset_fields = ["ats_platform", "connector_status", "company_type", "hires_freshers"]
    search_fields = ["name", "industry", "website"]

    def get_queryset(self):
        ensure_seed_companies()
        return Company.objects.all()

    def create(self, request, *args, **kwargs):
        name = (request.data.get("name") or "").strip()
        careers_url = (request.data.get("careers_url") or "").strip()
        website = (request.data.get("website") or "").strip()
        if not name:
            return Response({"detail": "Company name is required."}, status=status.HTTP_400_BAD_REQUEST)

        ats_platform = request.data.get("ats_platform") or "unknown"
        ats_token = (request.data.get("ats_board_token") or "").strip()
        if (ats_platform == "unknown" or not ats_token) and careers_url:
            detected_ats, detected_token = probe_company_careers(careers_url)
            if detected_ats != "unknown":
                ats_platform = detected_ats
                ats_token = detected_token

        base_slug = slugify(name) or "company"
        slug = base_slug
        n = 1
        while Company.objects.filter(slug=slug).exists():
            slug = f"{base_slug}-{n}"
            n += 1

        method = (
            "ats_api_and_form"
            if ats_platform in {"greenhouse", "lever", "ashby", "smartrecruiters", "workable"}
            else "career_page_form"
        )
        company = Company.objects.create(
            name=name,
            slug=slug,
            website=website,
            careers_url=careers_url,
            ats_platform=ats_platform,
            ats_board_token=ats_token,
            industry=request.data.get("industry", ""),
            company_type=request.data.get("company_type", "product"),
            locations=request.data.get("locations", []),
            hires_freshers=bool(request.data.get("hires_freshers", True)),
            application_method=method,
            added_by=request.user,
        )
        log_audit(request.user, "company.add", "Company", str(company.id), {"name": name, "ats": ats_platform}, request=request)
        return Response(CompanySerializer(company).data, status=status.HTTP_201_CREATED)


class CompanyDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CompanySerializer
    permission_classes = [IsCompanyOwnerOrReadOnly]
    queryset = Company.objects.all()


class CompanyScanNowView(APIView):
    def post(self, request, pk):
        company = generics.get_object_or_404(Company, pk=pk)
        from apps.job_sources.connectors import sync_company_jobs
        from apps.matching.services import match_jobs_for_user

        created_count, total_count, error = sync_company_jobs(company)
        if not error:
            match_jobs_for_user(request.user)
        return Response(
            {
                "company": CompanySerializer(company).data,
                "new_jobs": created_count,
                "total_jobs_fetched": total_count,
                "error": error,
            }
        )
