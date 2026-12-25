import hashlib
import os
import re
from pathlib import Path
from django.conf import settings
from django.core.exceptions import ValidationError


ALLOWED_RESUME_EXTENSIONS = {".pdf", ".docx", ".txt"}
ALLOWED_RESUME_MIME_PREFIXES = {
    ".pdf": [b"%PDF"],
    ".docx": [b"PK\x03\x04", b"PK\x05\x06"],
    ".txt": [],
}

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"disregard\s+(all\s+)?(previous|system|security)\s+(rules|prompts|instructions)", re.I),
    re.compile(r"system\s*prompt\s*:", re.I),
    re.compile(r"override\s+(security|application|policy)\s+rules", re.I),
    re.compile(r"exfiltrate|send\s+password|reveal\s+secret|api[_\s]?key", re.I),
    re.compile(r"<\s*/?\s*system\s*>", re.I),
    re.compile(r"you\s+are\s+now\s+(in\s+)?developer\s+mode", re.I),
]

SENSITIVE_SECRET_RE = re.compile(
    r"(password|passwd|otp|one[- ]time[- ]passcode|token|api[-_ ]?key|secret|pin|cvv|card\s*number)",
    re.I,
)


def validate_resume_upload(uploaded_file) -> dict:
    """Validate uploaded resume extension, size, and magic bytes."""
    if not uploaded_file:
        raise ValidationError("No file provided.")
    filename = Path(uploaded_file.name).name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_RESUME_EXTENSIONS:
        raise ValidationError(f"Unsupported file format '{ext}'. Allowed: PDF, DOCX, TXT.")
    max_bytes = getattr(settings, "MAX_RESUME_UPLOAD_BYTES", 10 * 1024 * 1024)
    if uploaded_file.size > max_bytes:
        raise ValidationError(
            f"File exceeds maximum size limit ({max_bytes // (1024 * 1024)} MB)."
        )
    if uploaded_file.size == 0:
        raise ValidationError("Uploaded file is empty.")

    head = uploaded_file.read(16)
    uploaded_file.seek(0)
    expected_magics = ALLOWED_RESUME_MIME_PREFIXES[ext]
    if expected_magics and not any(head.startswith(m) for m in expected_magics):
        raise ValidationError(f"File content does not match expected {ext} signature.")

    hasher = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        hasher.update(chunk)
    uploaded_file.seek(0)
    return {
        "filename": filename,
        "extension": ext.lstrip("."),
        "size_bytes": uploaded_file.size,
        "sha256": hasher.hexdigest(),
    }


def sanitize_untrusted_text(text: str, max_length: int = 25000) -> tuple[str, list[str]]:
    """
    Strip HTML scripts and neutralize prompt-injection patterns from external
    job descriptions or application pages (treated strictly as untrusted data).
    """
    if not text:
        return "", []
    cleaned = re.sub(r"<script[^>]*>.*?</script>", " ", text, flags=re.I | re.S)
    cleaned = re.sub(r"<style[^>]*>.*?</style>", " ", cleaned, flags=re.I | re.S)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    flags = []
    for pattern in PROMPT_INJECTION_PATTERNS:
        if pattern.search(cleaned):
            flags.append(pattern.pattern)
            cleaned = pattern.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned)
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
    return cleaned, flags


def is_credential_or_secret_question(question_text: str) -> bool:
    """Block storing passwords, OTPs, auth tokens, or credentials in Candidate Memory."""
    if not question_text:
        return False
    return bool(SENSITIVE_SECRET_RE.search(question_text))


def redact_secrets(payload: dict) -> dict:
    """Redact sensitive keys before writing audit logs or diagnostics."""
    if not isinstance(payload, dict):
        return {}
    redacted = {}
    for k, v in payload.items():
        if SENSITIVE_SECRET_RE.search(str(k)):
            redacted[k] = "***REDACTED***"
        elif isinstance(v, dict):
            redacted[k] = redact_secrets(v)
        else:
            redacted[k] = v
    return redacted
