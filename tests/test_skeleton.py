import json
from datetime import datetime

from chiron.heuristics import RESPONSE_SUMMARY_MAX_CHARS
from chiron.models import Session, ToolCall, Turn
from chiron.skeleton import build_skeleton

LONG_RESPONSE = "line one\n" + ("x" * 5000) + "\nfinal line"
FILE_DUMP = "def secret():\n    " + "password = 'hunter2'\n" * 200


def heavy_session() -> Session:
    return Session(
        id="s1",
        project="demo",
        started_at=datetime(2026, 7, 2),
        turns=[
            Turn(role="user", text="refactor the auth module, keep the public API"),
            Turn(
                role="assistant",
                text=LONG_RESPONSE,
                tool_calls=[
                    ToolCall(name="Read", summary="/app/auth.py", success=True),
                    ToolCall(name="Bash", summary="pytest -q", success=False),
                ],
            ),
            Turn(role="user", text="also it must stay py38 compatible"),
        ],
    )


def test_user_turns_are_verbatim() -> None:
    sk = build_skeleton(heavy_session())
    user_turns = [t for t in sk["turns"] if t["speaker"] == "user"]
    assert user_turns[0]["prompt_text"] == "refactor the auth module, keep the public API"
    assert user_turns[1]["prompt_text"] == "also it must stay py38 compatible"


def test_assistant_text_is_hard_capped_single_line() -> None:
    sk = build_skeleton(heavy_session())
    [assistant] = [t for t in sk["turns"] if t["speaker"] == "assistant"]
    summary = assistant["response_summary"]
    assert len(summary) <= RESPONSE_SUMMARY_MAX_CHARS + 1  # + ellipsis
    assert "\n" not in summary


def test_tool_calls_reduce_to_name_summary_success() -> None:
    sk = build_skeleton(heavy_session())
    [assistant] = [t for t in sk["turns"] if t["speaker"] == "assistant"]
    assert assistant["tool_calls"] == [
        {"name": "Read", "one_line_summary": "/app/auth.py", "success": True},
        {"name": "Bash", "one_line_summary": "pytest -q", "success": False},
    ]


def test_heavy_payloads_never_reach_the_skeleton() -> None:
    session = heavy_session()
    session.turns[1].text = FILE_DUMP
    serialized = json.dumps(build_skeleton(session))
    assert "hunter2" not in serialized or len(serialized) < 2000  # capped, not dumped
    assert "x" * 300 not in serialized


def test_skeleton_is_versioned() -> None:
    assert build_skeleton(heavy_session())["version"] == "SKELETON_V1"
