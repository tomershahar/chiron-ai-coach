from datetime import datetime
from pathlib import Path

from click.testing import CliRunner

from chiron import cli, db
from chiron.cli import main
from chiron.detect_api import EvalOutcome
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
        cli,
        "evaluate_sessions",
        lambda sessions, on_progress=None: EvalOutcome(
            findings=[finding], evaluated_ids={s.id for s in sessions}
        ),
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


def test_second_digest_run_uses_cache_not_api(tmp_path: Path, monkeypatch) -> None:
    calls: list[int] = []

    def fake_eval(sessions, on_progress=None):
        calls.append(len(sessions))
        return EvalOutcome(evaluated_ids={s.id for s in sessions})

    monkeypatch.setattr(cli, "evaluate_sessions", fake_eval)
    monkeypatch.setattr(cli, "generate_counterfactual", lambda s, p: None)
    db_path = seeded_db(tmp_path)
    args = ["digest", "--db-path", str(db_path), "--output-dir", str(tmp_path / "out")]
    assert CliRunner().invoke(main, args).exit_code == 0
    assert CliRunner().invoke(main, args).exit_code == 0
    assert calls == [1]  # second run: everything cached, evaluator never called


def test_api_notices_are_printed(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        cli,
        "evaluate_sessions",
        lambda sessions, on_progress=None: EvalOutcome(
            notices=["'claude' CLI not found — skipped."]
        ),
    )
    result = CliRunner().invoke(
        main,
        ["digest", "--db-path", str(seeded_db(tmp_path)), "--output-dir", str(tmp_path / "out")],
    )
    assert result.exit_code == 0
    assert "claude' CLI not found" in result.output
