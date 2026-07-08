from datetime import datetime

from chiron import heuristics
from chiron.models import Finding, Pattern, Session, ToolCall, Turn


def test_pattern_slugs_are_the_spec_contract() -> None:
    assert {p.value for p in Pattern} == {
        "weak-validation",
        "correction-loop",
        "missing-success-criteria",
        "late-constraints",
        "premature-implementation",
    }


def test_trackable_excludes_premature_implementation() -> None:
    assert Pattern.PREMATURE_IMPLEMENTATION not in Pattern.trackable()
    assert len(Pattern.trackable()) == 4


def test_local_patterns_need_no_api() -> None:
    assert Pattern.WEAK_VALIDATION.mode == "local"
    assert Pattern.CORRECTION_LOOP.mode == "local"
    assert Pattern.LATE_CONSTRAINTS.mode == "api"


def test_experimental_flag() -> None:
    assert Pattern.PREMATURE_IMPLEMENTATION.experimental
    assert not Pattern.LATE_CONSTRAINTS.experimental


def test_session_name_truncates_first_prompt() -> None:
    turn = Turn(role="user", text="x" * 200, timestamp=datetime(2026, 7, 1))
    s = Session(id="abc", project="my-proj", turns=[turn])
    assert s.name.startswith("my-proj: ")
    assert len(s.name) <= 60 + len("my-proj: ")


def test_finding_carries_mode_and_session() -> None:
    f = Finding(
        pattern=Pattern.CORRECTION_LOOP, mode="local", session_id="abc", evidence=["no, undo that"]
    )
    assert f.mode == "local"


def test_tool_call_success_flag() -> None:
    tc = ToolCall(name="Bash", summary="pytest -q", success=True)
    assert tc.success


def test_correction_regex_matches_corrections_not_content() -> None:
    rx = heuristics.CORRECTION_RE
    assert rx.search("no, that's not what I meant")
    assert rx.search("please undo that change")
    assert rx.search("stop, revert it")
    assert rx.search("wait, I said the loader in config/")
    assert rx.search("this is wrong, the API changed")
    assert not rx.search("nothing to notice here")
    assert not rx.search("the undoing of the plan")
    # Tuned on real history: constraints and idioms are not corrections.
    assert not rx.search("## Do NOT build\n- No router / routing logic")
    assert not rx.search("build it with no cloud integration")
    assert not rx.search("no need to ask, I will test when it is done")
    assert not rx.search("the claim is wrong per the review doc")


def test_test_runners_are_exact_commands_not_substrings() -> None:
    assert "pytest" in heuristics.TEST_RUNNERS
    assert "latest.py" not in heuristics.TEST_RUNNERS


def test_named_constants_exist() -> None:
    assert heuristics.CORRECTION_THRESHOLD == 2
    assert heuristics.SKELETON_VERSION == "SKELETON_V1"
    assert "prettier" in heuristics.FORMATTER_TOOLS
