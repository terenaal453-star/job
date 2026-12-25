from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.jobs.models import Job
from apps.jobs.serializers import JobMatchSummarySerializer
from .services import evaluate_job_match, match_jobs_for_user


class RecomputeMatchesView(APIView):
    def post(self, request):
        count = match_jobs_for_user(request.user)
        return Response({"recomputed": count})


class JobMatchExplainView(APIView):
    def get(self, request, job_id):
        job = Job.objects.filter(id=job_id).first()
        if not job:
            return Response({"detail": "Job not found."}, status=status.HTTP_404_NOT_FOUND)
        match = evaluate_job_match(request.user, job)
        return Response(JobMatchSummarySerializer(match).data)
