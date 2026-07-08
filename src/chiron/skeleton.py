"""Pre-processing for API-assisted detection: strip heavy payloads, keep the skeleton.

Design rule is asymmetry (SPEC: Detection Heuristics): the API patterns judge what
the human asked for and when, so user turns stay verbatim; everything else is
reduced hard — tool calls to name + one-line + success/fail, assistant text to a
fixed short form. Raw transcripts never leave this module's input.
"""

from chiron import heuristics
from chiron.models import Session


def _one_line(text: str, limit: int) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit] + "…"


def build_skeleton(session: Session) -> dict:
    turns = []
    for i, t in enumerate(session.turns):
        if t.role == "user":
            turns.append({"turn": i, "speaker": "user", "prompt_text": t.text})
        else:
            turns.append(
                {
                    "turn": i,
                    "speaker": "assistant",
                    "response_summary": _one_line(t.text, heuristics.RESPONSE_SUMMARY_MAX_CHARS),
                    "tool_calls": [
                        {
                            "name": c.name,
                            "one_line_summary": _one_line(
                                c.summary, heuristics.TOOL_SUMMARY_MAX_CHARS
                            ),
                            "success": c.success,
                        }
                        for c in t.tool_calls
                    ],
                }
            )
    return {
        "version": heuristics.SKELETON_VERSION,
        "session_id": session.id,
        "project": session.project,
        "turns": turns,
    }
