from datetime import datetime

from chiron.digest import build_digest
from chiron.models import Pattern, Session, ToolCall, Turn

P_START = datetime(2026, 7, 1)
P_END = datetime(2026, 7, 8)


def corrective_session(sid: str) -> Session:
    return Session(
        id=sid,
        project="demo",
        started_at=datetime(2026, 7, 2),
        turns=[
            Turn(role="user", text=f"build the {sid} widget"),
            Turn(role="user", text="no, that's not what I meant"),
            Turn(role="user", text="undo that please"),
        ],
    )


def weak_session(sid: str) -> Session:
    return Session(
        id=sid,
        project="demo",
        started_at=datetime(2026, 7, 3),
        turns=[
            Turn(role="user", text=f"tweak {sid} config"),
            Turn(
                role="assistant",
                text="done",
                tool_calls=[ToolCall(name="Edit", summary="/app/c.py", success=True)],
            ),
        ],
    )


def clean_session(sid: str) -> Session:
    return Session(
        id=sid,
        project="demo",
        started_at=datetime(2026, 7, 4),
        turns=[Turn(role="user", text="explain the config layout")],
    )


def test_top_pattern_is_most_frequent_by_session_count() -> None:
    sessions = [corrective_session("a"), weak_session("b"), weak_session("c"), clean_session("d")]
    data = build_digest(sessions, period_start=P_START, period_end=P_END)
    assert data.sessions_analyzed == 4
    assert data.top is not None
    assert data.top.pattern is Pattern.WEAK_VALIDATION
    assert data.top.session_count == 2
    assert data.top.total_sessions == 4
    assert data.top.mode == "local"


def test_examples_come_from_distinct_sessions_with_names() -> None:
    sessions = [weak_session("b"), weak_session("c")]
    data = build_digest(sessions, period_start=P_START, period_end=P_END)
    assert data.top is not None
    names = [e.session_name for e in data.top.examples]
    assert len(names) == len(set(names)) == 2
    assert names[0].startswith("demo: ")


def test_no_findings_means_no_top_pattern() -> None:
    data = build_digest([clean_session("d")], period_start=P_START, period_end=P_END)
    assert data.top is None
    assert data.habit is None


def test_no_commitment_means_no_habit_section() -> None:
    data = build_digest([corrective_session("a")], period_start=P_START, period_end=P_END)
    assert data.habit is None


def test_commitment_options_are_the_trackable_four() -> None:
    data = build_digest([], period_start=P_START, period_end=P_END)
    assert data.commitment_options == Pattern.trackable()
