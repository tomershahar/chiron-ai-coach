"""Parse Claude Code session history (JSONL, one file per session) into Sessions.

Read-only over the history root. Unknown record types are normal noise and ignored;
only unparseable lines count as skipped. Thinking blocks and raw tool output never
survive parsing.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from chiron.heuristics import (
    HEADLESS_ENTRYPOINT_PREFIXES,
    SYSTEM_INJECTED_PREFIXES,
    TOOL_SUMMARY_MAX_CHARS,
)
from chiron.models import Session, ToolCall, Turn


@dataclass
class ParseResult:
    sessions: list[Session] = field(default_factory=list)
    skipped: int = 0  # unparseable lines across all files


def _timestamp(record: dict) -> datetime | None:
    raw = record.get("timestamp")
    if not raw:
        return None
    try:
        # Normalize to naive UTC so DB text comparisons stay consistent.
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _tool_summary(tool_input: dict) -> str:
    if not isinstance(tool_input, dict):
        return str(tool_input)[:TOOL_SUMMARY_MAX_CHARS]
    line = tool_input.get("command") or tool_input.get("file_path") or json.dumps(tool_input)
    return str(line)[:TOOL_SUMMARY_MAX_CHARS]


def parse_session_file(path: Path) -> tuple[Session | None, int]:
    """Parse one session file. Returns (session or None, count of unparseable lines)."""
    skipped = 0
    turns: list[Turn] = []
    calls_by_id: dict[str, ToolCall] = {}
    session_id = path.stem
    project = path.parent.name

    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None, 0

    for line in lines:
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            skipped += 1
            continue
        if not isinstance(record, dict):
            skipped += 1
            continue
        if record.get("isSidechain") is True:
            # Subagent transcript: shares the parent sessionId, and its "user"
            # turns are an agent, not the human. Never coaching material.
            return None, skipped
        entrypoint = record.get("entrypoint", "")
        if isinstance(entrypoint, str) and entrypoint.startswith(HEADLESS_ENTRYPOINT_PREFIXES):
            # Programmatic session (claude -p / SDK) — includes Chiron's own
            # evaluator calls; ingesting them would make Chiron audit itself.
            return None, skipped

        session_id = record.get("sessionId", session_id)
        cwd = record.get("cwd")
        if cwd:
            project = Path(cwd).name

        rtype = record.get("type")
        message = record.get("message")
        if rtype == "user" and isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str):
                if content.lstrip().startswith(SYSTEM_INJECTED_PREFIXES):
                    continue  # injected by the harness, not typed by the human
                turns.append(Turn(role="user", text=content, timestamp=_timestamp(record)))
            elif isinstance(content, list):
                # Tool results ride on user-type records: only success/fail survives.
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        call = calls_by_id.get(block.get("tool_use_id", ""))
                        if call:
                            call.success = not block.get("is_error", False)
        elif rtype == "assistant" and isinstance(message, dict):
            texts: list[str] = []
            tool_calls: list[ToolCall] = []
            for block in message.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text":
                    texts.append(block.get("text", ""))
                elif block.get("type") == "tool_use":
                    call = ToolCall(
                        name=block.get("name", "?"),
                        summary=_tool_summary(block.get("input", {})),
                        success=True,
                    )
                    tool_calls.append(call)
                    if block.get("id"):
                        calls_by_id[block["id"]] = call
            if texts or tool_calls:
                turns.append(
                    Turn(
                        role="assistant",
                        text="\n".join(texts),
                        timestamp=_timestamp(record),
                        tool_calls=tool_calls,
                    )
                )
        # every other record type is noise: hooks, modes, queue ops, summaries, …

    if not any(t.role == "user" and t.text for t in turns):
        return None, skipped

    stamps = [t.timestamp for t in turns if t.timestamp]
    return (
        Session(
            id=session_id,
            project=project,
            turns=turns,
            started_at=min(stamps) if stamps else None,
            ended_at=max(stamps) if stamps else None,
        ),
        skipped,
    )


def parse_history(root: Path) -> ParseResult:
    """Parse every session file under a history root (read-only)."""
    result = ParseResult()
    for path in sorted(root.rglob("*.jsonl")):
        session, skipped = parse_session_file(path)
        result.skipped += skipped
        if session:
            result.sessions.append(session)
    return result
