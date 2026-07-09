from pathlib import Path

from chiron.backfill import parse_session_file
from chiron.detect_local import detect_correction_loop, detect_weak_validation
from chiron.models import Pattern, Session, ToolCall, Turn

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> Session:
    session, _ = parse_session_file(FIXTURES / name)
    assert session is not None
    return session


def make_session(turns: list[Turn]) -> Session:
    return Session(id="t", project="p", turns=turns)


# --- correction loop ---


def test_correction_loop_flags_two_correcting_turns() -> None:
    finding = detect_correction_loop(load("session_correction.jsonl"))
    assert finding is not None
    assert finding.pattern is Pattern.CORRECTION_LOOP
    assert finding.mode == "local"
    # evidence is one story sentence, not a list of log lines
    [story] = finding.evidence
    assert story.startswith("the ask needed 2 corrections")
    assert "not what I meant" in story


def test_correction_loop_counts_turns_not_keyword_matches() -> None:
    # One turn with several correction keywords is one correction, not a loop.
    finding = detect_correction_loop(load("session_malformed.jsonl"))
    assert finding is None


def test_correction_loop_ignores_clean_sessions() -> None:
    assert detect_correction_loop(load("session_validated.jsonl")) is None


# --- weak validation ---


def test_weak_validation_flags_session_without_test_run() -> None:
    # session_correction edits files, runs only "python latest.py" (not a test
    # runner — the substring-"test" trap), never reads back: weak validation.
    finding = detect_weak_validation(load("session_correction.jsonl"))
    assert finding is not None
    assert finding.pattern is Pattern.WEAK_VALIDATION
    assert finding.mode == "local"


def test_weak_validation_passes_session_with_test_runner() -> None:
    assert detect_weak_validation(load("session_validated.jsonl")) is None


def test_prefixed_test_runner_counts() -> None:
    turns = [
        Turn(role="user", text="fix it"),
        Turn(
            role="assistant",
            text="",
            tool_calls=[
                ToolCall(name="Edit", summary="/app/x.py", success=True),
                ToolCall(name="Bash", summary="uv run pytest -q", success=True),
            ],
        ),
    ]
    assert detect_weak_validation(make_session(turns)) is None


def test_formatter_never_counts_as_validation() -> None:
    turns = [
        Turn(role="user", text="fix it"),
        Turn(
            role="assistant",
            text="",
            tool_calls=[
                ToolCall(name="Edit", summary="/app/x.py", success=True),
                ToolCall(name="Bash", summary="ruff format .", success=True),
            ],
        ),
    ]
    assert detect_weak_validation(make_session(turns)) is not None


def test_final_read_counts_as_validation() -> None:
    turns = [
        Turn(role="user", text="fix it"),
        Turn(
            role="assistant",
            text="",
            tool_calls=[
                ToolCall(name="Edit", summary="/app/x.py", success=True),
                ToolCall(name="Read", summary="/app/x.py", success=True),
            ],
        ),
    ]
    assert detect_weak_validation(make_session(turns)) is None


def test_read_then_edit_same_file_is_not_validation() -> None:
    turns = [
        Turn(role="user", text="fix it"),
        Turn(
            role="assistant",
            text="",
            tool_calls=[
                ToolCall(name="Read", summary="/app/x.py", success=True),
                ToolCall(name="Edit", summary="/app/x.py", success=True),
            ],
        ),
    ]
    assert detect_weak_validation(make_session(turns)) is not None


def test_pure_qa_session_is_not_flagged() -> None:
    # No file modifications happened — "didn't validate" is meaningless.
    assert detect_weak_validation(load("session_malformed.jsonl")) is None
