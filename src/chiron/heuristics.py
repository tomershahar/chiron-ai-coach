"""ALL tunable detection constants live here — no logic (SPEC: Detection Heuristics).

Tuning these against real transcripts is expected and does not need re-approval;
note which constant changed and why in the commit message.
"""

import re

# --- Correction loop (local) ---
# v0.1: >= threshold hits anywhere in one session. Known weakness: no same-task
# scoping yet; that's the first planned tightening once real data flows.
CORRECTION_THRESHOLD = 2
CORRECTION_RE = re.compile(
    r"\b(no|stop|undo|revert|wrong|not what i (meant|asked|wanted)|"
    r"that'?s not (it|right)|i said|actually,? (no|i))\b",
    re.IGNORECASE,
)

# --- Weak validation (local) ---
# Exact command names, matched against the first token(s) of a bash tool call —
# never substring "test" (false-positives: latest.py, test_value).
TEST_RUNNERS = frozenset(
    {
        "pytest",
        "jest",
        "vitest",
        "go test",
        "cargo test",
        "npm test",
        "npm run test",
        "yarn test",
        "pnpm test",
        "make test",
        "uv run pytest",
        "python -m pytest",
        "rspec",
        "mvn test",
        "gradle test",
    }
)
# Mechanical formatters never count as validation.
FORMATTER_TOOLS = frozenset(
    {"prettier", "gofmt", "rustfmt", "ruff format", "black", "eslint --fix"}
)

# --- Skeleton strip (pre-processing for API-assisted detection) ---
# Versioned so tuning rounds compare named versions on the same transcripts.
SKELETON_VERSION = "SKELETON_V1"
TOOL_SUMMARY_MAX_CHARS = 80  # one-line tool summaries, hard cap
RESPONSE_SUMMARY_MAX_CHARS = 200  # fixed short form of assistant turns, never full text

# --- Digest ---
MAX_EXAMPLES = 3  # examples per finding / digest section
EVIDENCE_SNIPPET_CHARS = 120  # max length of a quoted user-turn snippet
