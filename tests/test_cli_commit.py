from datetime import datetime
from pathlib import Path

from click.testing import CliRunner

from chiron import db
from chiron.cli import main
from chiron.models import Pattern, Session, ToolCall, Turn


def seeded_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "chiron.db"
    conn = db.connect(db_path)
    # one weak-validation session, one clean session, inside the last 7 days
    db.save_session(
        conn,
        Session(
            id="w1",
            project="demo",
            started_at=datetime.now(),
            turns=[
                Turn(role="user", text="tweak config"),
                Turn(
                    role="assistant",
                    text="",
                    tool_calls=[ToolCall(name="Edit", summary="/a.py", success=True)],
                ),
            ],
        ),
    )
    db.save_session(
        conn,
        Session(
            id="c1",
            project="demo",
            started_at=datetime.now(),
            turns=[Turn(role="user", text="explain the layout")],
        ),
    )
    return db_path


def test_commit_stores_pattern_with_measured_rate(tmp_path: Path) -> None:
    db_path = seeded_db(tmp_path)
    result = CliRunner().invoke(main, ["commit", "weak-validation", "--db-path", str(db_path)])
    assert result.exit_code == 0, result.output
    assert "1/2" in result.output  # measured rate echoed back
    stored = db.latest_commitment(db.connect(db_path))
    assert stored is not None
    assert stored.pattern is Pattern.WEAK_VALIDATION
    assert (stored.rate_num, stored.rate_den) == (1, 2)


def test_commit_api_pattern_measures_baseline_via_api(tmp_path: Path, monkeypatch) -> None:
    from chiron import cli
    from chiron.models import Finding

    db_path = seeded_db(tmp_path)
    finding = Finding(
        pattern=Pattern.LATE_CONSTRAINTS, mode="api", session_id="w1", evidence=["story"]
    )
    from chiron.detect_api import EvalOutcome

    monkeypatch.setattr(
        cli,
        "evaluate_sessions",
        lambda sessions, on_progress=None: EvalOutcome(
            findings=[finding], evaluated_ids={s.id for s in sessions}
        ),
    )
    result = CliRunner().invoke(main, ["commit", "late-constraints", "--db-path", str(db_path)])
    assert result.exit_code == 0, result.output
    stored = db.latest_commitment(db.connect(db_path))
    assert stored is not None
    assert (stored.rate_num, stored.rate_den) == (1, 2)  # from API findings, not local zeros


def test_commit_rejects_untrackable_and_unknown_slugs(tmp_path: Path) -> None:
    db_path = seeded_db(tmp_path)
    for bad in ("premature-implementation", "nonsense"):
        result = CliRunner().invoke(main, ["commit", bad, "--db-path", str(db_path)])
        assert result.exit_code != 0
        assert "weak-validation" in result.output  # error lists the valid picks
