"""Fail silent, not loud (PRD principle 5): no missing dependency may traceback."""

from pathlib import Path

from click.testing import CliRunner

from chiron import cli, db
from chiron.cli import main


def test_digest_on_empty_db_is_calm(tmp_path: Path, monkeypatch) -> None:
    from chiron.detect_api import EvalOutcome

    monkeypatch.setattr(cli, "evaluate_sessions", lambda sessions, on_progress=None: EvalOutcome())
    db.connect(tmp_path / "c.db")
    result = CliRunner().invoke(
        main,
        ["digest", "--db-path", str(tmp_path / "c.db"), "--output-dir", str(tmp_path / "out")],
    )
    assert result.exit_code == 0, result.output
    assert "No friction patterns flagged across 0 sessions" in result.output
    assert (tmp_path / "out").exists()  # the file is still the artifact


def test_trend_on_missing_db_file_is_calm(tmp_path: Path) -> None:
    result = CliRunner().invoke(main, ["trend", "--db-path", str(tmp_path / "fresh.db")])
    assert result.exit_code == 0
    assert "No habit committed yet" in result.output


def test_backfill_twice_is_idempotent(tmp_path: Path) -> None:
    fixtures = Path(__file__).parent / "fixtures"
    db_path = tmp_path / "c.db"
    for _ in range(2):
        result = CliRunner().invoke(
            main, ["backfill", "--history-root", str(fixtures), "--db-path", str(db_path)]
        )
        assert result.exit_code == 0
    assert len(db.load_sessions(db.connect(db_path))) == 3
