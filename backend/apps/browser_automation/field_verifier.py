"""
Shared DOM value readback, normalization, verification, and React-safe input helpers
for both Playwright and Selenium automation engines.

Never treats a keystroke/click call alone as proof that a field accepted a value.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

FIELD_STATUSES = {
    "pending",
    "detecting",
    "filling",
    "verifying",
    "verified",
    "needs_attention",
    "failed",
    "manual_input_required",
    "skipped",
}

SENSITIVE_LABEL_RE = re.compile(
    r"(password|passwd|otp|token|secret|ssn|aadhaar|pan\s*number|passport|salary\s*history|bank|account\s*number|cvv)",
    re.I,
)

# Read the actual live value currently held by a DOM form control
READ_ACTUAL_VALUE_JS = r"""
(selector, fieldType) => {
  if (fieldType === 'radio') {
    const radios = Array.from(document.querySelectorAll(selector));
    const checked = radios.find(r => r.checked);
    if (!checked) return '';
    const lbl = checked.id ? document.querySelector(`label[for="${CSS.escape(checked.id)}"]`) : checked.closest('label');
    return (lbl ? lbl.innerText.trim() : checked.value || '').trim();
  }
  const el = document.querySelector(selector);
  if (!el) return null;
  if (fieldType === 'checkbox') {
    return el.checked ? 'Yes' : 'No';
  }
  if (fieldType === 'file') {
    if (el.files && el.files.length > 0) return el.files[0].name;
    return '';
  }
  if (el.tagName && el.tagName.toLowerCase() === 'select') {
    const opt = el.options[el.selectedIndex];
    return opt ? (opt.text || opt.value || '').trim() : '';
  }
  return (el.value ?? '').toString();
}
"""

# React/Vue/Angular controlled-input-safe setter using native property descriptor + events
SET_REACT_VALUE_JS = r"""
(selector, value) => {
  const el = document.querySelector(selector);
  if (!el) return false;
  const proto = el.tagName.toLowerCase() === 'textarea'
    ? window.HTMLTextAreaElement.prototype
    : window.HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
  if (setter) {
    setter.call(el, value);
  } else {
    el.value = value;
  }
  el.dispatchEvent(new Event('input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
  el.dispatchEvent(new Event('blur', { bubbles: true }));
  return true;
}
"""


def mask_preview_value(label: str, value: str) -> str:
    if not value:
        return ""
    if SENSITIVE_LABEL_RE.search(label or ""):
        return "••••••••" if len(value) <= 4 else f"••••{value[-4:]}"
    return value


def normalize_for_compare(value: Any, field_type: str = "text") -> str:
    text = str(value if value is not None else "").strip()
    if field_type == "file":
        return Path(text).name.lower()
    if field_type == "checkbox":
        low = text.lower()
        if low in {"yes", "true", "1", "agree", "checked", "i agree"}:
            return "yes"
        if low in {"no", "false", "0", "unchecked"}:
            return "no"
        return low
    if field_type == "email":
        return text.lower()
    if field_type in {"tel", "phone"}:
        return re.sub(r"[\s().-]+", "", text)
    if field_type == "url":
        return text.rstrip("/").lower()
    return re.sub(r"\s+", " ", text).lower()


def verify_field_value(expected: Any, actual: Any, field_type: str = "text") -> tuple[bool, str, str]:
    """
    Compare intended value vs actual DOM readback.
    Returns (is_verified, status, reason).
    """
    if actual is None:
        return False, "failed", "Element disappeared before verification."
    exp_norm = normalize_for_compare(expected, field_type)
    act_norm = normalize_for_compare(actual, field_type)

    if field_type == "file":
        if not act_norm:
            return False, "failed", "No file remained attached in the file input."
        if exp_norm and (exp_norm == act_norm or exp_norm in act_norm or act_norm in exp_norm):
            return True, "verified", "Resume filename verified in DOM."
        return False, "needs_attention", f"Attached file '{actual}' does not match '{expected}'."

    if field_type in {"select", "radio"}:
        if not act_norm:
            return False, "failed", "No option is currently selected."
        if exp_norm == act_norm or exp_norm in act_norm or act_norm in exp_norm:
            return True, "verified", "Selected option verified in DOM."
        return False, "needs_attention", f"Selected '{actual}', expected '{expected}'."

    if field_type == "checkbox":
        if exp_norm == act_norm:
            return True, "verified", "Checkbox state verified in DOM."
        return False, "needs_attention", f"Checkbox state is '{actual}', expected '{expected}'."

    if exp_norm == act_norm:
        return True, "verified", "Value verified in DOM."
    if not act_norm:
        return False, "failed", "Field rejected input or cleared automatically."
    return False, "needs_attention", f"Browser holds '{actual}', expected '{expected}'."
