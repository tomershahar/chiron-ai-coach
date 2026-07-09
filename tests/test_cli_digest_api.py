from datetime import datetime
from pathlib import Path

from click.testing import CliRunner

from chiron import cli, db
from chiron.cli import main
from chiron.models import Counterfactual, Finding, Pattern, Session, Turn


def seeded_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "c.db"
    conn = db.connect(db_path)
    db.save_session(
        conn,
        Session(
            id="s1",
            project="demo",
            started_at=datetime.now(),
            turns=[Turn(role="user", text="clean this up")],
        ),
    )
    return db_path


def test_no_api_flag_skips_evaluator(tmp_path: Path, monkeypatch) -> None:
    def boom(*a, **k):
        raise AssertionError("evaluator must not be called with --no-api")

    monkeypatch.setattr(cli, "evaluate_sessions", boom)
    result = CliRunner().invoke(
        main,
        [
            "digest",
            "--no-api",
            "--db-path",
            str(seeded_db(tmp_path)),
            "--output-dir",
            str(tmp_path / "out"),
        ],
    )
    assert result.exit_code == 0, result.output


def test_api_findings_and_counterfactual_reach_the_digest(tmp_path: Path, monkeypatch) -> None:
    finding = Finding(
        pattern=Pattern.LATE_CONSTRAINTS,
        mode="api",
        session_id="s1",
        evidence=["constraint arrived at turn 9"],
    )
    monkeypatch.setattr(
        cli, "evaluate_sessions", lambda sessions, on_progress=None: ([finding], [])
    )
    monkeypatch.setattr(
        cli,
        "generate_counterfactual",
        lambda session, pattern: Counterfactual(
            instead_of="clean this up", addition="Keep the public API unchanged."
        ),
    )
    out_dir = tmp_path / "out"
    result = CliRunner().invoke(
        main, ["digest", "--db-path", str(seeded_db(tmp_path)), "--output-dir", str(out_dir)]
    )
    assert result.exit_code == 0, result.output
    assert "Late constraints" in result.output
    md = next(out_dir.glob("digest-*.md")).read_text()
    assert "constraint arrived at turn 9" in md
    assert "API-assisted" not in md  # implementation detail never reaches digest copy
    assert "Try adding one sentence up front" in md
    assert '"Keep the public API unchanged."' in md
    assert "`chiron commit late-constraints` — the one above" in md


def test_api_notices_are_printed(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        cli,
        "evaluate_sessions",
        lambda sessions, on_progress=None: ([], ["'claude' CLI not found — skipped."]),
    )
    result = CliRunner().invoke(
        main,
        ["digest", "--db-path", str(seeded_db(tmp_path)), "--output-dir", str(tmp_path / "out")],
    )
    assert result.exit_code == 0
    assert "claude' CLI not found" in result.output
