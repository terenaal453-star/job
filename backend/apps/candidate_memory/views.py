from django.utils import timezone
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_audit
from .models import AnswerVerification, CandidateMemory
from .serializers import CandidateMemorySerializer
from .services import resolve_question_answer, save_candidate_memory_answer


class CandidateMemoryListCreateView(generics.ListCreateAPIView):
    serializer_class = CandidateMemorySerializer
    filterset_fields = ["category", "verification_status", "reuse_permission", "is_sensitive"]
    search_fields = ["original_question", "normalized_question", "answer"]

    def get_queryset(self):
        return CandidateMemory.objects.filter(user=self.request.user)

    def create(self, request, *args, **kwargs):
        question = (request.data.get("original_question") or request.data.get("question") or "").strip()
        answer = (request.data.get("answer") or "").strip()
        if not question or not answer:
            return Response({"detail": "Both question and answer are required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            mem = save_candidate_memory_answer(
                user=request.user,
                question=question,
                answer=answer,
                category=request.data.get("category"),
                source="manual_entry",
                reuse_permission=request.data.get("reuse_permission"),
                confirmed=True,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        log_audit(request.user, "memory.create", "CandidateMemory", str(mem.id), request=request)
        return Response(CandidateMemorySerializer(mem).data, status=status.HTTP_201_CREATED)


class CandidateMemoryDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CandidateMemorySerializer

    def get_queryset(self):
        return CandidateMemory.objects.filter(user=self.request.user)

    def perform_update(self, serializer):
        instance = self.get_object()
        prev = instance.answer
        obj = serializer.save(
            verification_status=self.request.data.get("verification_status", "corrected"),
            last_confirmed_at=timezone.now(),
            confidence=1.0,
        )
        if obj.answer != prev:
            AnswerVerification.objects.create(
                memory=obj,
                verified_by_user=True,
                previous_answer=prev,
                confirmed_answer=obj.answer,
                notes="Updated by candidate",
            )


class CandidateMemoryResolveView(APIView):
    def post(self, request):
        question = (request.data.get("question") or "").strip()
        options = request.data.get("options") or []
        if not question:
            return Response({"detail": "question is required."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resolve_question_answer(request.user, question, options=options))
