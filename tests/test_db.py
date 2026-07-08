from datetime import datetime
from pathlib import Path

from chiron import db
from chiron.models import Commitment, Finding, Pattern, Session, ToolCall, Turn


def make_session(sid: str = "s1", ts: datetime = datetime(2026, 7, 3, 10, 0)) -> Session:
    return Session(
        id=sid,
        project="proj",
        started_at=ts,
        ended_at=ts,
        turns=[
            Turn(role="user", text="clean this up", timestamp=ts),
            Turn(
                role="assistant",
                text="done",
                timestamp=ts,
                tool_calls=[ToolCall(name="Bash", summary="pytest -q", success=True)],
            ),
        ],
    )


def test_connect_creates_schema_and_parent_dir(tmp_path: Path) -> None:
    conn = db.connect(tmp_path / "deep" / "chiron.db")
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"sessions", "turns", "findings", "commitments"} <= names


def test_session_round_trip(tmp_path: Path) -> None:
    conn = db.connect(tmp_path / "c.db")
    db.save_session(conn, make_session())
    [loaded] = db.load_sessions(conn)
    assert loaded.id == "s1"
    assert loaded.turns[0].text == "clean this up"
    assert loaded.turns[1].tool_calls[0].name == "Bash"
    assert loaded.turns[1].tool_calls[0].success is True


def test_save_session_is_idempotent(tmp_path: Path) -> None:
    conn = db.connect(tmp_path / "c.db")
    db.save_session(conn, make_session())
    db.save_session(conn, make_session())
    assert len(db.load_sessions(conn)) == 1


def test_load_sessions_since_filter(tmp_path: Path) -> None:
    conn = db.connect(tmp_path / "c.db")
    db.save_session(conn, make_session("old", datetime(2026, 6, 1)))
    db.save_session(conn, make_session("new", datetime(2026, 7, 5)))
    loaded = db.load_sessions(conn, since=datetime(2026, 7, 1))
    assert [s.id for s in loaded] == ["new"]


def test_finding_round_trip(tmp_path: Path) -> None:
    conn = db.connect(tmp_path / "c.db")
    f = Finding(pattern=Pattern.CORRECTION_LOOP, mode="local", session_id="s1", evidence=["no"])
    db.save_findings(conn, [f])
    [loaded] = db.load_findings(conn)
    assert loaded.pattern is Pattern.CORRECTION_LOOP
    assert loaded.evidence == ["no"]


def test_commitment_round_trip_and_latest(tmp_path: Path) -> None:
    conn = db.connect(tmp_path / "c.db")
    assert db.latest_commitment(conn) is None
    db.save_commitment(
        conn,
        Commitment(
            pattern=Pattern.LATE_CONSTRAINTS,
            rate_num=3,
            rate_den=10,
            period_start=datetime(2026, 6, 24),
            period_end=datetime(2026, 7, 1),
        ),
    )
    db.save_commitment(
        conn,
        Commitment(
            pattern=Pattern.WEAK_VALIDATION,
            rate_num=5,
            rate_den=12,
            period_start=datetime(2026, 7, 1),
            period_end=datetime(2026, 7, 8),
        ),
    )
    latest = db.latest_commitment(conn)
    assert latest is not None
    assert latest.pattern is Pattern.WEAK_VALIDATION
    assert db.all_commitments(conn)[0].pattern is Pattern.LATE_CONSTRAINTS
