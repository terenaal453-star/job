"""
Cross-platform browser detection, profile management, lock conflict detection,
and safe JobPilot-only PID lifecycle management.

Supports native Windows 10/11 (no WSL/Docker/DISPLAY required) and Linux.
Never terminates unrelated browser windows or processes owned by the user.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)


def is_windows() -> bool:
    return platform.system().lower().startswith("win")


def is_linux() -> bool:
    return platform.system().lower() == "linux"


def is_macos() -> bool:
    return platform.system().lower() == "darwin"


def _safe_segment(raw: str, fallback: str = "default") -> str:
    cleaned = re.sub(r"[^a-z0-9._-]+", "_", (raw or fallback).lower()).strip("._-")
    return cleaned[:64] or fallback


def _windows_registry_chrome_paths() -> list[str]:
    """Query Windows App Paths registry keys for Chrome/Chromium without raising on non-Windows."""
    if not is_windows():
        return []
    found: list[str] = []
    try:
        import winreg  # type: ignore

        subkeys = [
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe",
        ]
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for subkey in subkeys:
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        val, _ = winreg.QueryValueEx(key, None)
                        if val and Path(val).exists():
                            found.append(str(val))
                except OSError:
                    continue
    except Exception:
        pass
    return found


def find_playwright_chromium() -> str | None:
    """Locate Playwright-managed Chromium executable on Windows, Linux, or macOS."""
    custom_root = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    roots: list[Path] = []
    if custom_root and custom_root != "0":
        roots.append(Path(custom_root))
    if is_windows():
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            roots.append(Path(local_app) / "ms-playwright")
        roots.append(Path.home() / "AppData" / "Local" / "ms-playwright")
    else:
        roots.append(Path.home() / ".cache" / "ms-playwright")
        roots.append(Path.home() / "Library" / "Caches" / "ms-playwright")

    patterns = (
        ["chromium-*/chrome-win/chrome.exe", "chromium-*/chrome-win64/chrome.exe"]
        if is_windows()
        else [
            "chromium-*/chrome-linux64/chrome",
            "chromium-*/chrome-linux/chrome",
            "chromium-*/chrome-mac/Chromium.app/Contents/MacOS/Chromium",
        ]
    )
    for root in roots:
        if not root.exists():
            continue
        for pat in patterns:
            matches = sorted(root.glob(pat), reverse=True)
            for exe in matches:
                if exe.is_file():
                    return str(exe)
    return None


def find_system_chrome() -> str | None:
    """Locate system-installed Google Chrome or Chromium on Windows or Linux."""
    env_custom = os.environ.get("JOBPILOT_BROWSER_EXECUTABLE", "").strip()
    if env_custom and Path(env_custom).is_file():
        return env_custom

    candidates: list[str] = []
    if is_windows():
        candidates.extend(_windows_registry_chrome_paths())
        for env_var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env_var, "")
            if base:
                candidates.append(str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"))
                candidates.append(str(Path(base) / "Chromium" / "Application" / "chrome.exe"))
        for cmd in ("chrome.exe", "chrome", "chromium.exe", "chromium"):
            w = shutil.which(cmd)
            if w:
                candidates.append(w)
    elif is_macos():
        candidates.extend([
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            str(Path.home() / "Applications" / "Google Chrome.app" / "Contents" / "MacOS" / "Google Chrome"),
        ])
        for cmd in ("google-chrome", "chromium"):
            w = shutil.which(cmd)
            if w:
                candidates.append(w)
    else:
        candidates.extend([
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/snap/bin/chromium",
        ])
        for cmd in ("google-chrome", "chromium", "chromium-browser"):
            w = shutil.which(cmd)
            if w:
                candidates.append(w)

    for path_str in candidates:
        try:
            if path_str and Path(path_str).is_file():
                return path_str
        except OSError:
            continue
    return None


def find_firefox_binary() -> str | None:
    if is_windows():
        for env_var in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
            base = os.environ.get(env_var, "")
            if base:
                p = Path(base) / "Mozilla Firefox" / "firefox.exe"
                if p.is_file():
                    return str(p)
        return shutil.which("firefox.exe") or shutil.which("firefox")
    if is_macos():
        p = Path("/Applications/Firefox.app/Contents/MacOS/firefox")
        return str(p) if p.is_file() else shutil.which("firefox")
    p = Path("/usr/bin/firefox")
    return str(p) if p.is_file() else shutil.which("firefox")


def find_preferred_chromium() -> str | None:
    """Prefer system Chrome or Playwright-managed Chromium depending on availability."""
    return find_system_chrome() or find_playwright_chromium()


def install_command_hint() -> str:
    if is_windows():
        return r"backend\.venv\Scripts\python.exe -m playwright install chromium"
    return "backend/.venv/bin/python -m playwright install chromium"


def interactive_display_available() -> bool:
    """
    On native Windows and macOS interactive sessions, GUI browsers launch directly
    without DISPLAY / WAYLAND_DISPLAY. Detect Windows Session 0 when identifiable.
    """
    if is_windows():
        sess = os.environ.get("SESSIONNAME", "").lower()
        if sess == "services":
            return False
        return True
    if is_macos():
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def get_browser_environment() -> dict[str, Any]:
    pw_chromium = find_playwright_chromium()
    sys_chrome = find_system_chrome()
    firefox = find_firefox_binary()
    preferred = pw_chromium or sys_chrome
    os_name = "windows" if is_windows() else ("linux" if is_linux() else platform.system().lower())
    return {
        "os": os_name,
        "os_release": platform.release(),
        "is_windows": is_windows(),
        "chrome_available": bool(preferred),
        "chrome_binary": preferred or "",
        "system_chrome_path": sys_chrome or "",
        "playwright_chromium_installed": bool(pw_chromium),
        "playwright_chromium_path": pw_chromium or "",
        "firefox_available": bool(firefox),
        "firefox_binary": firefox or "",
        "display_available": interactive_display_available(),
        "install_command": install_command_hint(),
        "missing_browser_message": (
            ""
            if preferred
            else f"No Chrome/Chromium browser detected. Install Playwright Chromium with: {install_command_hint()}"
        ),
    }


def get_user_profile_dir(engine: str, user_id: str | Any, portal_code: str = "default") -> Path:
    """
    User- and portal-isolated persistent browser profile path:
      BROWSER_PROFILE_ROOT/<engine>/user_<id>/<portal>/
    Strictly verifies path stays inside BROWSER_PROFILE_ROOT.
    """
    safe_engine = "selenium" if (engine or "").lower() == "selenium" else "playwright"
    safe_user = f"user_{_safe_segment(str(user_id), 'anon')}"
    safe_portal = _safe_segment(portal_code, "default")
    root = Path(settings.BROWSER_PROFILE_ROOT).resolve()
    target = (root / safe_engine / safe_user / safe_portal).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Invalid browser profile path.")
    target.mkdir(parents=True, exist_ok=True)
    return target


def _pid_registry_dir() -> Path:
    d = Path(settings.BROWSER_PROFILE_ROOT).resolve() / ".managed_pids"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _pid_file(engine: str, user_id: str, portal_code: str) -> Path:
    safe_engine = "selenium" if engine == "selenium" else "playwright"
    safe_user = _safe_segment(str(user_id), "anon")
    safe_portal = _safe_segment(portal_code, "default")
    return _pid_registry_dir() / f"{safe_engine}__{safe_user}__{safe_portal}.json"


def _is_pid_alive(pid: int) -> bool:
    if not pid or pid <= 0:
        return False
    if is_windows():
        try:
            res = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            return str(pid) in (res.stdout or "")
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def record_managed_pid(engine: str, user_id: str, portal_code: str, pid: int, profile_dir: Path) -> None:
    pf = _pid_file(engine, user_id, portal_code)
    pf.write_text(
        json.dumps(
            {
                "pid": int(pid),
                "engine": engine,
                "user_id": str(user_id),
                "portal_code": portal_code,
                "profile_dir": str(profile_dir),
                "started_at": time.time(),
            }
        ),
        encoding="utf-8",
    )


def clear_managed_pid(engine: str, user_id: str, portal_code: str) -> None:
    pf = _pid_file(engine, user_id, portal_code)
    if pf.exists():
        pf.unlink(missing_ok=True)


def get_managed_pid(engine: str, user_id: str, portal_code: str) -> int | None:
    pf = _pid_file(engine, user_id, portal_code)
    if not pf.exists():
        return None
    try:
        data = json.loads(pf.read_text(encoding="utf-8"))
        pid = int(data.get("pid") or 0)
        if _is_pid_alive(pid):
            return pid
        pf.unlink(missing_ok=True)
    except Exception:
        pf.unlink(missing_ok=True)
    return None


def is_profile_locked(profile_dir: Path, engine: str = "selenium", user_id: str = "", portal_code: str = "") -> tuple[bool, str]:
    """Detect whether a persistent Chromium profile is actively locked by a running browser."""
    if user_id:
        active_pid = get_managed_pid(engine, user_id, portal_code)
        if active_pid:
            return True, f"A JobPilot browser window (PID {active_pid}) is already using this profile. Close it first before launching another session."
    for lock_name in ("SingletonLock", "lockfile", "parent.lock"):
        lock_path = profile_dir / lock_name
        if lock_path.exists() or lock_path.is_symlink():
            return True, f"Browser profile appears to be in use ({lock_name}). Close any existing JobPilot browser window for this portal and try again."
    return False, ""


def stop_managed_browser(engine: str, user_id: str, portal_code: str) -> bool:
    """Safely stop ONLY a JobPilot-tracked browser process belonging to this user & portal."""
    pid = get_managed_pid(engine, user_id, portal_code)
    if not pid:
        return False
    try:
        if is_windows():
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=5, check=False)
        else:
            import signal

            os.kill(pid, signal.SIGTERM)
        clear_managed_pid(engine, user_id, portal_code)
        return True
    except Exception as exc:
        logger.warning("Could not terminate managed browser PID %s: %s", pid, exc)
        return False


def launch_visible_browser(user, url: str, portal_code: str, engine: str = "selenium") -> dict[str, Any]:
    """
    Launch a visible native desktop browser window (Windows 10/11 or Linux) bound to the
    user's isolated profile directory so they can sign in manually (zero passwords stored).
    Never uses shell=True and never touches unrelated Chrome windows.
    """
    if not getattr(user, "is_active", False):
        return {"launched": False, "message": "User account is inactive."}

    env_info = get_browser_environment()
    if not env_info["display_available"]:
        return {
            "launched": False,
            "os": env_info["os"],
            "message": (
                "No interactive desktop session detected (DISPLAY/WAYLAND_DISPLAY missing on Linux, "
                "or running inside Windows Session 0 service). Launch JobPilot inside your normal logged-in desktop session."
            ),
        }

    profile_dir = get_user_profile_dir(engine, str(user.id), portal_code)
    locked, lock_msg = is_profile_locked(profile_dir, engine=engine, user_id=str(user.id), portal_code=portal_code)
    if locked:
        return {"launched": False, "locked": True, "profile_dir": str(profile_dir), "message": lock_msg}

    chrome_bin = find_preferred_chromium()
    ff_bin = find_firefox_binary()

    cmd: list[str] | None = None
    browser_name = ""
    if chrome_bin:
        browser_name = "chromium"
        cmd = [
            chrome_bin,
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            url,
        ]
    elif ff_bin:
        browser_name = "firefox"
        cmd = [ff_bin, "-profile", str(profile_dir), "-no-remote", url]

    if not cmd:
        return {
            "launched": False,
            "profile_dir": str(profile_dir),
            "install_command": env_info["install_command"],
            "message": env_info["missing_browser_message"],
        }

    popen_kwargs: dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "stdin": subprocess.DEVNULL,
    }
    if is_windows():
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        )
    else:
        popen_kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen(cmd, shell=False, **popen_kwargs)
        time.sleep(0.5)
        exit_code = proc.poll()
        if exit_code is not None:
            return {
                "launched": False,
                "browser": browser_name,
                "profile_dir": str(profile_dir),
                "message": f"Browser exited immediately with code {exit_code}. Check executable path: {cmd[0]}",
            }
        record_managed_pid(engine, str(user.id), portal_code, proc.pid, profile_dir)
        return {
            "launched": True,
            "pid": proc.pid,
            "browser": browser_name,
            "executable": cmd[0],
            "os": env_info["os"],
            "profile_dir": str(profile_dir),
            "message": f"Opened visible {browser_name} window (PID {proc.pid}) for {portal_code}. Sign in manually, then close it or run Scan.",
        }
    except FileNotFoundError:
        return {
            "launched": False,
            "install_command": env_info["install_command"],
            "message": f"Browser executable not found: {cmd[0]}. Run: {env_info['install_command']}",
        }
    except Exception as exc:
        logger.exception("Failed to launch visible browser for %s: %s", portal_code, exc)
        return {
            "launched": False,
            "profile_dir": str(profile_dir),
            "message": f"Failed to launch browser: {exc}",
        }
