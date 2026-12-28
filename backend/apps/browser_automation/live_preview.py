"""
Thread-safe live preview state store for Playwright application runs.
Stores current step, URL, action message, progress %, live log entries, and
latest compressed JPEG viewport screenshot (in memory + on disk under media/live_previews/).
"""
import base64
import threading
import time
from pathlib import Path
from typing import Any
from django.conf import settings

_LOCK = threading.Lock()
_STATES: dict[str, dict[str, Any]] = {}


def _preview_dir() -> Path:
    d = Path(settings.MEDIA_ROOT) / "live_previews"
    d.mkdir(parents=True, exist_ok=True)
    return d


def preview_image_path(app_id: str) -> Path:
    return _preview_dir() / f"{app_id}.jpg"


def init_live_state(app_id: str, url: str = "", owner_id: str = "") -> None:
    with _LOCK:
        _STATES[str(app_id)] = {
            "application_id": str(app_id),
            "owner_id": str(owner_id),
            "status": "in_progress",
            "step": "initializing",
            "action_message": "Launching isolated Chromium browser...",
            "current_url": url,
            "progress_pct": 5,
            "frame_data_uri": "",
            "frame_seq": 0,
            "updated_at": time.time(),
            "events": [
                {
                    "ts": time.strftime("%H:%M:%S"),
                    "step": "initializing",
                    "message": "Launching isolated Chromium browser...",
                }
            ],
        }


def update_live_state(
    app_id: str,
    *,
    step: str | None = None,
    action_message: str | None = None,
    current_url: str | None = None,
    progress_pct: int | None = None,
    status: str | None = None,
    screenshot_bytes: bytes | None = None,
) -> None:
    key = str(app_id)
    frame_uri = None
    if screenshot_bytes:
        try:
            preview_image_path(key).write_bytes(screenshot_bytes)
        except Exception:
            pass
        b64 = base64.b64encode(screenshot_bytes).decode("ascii")
        frame_uri = f"data:image/jpeg;base64,{b64}"

    with _LOCK:
        state = _STATES.setdefault(
            key,
            {
                "application_id": key,
                "status": "in_progress",
                "step": "running",
                "action_message": "",
                "current_url": "",
                "progress_pct": 10,
                "frame_data_uri": "",
                "frame_seq": 0,
                "updated_at": time.time(),
                "events": [],
            },
        )
        if step is not None:
            state["step"] = step
        if action_message is not None:
            state["action_message"] = action_message
            state["events"] = (state.get("events", []) + [{
                "ts": time.strftime("%H:%M:%S"),
                "step": step or state["step"],
                "message": action_message,
            }])[-40:]
        if current_url is not None:
            state["current_url"] = current_url
        if progress_pct is not None:
            state["progress_pct"] = max(0, min(100, int(progress_pct)))
        if status is not None:
            state["status"] = status
        if frame_uri is not None:
            state["frame_data_uri"] = frame_uri
            state["frame_seq"] = state.get("frame_seq", 0) + 1
        state["updated_at"] = time.time()


def get_live_state(app_id: str, owner_id: str | None = None) -> dict[str, Any]:
    key = str(app_id)
    with _LOCK:
        raw = _STATES.get(key)
        if raw and owner_id and raw.get("owner_id") and raw.get("owner_id") != str(owner_id):
            return {
                "application_id": key,
                "status": "",
                "step": "",
                "action_message": "",
                "current_url": "",
                "progress_pct": 0,
                "frame_data_uri": "",
                "frame_seq": 0,
                "events": [],
            }
        data = dict(raw or {})
    if not data:
        img_path = preview_image_path(key)
        frame_uri = ""
        if img_path.exists():
            try:
                b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
                frame_uri = f"data:image/jpeg;base64,{b64}"
            except Exception:
                pass
        return {
            "application_id": key,
            "status": "",
            "step": "",
            "action_message": "",
            "current_url": "",
            "progress_pct": 0,
            "frame_data_uri": frame_uri,
            "frame_seq": 1 if frame_uri else 0,
            "events": [],
        }
    return data
