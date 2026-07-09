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
    def headline(self) -> str:
        """Plain sentence a person would say out loud — opens the top-pattern section."""
        return _HEADLINE[self]

    def cost_sentence(self, n: int, total: int) -> str:
        """Situation in one sentence: how often, and what it cost."""
        return _COST_SENTENCE[self].format(n=n, total=total)

    @property
    def habit_summary(self) -> str:
        """'Same pattern each time: …' — the underlying habit in plain words."""
        return _HABIT_SUMMARY[self]

    @classmethod
    def trackable(cls) -> tuple["Pattern", ...]:
        """The four patterns a habit commitment may target (PRD §7.3.1 pick list)."""
        return tuple(p for p in cls if p is not cls.PREMATURE_IMPLEMENTATION)


_HEADLINE = {
    Pattern.WEAK_VALIDATION: "You accept changes without seeing them work.",
    Pattern.CORRECTION_LOOP: "Your first ask isn't carrying enough to get it right.",
    Pattern.MISSING_SUCCESS_CRITERIA: "You ask for work without saying what good looks like.",
    Pattern.LATE_CONSTRAINTS: "You keep discovering constraints after the fact.",
    Pattern.PREMATURE_IMPLEMENTATION: "Claude starts building before the plan is settled.",
}

_COST_SENTENCE = {
    Pattern.WEAK_VALIDATION: (
        "{n} of {total} sessions this stretch changed files and ended without a test run "
        "or a look at the result — whatever broke will surface later, when it's harder to trace."
    ),
    Pattern.CORRECTION_LOOP: (
        "{n} of {total} sessions this stretch turned into patch-the-patch — the same piece "
        "of work corrected more than once, each round costing another turn."
    ),
    Pattern.MISSING_SUCCESS_CRITERIA: (
        "{n} of {total} sessions this stretch asked for work with no stated 'done', "
        "so Claude optimized for its own guess of what you wanted."
    ),
    Pattern.LATE_CONSTRAINTS: (
        "{n} of {total} sessions this stretch had a real constraint show up only after "
        "you'd already gotten a first answer, and each time, something had to be redone."
    ),
    Pattern.PREMATURE_IMPLEMENTATION: (
        "{n} of {total} sessions this stretch had building start before the plan was "
        "agreed — take this one with some salt, it's the hardest to judge from the outside."
    ),
}

_HABIT_SUMMARY = {
    Pattern.WEAK_VALIDATION: ("the session ended at 'looks done' instead of 'shown working'."),
    Pattern.CORRECTION_LOOP: (
        "the information Claude needed existed up front — it just arrived one correction at a time."
    ),
    Pattern.MISSING_SUCCESS_CRITERIA: (
        "Claude had to guess what 'good' meant, and guessed differently than you."
    ),
    Pattern.LATE_CONSTRAINTS: (
        "the constraint was always something you already knew — you just said it after "
        "the work instead of before it."
    ),
    Pattern.PREMATURE_IMPLEMENTATION: (
        "building started before you and Claude agreed on what to build."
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
class Counterfactual:
    """One short original ask + the one sentence that would have prevented the pattern."""

    instead_of: str
    addition: str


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
