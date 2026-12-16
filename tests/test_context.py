"""Unit tests for contextvars run_id and session_id propagation."""

import contextvars

from agentlens.context import get_run_id, get_session_id, run_context, session_context


def test_run_and_session_context_propagation() -> None:
    assert get_run_id() == "default-run"
    assert get_session_id() == "default-session"

    with run_context("run-alpha", session_id="sess-101") as r_id:
        assert r_id == "run-alpha"
        assert get_run_id() == "run-alpha"
        assert get_session_id() == "sess-101"

        with session_context("sess-202") as s_id:
            assert s_id == "sess-202"
            assert get_run_id() == "run-alpha"
            assert get_session_id() == "sess-202"

        assert get_session_id() == "sess-101"

    assert get_run_id() == "default-run"
    assert get_session_id() == "default-session"


def test_copied_context_propagation() -> None:
    def inner() -> tuple[str, str]:
        return get_run_id(), get_session_id()

    with run_context("run-async", session_id="sess-async"):
        ctx = contextvars.copy_context()
        run_id, sess_id = ctx.run(inner)
        assert run_id == "run-async"
        assert sess_id == "sess-async"
