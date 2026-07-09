"""Local-only friction detectors: zero API calls, always available (PRD §7.2).

Pure functions over parsed sessions; all tunable values live in heuristics.py.
"""

from chiron import heuristics
from chiron.models import Finding, Pattern, Session

_EDIT_TOOLS = frozenset({"Edit", "Write", "NotebookEdit", "MultiEdit"})
_READ_TOOLS = frozenset({"Read"})


def _snippet_around(text: str, start: int, end: int) -> str:
    """One-line evidence snippet centered on the matched phrase."""
    span = heuristics.EVIDENCE_SNIPPET_CHARS
    pad = max(0, (span - (end - start)) // 2)
    lo, hi = max(0, start - pad), min(len(text), end + pad)
    snippet = " ".join(text[lo:hi].split())
    prefix = "…" if lo > 0 else ""
    suffix = "…" if hi < len(text) else ""
    return f"{prefix}{snippet}{suffix}"


def detect_correction_loop(session: Session) -> Finding | None:
    """Flag sessions where the user corrected Claude in >= CORRECTION_THRESHOLD turns.

    Counts correcting *turns*, not keyword matches — one turn with three
    correction phrases is one correction, not a loop. Long turns are skipped:
    real corrections are short replies, long ones are pasted docs where the
    keywords are content.
    """
    hits = []
    for t in session.turns:
        if t.role != "user" or len(t.text) > heuristics.CORRECTION_MAX_TURN_CHARS:
            continue
        m = heuristics.CORRECTION_RE.search(t.text.strip())
        if m:
            hits.append(_snippet_around(t.text.strip(), m.start(), m.end()))
    if len(hits) < heuristics.CORRECTION_THRESHOLD:
        return None
    # Evidence is one story sentence (digest rule: retell, never dump log lines).
    quotes = ", then ".join(f"“{h[:60]}”" for h in hits[:2])
    story = f"the ask needed {len(hits)} corrections before it landed — {quotes}"
    return Finding(
        pattern=Pattern.CORRECTION_LOOP,
        mode="local",
        session_id=session.id,
        evidence=[story],
    )


def _is_test_run(command: str) -> bool:
    cmd = command.strip()
    if any(cmd == f or cmd.startswith(f + " ") for f in heuristics.FORMATTER_TOOLS):
        return False
    return any(cmd == r or cmd.startswith(r + " ") for r in heuristics.TEST_RUNNERS)


def detect_weak_validation(session: Session) -> Finding | None:
    """Flag sessions that modified files but ended without a validation signal.

    Validation = a test-runner Bash call, or a Read with no later edit to the
    same file (a read that ends the sequence is "I checked and I'm done";
    read-then-edit is still mid-iteration). Formatters never count. Sessions
    that modified nothing are skipped — nothing needed validating.
    """
    calls = [c for t in session.turns for c in t.tool_calls]
    edited_anything = any(c.name in _EDIT_TOOLS for c in calls)
    if not edited_anything:
        return None

    for i, call in enumerate(calls):
        if call.name == "Bash" and call.success and _is_test_run(call.summary):
            return None
        if call.name in _READ_TOOLS:
            later_edit_same_file = any(
                c.name in _EDIT_TOOLS and c.summary == call.summary for c in calls[i + 1 :]
            )
            if not later_edit_same_file:
                return None

    return Finding(
        pattern=Pattern.WEAK_VALIDATION,
        mode="local",
        session_id=session.id,
        evidence=[
            "files were changed and the session ended right after — "
            "no test run, no read-back of the result"
        ],
    )


def detect_all_local(session: Session) -> list[Finding]:
    findings = [detect_correction_loop(session), detect_weak_validation(session)]
    return [f for f in findings if f]
