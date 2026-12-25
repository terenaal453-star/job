from rest_framework.response import Response
from rest_framework.views import APIView
from .client import AIProviderClient


class AIHealthView(APIView):
    def get(self, request):
        prefs = getattr(request.user, "preferences", None)
        provider = prefs.ai_provider if prefs else "local"
        client = AIProviderClient(provider=provider, allow_external_pii=bool(prefs and prefs.allow_external_ai))
        return Response(client.health_check())
