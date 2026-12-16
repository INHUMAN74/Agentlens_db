"""PII/content redaction, truncation, and SHA-256 hashing utilities."""

import hashlib
import json
import re
from typing import Any

_DEFAULT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"), "[REDACTED_PHONE]"),
]


def serialize_payload(value: Any) -> str:
    """Convert any Python object into a deterministic string representation."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, default=str, ensure_ascii=False, sort_keys=True)
    except Exception:
        return str(value)


def hash_payload(raw_text: str) -> str:
    """Compute SHA-256 hex digest of raw payload (always computed prior to redaction)."""
    return hashlib.sha256(raw_text.encode("utf-8")).hexdigest()


def redact_text(text: str, enabled: bool = True) -> str:
    """Redact common PII and secret patterns from text when enabled."""
    if not enabled or not text:
        return text
    result = text
    for pattern, replacement in _DEFAULT_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def truncate_text(text: str, max_chars: int = 1000) -> str:
    """Truncate text to max_chars with an ellipsis marker if exceeded."""
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[: max_chars - 3] + "..."


def prepare_io(value: Any, *, redact: bool = True, max_chars: int = 1000) -> tuple[str, str]:
    """Return (display_text, sha256_hash) for an input or output payload."""
    raw = serialize_payload(value)
    digest = hash_payload(raw)
    cleaned = redact_text(raw, enabled=redact)
    truncated = truncate_text(cleaned, max_chars=max_chars)
    return truncated, digest
