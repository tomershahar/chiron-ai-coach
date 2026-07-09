import json
import subprocess
from datetime import datetime

from chiron import detect_api
from chiron.detect_api import evaluate_session, evaluate_sessions, generate_counterfactual
from chiron.models import Pattern, Session, Turn


def session() -> Session:
    return Session(
        id="s1",
        project="demo",
        started_at=datetime(2026, 7, 2),
        turns=[Turn(role="user", text="clean this up")],
    )


def fake_runner(result_text: str, returncode: int = 0):
    def run(cmd, **kwargs):
        assert cmd[0] == "claude" and "-p" in cmd
        assert "--output-format" in cmd and "json" in cmd
        assert kwargs.get("input")  # prompt must travel via stdin, not argv (ARG_MAX)
        payload = json.dumps({"type": "result", "result": result_text})
        return subprocess.CompletedProcess(cmd, returncode, stdout=payload, stderr="")

    return run


def test_happy_path_maps_slugs_to_api_findings() -> None:
    reply = json.dumps(
        {
            "findings": [
                {"pattern": "late-constraints", "evidence": "constraint arrived turn 5"},
                {"pattern": "weak-validation", "evidence": "not an API slug, drop me"},
                {"pattern": "made-up-slug", "evidence": "drop me too"},
            ]
        }
    )
    findings = evaluate_session(session(), runner=fake_runner(reply))
    assert findings is not None
    assert [f.pattern for f in findings] == [Pattern.LATE_CONSTRAINTS]
    assert findings[0].mode == "api"
    assert findings[0].evidence == ["constraint arrived turn 5"]


def test_fenced_json_reply_is_parsed() -> None:
    reply = '```json\n{"findings": []}\n```'
    assert evaluate_session(session(), runner=fake_runner(reply)) == []


def test_malformed_reply_returns_none_not_crash() -> None:
    assert evaluate_session(session(), runner=fake_runner("sorry, I ate the JSON")) is None


def test_nonzero_exit_returns_none() -> None:
    assert evaluate_session(session(), runner=fake_runner("{}", returncode=1)) is None


def test_timeout_returns_none() -> None:
    def exploding(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 1)

    assert evaluate_session(session(), runner=exploding) is None


def test_missing_binary_degrades_with_notice(monkeypatch) -> None:
    monkeypatch.setattr(detect_api.shutil, "which", lambda _: None)
    outcome = evaluate_sessions([session()])
    assert outcome.findings == []
    assert outcome.evaluated_ids == set()
    assert "not found" in outcome.notices[0]


def test_failures_are_counted_and_never_marked_evaluated(monkeypatch) -> None:
    monkeypatch.setattr(detect_api.shutil, "which", lambda _: "/usr/bin/claude")
    outcome = evaluate_sessions([session(), session()], runner=fake_runner("garbage"))
    assert outcome.findings == []
    assert outcome.evaluated_ids == set()  # failures must not be cached
    assert "2 session(s)" in outcome.notices[0]


def test_successful_sessions_are_reported_evaluated(monkeypatch) -> None:
    monkeypatch.setattr(detect_api.shutil, "which", lambda _: "/usr/bin/claude")
    outcome = evaluate_sessions([session()], runner=fake_runner('{"findings": []}'))
    assert outcome.evaluated_ids == {"s1"}


def test_progress_hook_fires_per_session(monkeypatch) -> None:
    monkeypatch.setattr(detect_api.shutil, "which", lambda _: "/usr/bin/claude")
    seen: list[tuple[int, int, str]] = []
    evaluate_sessions(
        [session(), session()],
        runner=fake_runner('{"findings": []}'),
        on_progress=lambda i, total, s: seen.append((i, total, s.id)),
    )
    # concurrent completion: counts arrive once each, order not guaranteed
    assert sorted(i for i, _, _ in seen) == [1, 2]
    assert all(total == 2 and sid == "s1" for _, total, sid in seen)


def test_counterfactual_returns_small_addition(monkeypatch) -> None:
    monkeypatch.setattr(detect_api.shutil, "which", lambda _: "/usr/bin/claude")
    reply = json.dumps({"instead_of": "clean this up", "add": "Keep the public API unchanged."})
    out = generate_counterfactual(session(), Pattern.LATE_CONSTRAINTS, runner=fake_runner(reply))
    assert out is not None
    assert out.instead_of == "clean this up"
    assert out.addition == "Keep the public API unchanged."


def test_counterfactual_addition_is_capped(monkeypatch) -> None:
    monkeypatch.setattr(detect_api.shutil, "which", lambda _: "/usr/bin/claude")
    reply = json.dumps({"instead_of": "x", "add": "y" * 999})
    out = generate_counterfactual(session(), Pattern.LATE_CONSTRAINTS, runner=fake_runner(reply))
    assert out is not None
    assert len(out.addition) <= 200  # one memorable sentence, never a mega-prompt


def test_counterfactual_failure_is_none(monkeypatch) -> None:
    monkeypatch.setattr(detect_api.shutil, "which", lambda _: "/usr/bin/claude")
    assert (
        generate_counterfactual(session(), Pattern.LATE_CONSTRAINTS, runner=fake_runner("nope"))
        is None
    )
