"""Core data types. Pattern slugs are the contract between detection, digest, commit, and trend."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Literal

DetectionMode = Literal["local", "api"]

SESSION_NAME_PROMPT_CHARS = 60


class Pattern(Enum):
    WEAK_VALIDATION = "weak-validation"
    CORRECTION_LOOP = "correction-loop"
    MISSING_SUCCESS_CRITERIA = "missing-success-criteria"
    LATE_CONSTRAINTS = "late-constraints"
    PREMATURE_IMPLEMENTATION = "premature-implementation"

    @property
    def mode(self) -> DetectionMode:
        if self in (Pattern.WEAK_VALIDATION, Pattern.CORRECTION_LOOP):
            return "local"
        return "api"

    @property
    def experimental(self) -> bool:
        return self is Pattern.PREMATURE_IMPLEMENTATION

    @property
    def title(self) -> str:
        return self.value.replace("-", " ").capitalize()

    @property
    def why(self) -> str:
        return _WHY[self]

    @property
    def what_happened(self) -> str:
        return _WHAT_HAPPENED[self]

    @property
    def fix(self) -> str:
        return _FIX[self]

    @classmethod
    def trackable(cls) -> tuple["Pattern", ...]:
        """The four patterns a habit commitment may target (PRD §7.3.1 pick list)."""
        return tuple(p for p in cls if p is not cls.PREMATURE_IMPLEMENTATION)


_WHY = {
    Pattern.WEAK_VALIDATION: "Unvalidated changes surface as bugs later, when they cost more to trace.",
    Pattern.CORRECTION_LOOP: "Likely cost: extra correction turns and rework.",
    Pattern.MISSING_SUCCESS_CRITERIA: "Without a stated 'good', Claude optimizes for a guess.",
    Pattern.LATE_CONSTRAINTS: "Constraints arriving after the first attempt force rework of finished output.",
    Pattern.PREMATURE_IMPLEMENTATION: "Output produced before the plan settles usually gets thrown away.",
}

_WHAT_HAPPENED = {
    Pattern.WEAK_VALIDATION: (
        "These sessions changed files but ended without any check that the change actually "
        "works — no test run, no read-back of the result. You accepted output on trust."
    ),
    Pattern.CORRECTION_LOOP: (
        "You corrected Claude repeatedly in the same session — the first ask didn't carry "
        "enough information to get it right, so the session turned into patch-the-patch."
    ),
    Pattern.MISSING_SUCCESS_CRITERIA: (
        "Work was requested without saying what 'done' or 'good' looks like, so Claude "
        "optimized for its own guess of what you wanted."
    ),
    Pattern.LATE_CONSTRAINTS: (
        "A constraint that shaped the work surfaced only after Claude had already produced "
        "a first version — the work then had to be redone to fit it."
    ),
    Pattern.PREMATURE_IMPLEMENTATION: (
        "Claude started building before the problem or plan was settled — output produced "
        "that early often gets thrown away."
    ),
}

_FIX = {
    Pattern.WEAK_VALIDATION: (
        "Make proof part of the ask itself: end requests with 'run the tests and show me "
        "the output' or 'show me the result before I accept'."
    ),
    Pattern.CORRECTION_LOOP: (
        "The second time you correct, stop patching — restate the whole task in one "
        "message with everything you now know you want."
    ),
    Pattern.MISSING_SUCCESS_CRITERIA: (
        "End the opening message with one sentence: 'Done means: …'."
    ),
    Pattern.LATE_CONSTRAINTS: (
        "Before the first prompt, spend 30 seconds listing constraints you already know "
        "(compatibility, versioning, your own limits) and put them in the opening message."
    ),
    Pattern.PREMATURE_IMPLEMENTATION: (
        "Ask for a plan first and say explicitly: 'don't write code yet'."
    ),
}


@dataclass
class ToolCall:
    name: str
    summary: str  # one line, never raw output
    success: bool


@dataclass
class Turn:
    role: Literal["user", "assistant"]
    text: str
    timestamp: datetime | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)


@dataclass
class Session:
    id: str
    project: str
    turns: list[Turn] = field(default_factory=list)
    started_at: datetime | None = None
    ended_at: datetime | None = None

    @property
    def name(self) -> str:
        """Digest display name: project + first line of first user prompt (SPEC assumption 6)."""
        first = next((t.text for t in self.turns if t.role == "user"), "")
        first_line = first.strip().splitlines()[0] if first.strip() else ""
        return f"{self.project}: {first_line[:SESSION_NAME_PROMPT_CHARS]}"


@dataclass
class Commitment:
    """A tracked habit: the pattern plus its measured rate when committed (plan: stored-vs-fresh)."""

    pattern: Pattern
    rate_num: int
    rate_den: int
    period_start: datetime
    period_end: datetime
    created_at: datetime | None = None


@dataclass
class Finding:
    pattern: Pattern
    mode: DetectionMode
    session_id: str
    evidence: list[str] = field(default_factory=list)  # short snippets, max heuristics.MAX_EXAMPLES
