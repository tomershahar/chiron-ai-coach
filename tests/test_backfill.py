from pathlib import Path

from chiron.backfill import parse_history, parse_session_file

FIXTURES = Path(__file__).parent / "fixtures"


def test_parses_correction_session() -> None:
    session, skipped = parse_session_file(FIXTURES / "session_correction.jsonl")
    assert session is not None
    assert skipped == 0
    assert session.id == "fix-corr-001"
    assert session.project == "demo-app"
    prompts = [t.text for t in session.turns if t.role == "user"]
    assert prompts[0] == "clean up the parser module"
    assert len(prompts) == 3  # tool_result records are not user prompts


def test_extracts_tool_calls_with_summaries() -> None:
    session, _ = parse_session_file(FIXTURES / "session_correction.jsonl")
    assert session is not None
    calls = [c for t in session.turns for c in t.tool_calls]
    assert [c.name for c in calls] == ["Edit", "Edit", "Bash"]
    assert calls[2].summary == "python latest.py"  # bash summary is the command line
    assert all(c.success for c in calls)


def test_validated_session_has_test_run() -> None:
    session, _ = parse_session_file(FIXTURES / "session_validated.jsonl")
    assert session is not None
    bash = [c for t in session.turns for c in t.tool_calls if c.name == "Bash"]
    assert bash[0].summary == "pytest -q"
    assert session.started_at is not None and session.ended_at is not None
    assert session.started_at <= session.ended_at


def test_malformed_lines_skipped_and_counted() -> None:
    session, skipped = parse_session_file(FIXTURES / "session_malformed.jsonl")
    assert session is not None
    assert skipped == 2  # one non-JSON line, one truncated record
    prompts = [t.text for t in session.turns if t.role == "user"]
    assert len(prompts) == 2
    assert "thinking" not in " ".join(t.text for t in session.turns)


def test_thinking_blocks_never_surface() -> None:
    session, _ = parse_session_file(FIXTURES / "session_malformed.jsonl")
    assert session is not None
    assert "internal reasoning" not in " ".join(t.text for t in session.turns)


def test_parse_history_walks_directory() -> None:
    result = parse_history(FIXTURES)
    assert {s.id for s in result.sessions} == {"fix-corr-001", "fix-val-002", "fix-mal-003"}
    assert result.skipped == 2


def test_system_injected_user_turns_are_dropped(tmp_path: Path) -> None:
    f = tmp_path / "s.jsonl"
    f.write_text(
        '{"type":"user","sessionId":"x","timestamp":"2026-07-05T10:00:00Z",'
        '"message":{"role":"user","content":"<local-command-caveat>Caveat: local commands</local-command-caveat>"}}\n'
        '{"type":"user","sessionId":"x","timestamp":"2026-07-05T10:00:01Z",'
        '"message":{"role":"user","content":"real human prompt"}}\n'
    )
    session, _ = parse_session_file(f)
    assert session is not None
    assert [t.text for t in session.turns if t.role == "user"] == ["real human prompt"]
    assert session.name.endswith("real human prompt")


def test_headless_sdk_sessions_are_excluded(tmp_path: Path) -> None:
    # claude -p / SDK sessions — including Chiron's own evaluator calls — must
    # never become coaching material (self-pollution feedback loop).
    f = tmp_path / "headless.jsonl"
    f.write_text(
        '{"type":"user","sessionId":"h1","entrypoint":"sdk-cli",'
        '"timestamp":"2026-07-08T10:00:00Z",'
        '"message":{"role":"user","content":"You are auditing ONE coding-assistant session"}}\n'
    )
    session, _ = parse_session_file(f)
    assert session is None


def test_sidechain_files_are_excluded() -> None:
    # Subagent transcripts share the parent sessionId; their "user" turns are an
    # agent, not the human — never coaching material.
    session, _ = parse_session_file(FIXTURES / "agent-sidechain.jsonl")
    assert session is None


def test_empty_or_promptless_file_yields_no_session(tmp_path: Path) -> None:
    empty = tmp_path / "empty.jsonl"
    empty.write_text("")
    session, skipped = parse_session_file(empty)
    assert session is None
    noise = tmp_path / "noise.jsonl"
    noise.write_text('{"type":"mode","mode":"normal","sessionId":"x"}\n')
    session, _ = parse_session_file(noise)
    assert session is None  # sessions with no user prompt are not coaching material
