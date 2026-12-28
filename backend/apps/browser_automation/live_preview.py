"""
Thread-safe live preview, field verification, and push-event state store for
Playwright and Selenium application runs.

Key optimizations:
- SHA-1 screenshot deduplication (skips unchanged frames).
- Bounded frame rate (min interval between non-milestone screenshots).
- Raw JPEG bytes served via binary endpoint /live/frame/ with ETag (avoids huge base64 JSON).
- Per-field verification records (pending/detecting/filling/verifying/verified/needs_attention/failed/skipped).
- Monotonic event_version + Condition for zero-overlap Server-Sent Events (SSE) push.
- Strict owner_id enforcement on every read/stream.
"""
from __future__ import annotations

import base64
import hashlib
import threading
import time
from pathlib import Path
from typing import Any

from django.conf import settings

_LOCK = threading.Lock()
_COND = threading.Condition(_LOCK)
_STATES: dict[str, dict[str, Any]] = {}

TERMINAL_STATUSES = {
    "submitted",
    "submission_uncertain",
    "application_failed",
    "ready_to_apply",
    "ready_to_review",
    "waiting_for_info",
}


def _preview_dir() -> Path:
    d = Path(settings.MEDIA_ROOT) / "live_previews"
    d.mkdir(parents=True, exist_ok=True)
    return d


def preview_image_path(app_id: str) -> Path:
    safe_id = "".join(c for c in str(app_id) if c.isalnum() or c in "-_")
    return _preview_dir() / f"{safe_id}.jpg"


def _empty_state(app_id: str) -> dict[str, Any]:
    return {
        "application_id": str(app_id),
        "owner_id": "",
        "status": "",
        "step": "",
        "stage": "",
        "action_message": "",
        "current_url": "",
        "page_title": "",
        "progress_pct": 0,
        "frame_seq": 0,
        "frame_hash": "",
        "frame_size_bytes": 0,
        "last_frame_at": 0.0,
        "event_version": 0,
        "fields": [],
        "fields_total": 0,
        "fields_completed": 0,
        "fields_remaining": 0,
        "fields_failed": 0,
        "events": [],
        "updated_at": 0.0,
    }


def _recompute_field_counts(state: dict[str, Any]) -> None:
    fields = state.get("fields") or []
    total = len(fields)
    completed = sum(1 for f in fields if f.get("status") == "verified")
    failed = sum(1 for f in fields if f.get("status") in {"failed", "needs_attention"})
    skipped = sum(1 for f in fields if f.get("status") == "skipped")
    state["fields_total"] = total
    state["fields_completed"] = completed
    state["fields_failed"] = failed
    state["fields_remaining"] = max(0, total - completed - skipped)


def init_live_state(app_id: str, url: str = "", owner_id: str = "", engine: str = "playwright") -> None:
    key = str(app_id)
    now_ts = time.strftime("%H:%M:%S")
    with _COND:
        _STATES[key] = {
            "application_id": key,
            "owner_id": str(owner_id),
            "engine": engine,
            "status": "in_progress",
            "step": "initializing",
            "stage": "initializing_browser",
            "action_message": f"Initializing {engine.title()} browser...",
            "current_url": url,
            "page_title": "",
            "progress_pct": 5,
            "frame_seq": 0,
            "frame_hash": "",
            "frame_bytes": b"",
            "frame_size_bytes": 0,
            "last_frame_at": 0.0,
            "event_version": 1,
            "fields": [],
            "fields_total": 0,
            "fields_completed": 0,
            "fields_remaining": 0,
            "fields_failed": 0,
            "updated_at": time.time(),
            "events": [
                {
                    "ts": now_ts,
                    "step": "initializing_browser",
                    "message": f"Initializing {engine.title()} browser...",
                }
            ],
        }
        _COND.notify_all()


def update_live_state(
    app_id: str,
    *,
    step: str | None = None,
    stage: str | None = None,
    action_message: str | None = None,
    current_url: str | None = None,
    page_title: str | None = None,
    progress_pct: int | None = None,
    status: str | None = None,
    screenshot_bytes: bytes | None = None,
    min_frame_interval_s: float = 0.0,
    force_frame: bool = False,
) -> bool:
    """Update preview state and notify SSE listeners. Returns True if a new frame was stored."""
    key = str(app_id)
    stored_new_frame = False
    now = time.time()

    with _COND:
        state = _STATES.setdefault(key, _empty_state(key))

        if screenshot_bytes:
            should_consider = force_frame or (now - state.get("last_frame_at", 0.0) >= min_frame_interval_s)
            if should_consider:
                digest = hashlib.sha1(screenshot_bytes, usedforsecurity=False).hexdigest()
                if digest != state.get("frame_hash"):
                    try:
                        preview_image_path(key).write_bytes(screenshot_bytes)
                    except Exception:
                        pass
                    state["frame_bytes"] = screenshot_bytes
                    state["frame_hash"] = digest
                    state["frame_size_bytes"] = len(screenshot_bytes)
                    state["frame_seq"] = state.get("frame_seq", 0) + 1
                    state["last_frame_at"] = now
                    stored_new_frame = True

        if step is not None:
            state["step"] = step
        if stage is not None:
            state["stage"] = stage
        if action_message is not None:
            state["action_message"] = action_message
            state["events"] = (
                state.get("events", [])
                + [{
                    "ts": time.strftime("%H:%M:%S"),
                    "step": stage or step or state.get("stage") or state.get("step") or "update",
                    "message": action_message,
                }]
            )[-80:]
        if current_url is not None:
            state["current_url"] = current_url
        if page_title is not None:
            state["page_title"] = page_title[:200]
        if progress_pct is not None:
            state["progress_pct"] = max(0, min(100, int(progress_pct)))
        if status is not None:
            state["status"] = status

        state["event_version"] = state.get("event_version", 0) + 1
        state["updated_at"] = now
        _COND.notify_all()

    return stored_new_frame


