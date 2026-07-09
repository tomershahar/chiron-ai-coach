from datetime import datetime

from chiron.digest import build_digest
from chiron.models import Commitment, Pattern, Session, ToolCall, Turn
from chiron.render import render_markdown

P_START = datetime(2026, 7, 8)
P_END = datetime(2026, 7, 15)

COMMITMENT = Commitment(
    pattern=Pattern.WEAK_VALIDATION,
    rate_num=3,
    rate_den=10,
    period_start=datetime(2026, 7, 1),
    period_end=datetime(2026, 7, 8),
)


def weak_session(sid: str) -> Session:
    return Session(
        id=sid,
        project="demo",
        started_at=datetime(2026, 7, 9),
        turns=[
            Turn(role="user", text=f"tweak {sid}"),
            Turn(
                role="assistant",
                text="",
                tool_calls=[ToolCall(name="Edit", summary="/a.py", success=True)],
            ),
        ],
    )


def clean_session(sid: str) -> Session:
    return Session(
        id=sid,
        project="demo",
        started_at=datetime(2026, 7, 10),
        turns=[Turn(role="user", text=f"explain {sid}")],
    )


def test_habit_check_compares_stored_vs_fresh_rate() -> None:
    sessions = [weak_session("w1"), clean_session("c1"), clean_session("c2")]
    data = build_digest(sessions, P_START, P_END, commitment=COMMITMENT)
    assert data.habit is not None
    assert (data.habit.old_num, data.habit.old_den) == (3, 10)
    assert (data.habit.new_num, data.habit.new_den) == (1, 3)
    assert not data.habit.improved  # 1/3 > 3/10


def test_habit_improved_when_fresh_rate_drops() -> None:
    sessions = [clean_session("c1"), clean_session("c2")]
    data = build_digest(sessions, P_START, P_END, commitment=COMMITMENT)
    assert data.habit is not None
    assert data.habit.improved
    assert data.habit.slipping_example is None


def test_good_example_prefers_sessions_with_real_work() -> None:
    validated = Session(
        id="v1",
        project="demo",
        started_at=datetime(2026, 7, 11),
        turns=[
            Turn(role="user", text="fix and test it"),
            Turn(
                role="assistant",
                text="",
                tool_calls=[
                    ToolCall(name="Edit", summary="/a.py", success=True),
                    ToolCall(name="Bash", summary="pytest -q", success=True),
                ],
            ),
        ],
    )
    sessions = [clean_session("c1"), validated, weak_session("w1")]
    data = build_digest(sessions, P_START, P_END, commitment=COMMITMENT)
    assert data.habit is not None
    assert data.habit.good_example is not None
    assert data.habit.good_example.session_name.endswith("fix and test it")


def test_habit_sentence_renders_before_top_pattern() -> None:
    sessions = [weak_session("w1"), clean_session("c1")]
    data = build_digest(sessions, P_START, P_END, commitment=COMMITMENT)
    out = render_markdown(data)
    habit_pos = out.index("**Last week you committed to Weak validation.**")
    assert "Still showing up about as often (1 of 2 sessions, vs 3 of 10 before)" in out
    assert "here's one it slipped on" in out
    top_pos = out.index("## What that actually cost you")
    assert habit_pos < top_pos


def test_improved_habit_reads_as_progress() -> None:
    sessions = [clean_session("c1"), clean_session("c2")]
    data = build_digest(sessions, P_START, P_END, commitment=COMMITMENT)
    out = render_markdown(data)
    assert "down from 3 of 10 the week before — it's moving." in out
