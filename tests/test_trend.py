from datetime import datetime
from pathlib import Path

from click.testing import CliRunner

from chiron import db
from chiron.cli import main
from chiron.digest import weekly_rates
from chiron.models import Commitment, Pattern, Session, ToolCall, Turn


def weak_session(sid: str, ts: datetime) -> Session:
    return Session(
        id=sid,
        project="demo",
        started_at=ts,
        turns=[
            Turn(role="user", text="tweak it"),
            Turn(
                role="assistant",
                text="",
                tool_calls=[ToolCall(name="Edit", summary="/a.py", success=True)],
            ),
        ],
    )


def clean_session(sid: str, ts: datetime) -> Session:
    return Session(id=sid, project="demo", started_at=ts, turns=[Turn(role="user", text="hi ok")])


def test_weekly_rates_groups_by_iso_week() -> None:
    sessions = [
        weak_session("w1", datetime(2026, 6, 29)),  # W27
        clean_session("c1", datetime(2026, 7, 1)),  # W27
        clean_session("c2", datetime(2026, 7, 6)),  # W28
    ]
    rows = weekly_rates(sessions, Pattern.WEAK_VALIDATION)
    assert rows == [("2026-W27", 1, 2), ("2026-W28", 0, 1)]


def test_trend_cli_renders_table(tmp_path: Path) -> None:
    db_path = tmp_path / "c.db"
    conn = db.connect(db_path)
    db.save_session(conn, weak_session("w1", datetime(2026, 6, 29)))
    db.save_session(conn, clean_session("c1", datetime(2026, 7, 6)))
    db.save_commitment(
        conn,
        Commitment(
            pattern=Pattern.WEAK_VALIDATION,
            rate_num=1,
            rate_den=1,
            period_start=datetime(2026, 6, 22),
            period_end=datetime(2026, 6, 29),
        ),
    )
    result = CliRunner().invoke(main, ["trend", "--db-path", str(db_path)])
    assert result.exit_code == 0, result.output
    assert "Weak validation" in result.output
    assert "| 2026-W27 | 1/1" in result.output
    assert "| 2026-W28 | 0/1" in result.output


def test_trend_without_commitment_prints_notice(tmp_path: Path) -> None:
    db_path = tmp_path / "c.db"
    db.connect(db_path)
    result = CliRunner().invoke(main, ["trend", "--db-path", str(db_path)])
    assert result.exit_code == 0
    assert "No habit committed yet" in result.output