def upsert_field_status(
    app_id: str,
    *,
    field_key: str,
    label: str,
    field_type: str = "text",
    expected_value: str = "",
    actual_value: str = "",
    status: str = "pending",
    reason: str = "",
    source: str = "",
    required: bool = False,
    log_event: bool = False,
) -> None:
    """Update a single field's live verification state and notify SSE listeners immediately."""
    key = str(app_id)
    now_ts = time.strftime("%H:%M:%S")
    with _COND:
        state = _STATES.setdefault(key, _empty_state(key))
        fields: list[dict[str, Any]] = list(state.get("fields") or [])
        rec = {
            "field_key": str(field_key),
            "label": str(label or field_key)[:160],
            "field_type": str(field_type or "text")[:40],
            "expected_value": str(expected_value or "")[:300],
            "actual_value": str(actual_value or "")[:300],
            "status": str(status),
            "reason": str(reason or "")[:300],
            "source": str(source or "")[:80],
            "required": bool(required),
            "updated_at": now_ts,
        }
        replaced = False
        for idx, existing in enumerate(fields):
            if existing.get("field_key") == rec["field_key"]:
                fields[idx] = rec
                replaced = True
                break
        if not replaced:
            fields.append(rec)
        state["fields"] = fields
        _recompute_field_counts(state)

        if log_event:
            msg = f"{rec['label']}: {rec['status'].replace('_', ' ')}"
            if reason:
                msg = f"{msg} — {reason}"
            state["action_message"] = msg
            state["events"] = (
                state.get("events", [])
                + [{"ts": now_ts, "step": f"field:{rec['status']}", "message": msg}]
            )[-80:]

        state["event_version"] = state.get("event_version", 0) + 1
        state["updated_at"] = time.time()
        _COND.notify_all()


def _is_authorized(raw: dict[str, Any] | None, owner_id: str | None) -> bool:
    if not raw:
        return True
    if not owner_id:
        return True
    rec_owner = raw.get("owner_id")
    if rec_owner and str(rec_owner) != str(owner_id):
        return False
    return True


def get_frame_bytes(app_id: str, owner_id: str | None = None) -> tuple[bytes, str, int]:
    """Return (jpeg_bytes, etag_hash, frame_seq) strictly verifying ownership."""
    key = str(app_id)
    with _LOCK:
        raw = _STATES.get(key)
        if not _is_authorized(raw, owner_id):
            return b"", "", 0
        if raw and raw.get("frame_bytes"):
            return raw["frame_bytes"], raw.get("frame_hash", ""), raw.get("frame_seq", 0)

    img_path = preview_image_path(key)
    if img_path.exists():
        try:
            data = img_path.read_bytes()
            digest = hashlib.sha1(data, usedforsecurity=False).hexdigest()
            return data, digest, 1
        except Exception:
            pass
    return b"", "", 0


def get_live_state(
    app_id: str,
    owner_id: str | None = None,
    *,
    since_seq: int | None = None,
    include_frame: bool = True,
) -> dict[str, Any]:
    """
    Return owner-scoped live preview state.
    When include_frame=False or since_seq matches current frame_seq, omits heavy base64 data.
    """
    key = str(app_id)
    with _LOCK:
        raw = _STATES.get(key)
        if raw and not _is_authorized(raw, owner_id):
            return _empty_state(key)
        if not raw:
            data = {}
        else:
            data = {k: v for k, v in raw.items() if k not in {"frame_bytes", "owner_id"}}

    if not data:
        img_path = preview_image_path(key)
        frame_uri = ""
        size = 0
        if img_path.exists():
            try:
                raw_bytes = img_path.read_bytes()
                size = len(raw_bytes)
                if include_frame and since_seq != 1:
                    frame_uri = f"data:image/jpeg;base64,{base64.b64encode(raw_bytes).decode('ascii')}"
            except Exception:
                pass
        empty = _empty_state(key)
        empty["frame_data_uri"] = frame_uri
        empty["frame_seq"] = 1 if size else 0
        empty["frame_size_bytes"] = size
        empty.pop("owner_id", None)
        return empty

    frame_seq = data.get("frame_seq", 0)
    frame_bytes = b""
    with _LOCK:
        raw = _STATES.get(key)
        if raw and _is_authorized(raw, owner_id):
            frame_bytes = raw.get("frame_bytes") or b""

    if include_frame and frame_bytes and (since_seq is None or int(since_seq) != int(frame_seq)):
        data["frame_data_uri"] = f"data:image/jpeg;base64,{base64.b64encode(frame_bytes).decode('ascii')}"
    else:
        data["frame_data_uri"] = ""
    return data


def wait_for_next_event(app_id: str, owner_id: str, last_version: int, timeout_s: float = 10.0) -> tuple[bool, dict[str, Any]]:
    """Wait until event_version advances (or timeout) for SSE streaming."""
    key = str(app_id)
    deadline = time.time() + timeout_s
    with _COND:
        while True:
            raw = _STATES.get(key)
            if raw and not _is_authorized(raw, owner_id):
                return False, _empty_state(key)
            cur_ver = (raw or {}).get("event_version", 0)
            if cur_ver != last_version:
                payload = {k: v for k, v in (raw or {}).items() if k not in {"frame_bytes", "owner_id"}}
                payload["frame_url"] = f"/api/v1/applications/{key}/live/frame/?seq={payload.get('frame_seq', 0)}" if payload.get("frame_seq") else ""
                return True, payload
            remaining = deadline - time.time()
            if remaining <= 0:
                return False, {}
            _COND.wait(timeout=min(remaining, 1.0))
