from pathlib import Path

from click.testing import CliRunner

from chiron import db
from chiron.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_backfill_end_to_end(tmp_path: Path) -> None:
    db_path = tmp_path / "chiron.db"
    result = CliRunner().invoke(
        main,
        ["backfill", "--history-root", str(FIXTURES), "--db-path", str(db_path)],
    )
    assert result.exit_code == 0, result.output
    assert "3 sessions" in result.output
    assert "skipped 2" in result.output
    conn = db.connect(db_path)
    assert len(db.load_sessions(conn)) == 3


def test_backfill_since_filters_old_sessions(tmp_path: Path) -> None:
    # All fixture sessions are from 2026-07; --since 1d (relative to now) excludes them.
    db_path = tmp_path / "chiron.db"
    result = CliRunner().invoke(
        main,
        ["backfill", "--history-root", str(FIXTURES), "--db-path", str(db_path), "--since", "1d"],
    )
    assert result.exit_code == 0, result.output
    conn = db.connect(db_path)
    assert db.load_sessions(conn) == []


def test_backfill_missing_root_fails_soft(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        main,
        [
            "backfill",
            "--history-root",
            str(tmp_path / "ghost"),
            "--db-path",
            str(tmp_path / "c.db"),
        ],
    )
    assert result.exit_code == 0  # fail silent, not loud
    assert "No session history found" in result.output
