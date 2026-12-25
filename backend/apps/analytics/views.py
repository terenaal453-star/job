from datetime import timedelta
from django.db.models import Count
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.applications.models import Application
from apps.candidate_memory.models import CandidateMemory
from apps.companies.models import Company
from apps.jobs.models import Job, SavedJob
from apps.matching.models import JobMatch
from apps.notifications.models import AutomationRun, Notification
from apps.resumes.models import Resume


class DashboardOverviewView(APIView):
    def get(self, request):
        user = request.user
        now = timezone.now()
        week_ago = now - timedelta(days=7)

        apps_qs = Application.objects.filter(user=user)
        status_map = {
            row["status"]: row["count"]
            for row in apps_qs.values("status").annotate(count=Count("id"))
        }

        recent_runs = list(
            AutomationRun.objects.filter(user=user).values(
                "id", "trigger", "status", "new_jobs_found", "matches_updated", "started_at", "finished_at"
            )[:5]
        )
        recent_apps = list(
            apps_qs.select_related("job", "job__company")
            .values(
                "id",
                "job__title",
                "job__company__name",
                "status",
                "match_score",
                "confirmation_reference",
                "updated_at",
            )[:8]
        )
        top_sources = list(
            Job.objects.filter(is_active=True)
            .values("source_code")
            .annotate(count=Count("id"))
            .order_by("-count")[:8]
        )

        return Response(
            {
                "metrics": {
                    "jobs_discovered": Job.objects.filter(is_active=True).count(),
                    "new_jobs_7d": Job.objects.filter(is_active=True, discovered_at__gte=week_ago).count(),
                    "relevant_matches": JobMatch.objects.filter(user=user, overall_score__gte=65.0).count(),
                    "excellent_matches": JobMatch.objects.filter(user=user, classification="excellent").count(),
                    "jobs_shortlisted": SavedJob.objects.filter(user=user, state="shortlisted").count(),
                    "applications_in_progress": status_map.get("in_progress", 0),
                    "applications_submitted": status_map.get("submitted", 0),
                    "applications_awaiting_info": status_map.get("waiting_for_info", 0),
                    "failed_applications": status_map.get("application_failed", 0),
                    "submission_uncertain": status_map.get("submission_uncertain", 0),
                    "interviews": status_map.get("interview_scheduled", 0) + status_map.get("assessment_received", 0),
                    "offers": status_map.get("offer_received", 0),
                    "resumes_uploaded": Resume.objects.filter(user=user, is_active=True).count(),
                    "memory_entries": CandidateMemory.objects.filter(user=user).count(),
                    "companies_tracked": Company.objects.count(),
                    "unread_notifications": Notification.objects.filter(user=user, is_read=False).count(),
                },
                "status_breakdown": status_map,
                "top_sources": top_sources,
                "recent_runs": recent_runs,
                "recent_applications": recent_apps,
            }
        )
