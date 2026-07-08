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
