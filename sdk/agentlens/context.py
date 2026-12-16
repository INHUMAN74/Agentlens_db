"""Context propagation for run_id and session_id using Python contextvars."""

from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Iterator, Optional
import uuid

_run_id_var: ContextVar[Optional[str]] = ContextVar("agentlens_run_id", default=None)
_session_id_var: ContextVar[Optional[str]] = ContextVar("agentlens_session_id", default=None)


def get_run_id() -> str:
    """Return the active run_id or a default identifier if none is set."""
    val = _run_id_var.get()
    return val if val is not None else "default-run"


def get_session_id() -> str:
    """Return the active session_id or a default identifier if none is set."""
    val = _session_id_var.get()
    return val if val is not None else "default-session"


def set_run_id(run_id: str) -> Token[Optional[str]]:
    """Bind run_id in the current execution context and return a reset token."""
    return _run_id_var.set(run_id)


def set_session_id(session_id: str) -> Token[Optional[str]]:
    """Bind session_id in the current execution context and return a reset token."""
    return _session_id_var.set(session_id)


@contextmanager
def run_context(run_id: Optional[str] = None, session_id: Optional[str] = None) -> Iterator[str]:
    """Context manager that sets run_id (and optionally session_id) for nested spans."""
    resolved_run_id = run_id or f"run-{uuid.uuid4().hex[:8]}"
    run_token = _run_id_var.set(resolved_run_id)
    session_token: Optional[Token[Optional[str]]] = None
    if session_id is not None:
        session_token = _session_id_var.set(session_id)
    try:
        yield resolved_run_id
    finally:
        _run_id_var.reset(run_token)
        if session_token is not None:
            _session_id_var.reset(session_token)


@contextmanager
def session_context(session_id: Optional[str] = None) -> Iterator[str]:
    """Context manager that sets session_id for nested spans."""
    resolved_session_id = session_id or f"sess-{uuid.uuid4().hex[:8]}"
    token = _session_id_var.set(resolved_session_id)
    try:
        yield resolved_session_id
    finally:
        _session_id_var.reset(token)
