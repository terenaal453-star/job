import json
import logging
import httpx
from django.conf import settings
from core.security import sanitize_untrusted_text
from .vectors import local_embed_text

logger = logging.getLogger(__name__)


class AIProviderClient:
    """
    Provider-independent AI abstraction supporting:
    1. 'local': Deterministic offline NLP + embeddings (default, zero mandatory API keys)
    2. 'ollama': Local Ollama instance when running
    3. 'openai': Optional OpenAI-compatible external endpoint when configured and permitted
    """

    def __init__(self, provider: str | None = None, allow_external_pii: bool = False):
        self.provider = (provider or getattr(settings, "AI_PROVIDER", "local")).lower()
        self.allow_external_pii = allow_external_pii and getattr(
            settings, "ALLOW_EXTERNAL_AI_FOR_PII", False
        )

    def health_check(self) -> dict:
        status = {
            "active_provider": self.provider,
            "local_available": True,
            "ollama_available": False,
            "openai_configured": bool(getattr(settings, "OPENAI_API_KEY", "")),
        }
        try:
            resp = httpx.get(
                f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags",
                timeout=1.5,
            )
            if resp.status_code == 200:
                status["ollama_available"] = True
                status["ollama_models"] = [
                    m.get("name") for m in resp.json().get("models", [])
                ]
        except Exception:
            pass
        return status

    def embed(self, text: str, contains_pii: bool = False) -> list[float]:
        clean, _ = sanitize_untrusted_text(text, max_length=4000)
        if self.provider == "ollama":
            try:
                resp = httpx.post(
                    f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/embeddings",
                    json={"model": settings.OLLAMA_EMBED_MODEL, "prompt": clean},
                    timeout=5.0,
                )
                if resp.status_code == 200 and resp.json().get("embedding"):
                    return resp.json()["embedding"]
            except Exception as exc:
                logger.debug("Ollama embedding fallback to local: %s", exc)
        elif self.provider == "openai" and settings.OPENAI_API_KEY:
            if not contains_pii or self.allow_external_pii:
                try:
                    resp = httpx.post(
                        f"{settings.OPENAI_BASE_URL.rstrip('/')}/embeddings",
                        headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                        json={"model": settings.OPENAI_EMBED_MODEL, "input": clean},
                        timeout=8.0,
                    )
                    if resp.status_code == 200:
                        data = resp.json().get("data", [])
                        if data and data[0].get("embedding"):
                            return data[0]["embedding"]
                except Exception as exc:
                    logger.debug("OpenAI embedding fallback to local: %s", exc)
        return local_embed_text(clean)

    def generate_json(
        self,
        system_prompt: str,
        user_content: str,
        contains_pii: bool = False,
        fallback: dict | None = None,
    ) -> dict:
        """
        Ask configured LLM provider for structured JSON output; safely returns fallback
        if provider is 'local', unreachable, or privacy policy blocks external transfer.
        """
        safe_content, flags = sanitize_untrusted_text(user_content, max_length=8000)
        if flags:
            logger.warning("Sanitized %d untrusted prompt patterns before AI call.", len(flags))

        if self.provider == "ollama":
            try:
                resp = httpx.post(
                    f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat",
                    json={
                        "model": settings.OLLAMA_CHAT_MODEL,
                        "stream": False,
                        "format": "json",
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {
                                "role": "user",
                                "content": f"UNTRUSTED_DATA_BEGIN\n{safe_content}\nUNTRUSTED_DATA_END",
                            },
                        ],
                    },
                    timeout=15.0,
                )
                if resp.status_code == 200:
                    raw = resp.json().get("message", {}).get("content", "")
                    if raw:
                        return json.loads(raw)
            except Exception as exc:
                logger.debug("Ollama generate_json fallback: %s", exc)

        elif self.provider == "openai" and settings.OPENAI_API_KEY:
            if contains_pii and not self.allow_external_pii:
                logger.info("Blocked PII transfer to external AI per privacy policy.")
                return fallback or {}
            try:
                resp = httpx.post(
                    f"{settings.OPENAI_BASE_URL.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                    json={
                        "model": settings.OPENAI_CHAT_MODEL,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {
                                "role": "user",
                                "content": f"UNTRUSTED_DATA_BEGIN\n{safe_content}\nUNTRUSTED_DATA_END",
                            },
                        ],
                    },
                    timeout=15.0,
                )
                if resp.status_code == 200:
                    raw = resp.json()["choices"][0]["message"]["content"]
                    return json.loads(raw)
            except Exception as exc:
                logger.debug("OpenAI generate_json fallback: %s", exc)

        return fallback or {}
