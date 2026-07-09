"""Assemble digest data: habit check first, then this week's top pattern (PRD §7.3).

Pure over parsed sessions — no I/O. API-assisted findings arrive as a parameter
so local-only mode is just "don't pass any".
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from chiron import heuristics
from chiron.detect_local import detect_all_local
from chiron.models import (
    Commitment,
    Counterfactual,
    DetectionMode,
    Finding,
    Pattern,
    Session,
)


@dataclass
class Example:
    session_name: str
    snippet: str


@dataclass
class TopPattern:
    pattern: Pattern
    session_count: int
    total_sessions: int
    examples: list[Example]
    mode: DetectionMode  # kept in data (PRD §11) but never rendered in digest copy
    experimental: bool
    counterfactual: Counterfactual | None = None


@dataclass
class HabitCheck:
    pattern: Pattern
    old_num: int
    old_den: int
    new_num: int
    new_den: int
    good_example: Example | None
    slipping_example: Example | None

    @property
    def improved(self) -> bool:
        old = self.old_num / self.old_den if self.old_den else 0.0
        new = self.new_num / self.new_den if self.new_den else 0.0
        return new < old


@dataclass
class DigestData:
    period_start: datetime
    period_end: datetime
    sessions_analyzed: int
    habit: HabitCheck | None = None
    top: TopPattern | None = None
    # recommended first — the picker names the front-runner instead of listing blind
    commitment_options: tuple[Pattern, ...] = field(default_factory=Pattern.trackable)
    recommended: Pattern | None = None


def build_digest(
    sessions: list[Session],
    period_start: datetime,
    period_end: datetime,
    commitment: Commitment | None = None,
    api_findings: list[Finding] | None = None,
) -> DigestData:
    findings: list[Finding] = []
    for session in sessions:
        findings.extend(detect_all_local(session))
    findings.extend(api_findings or [])

    by_pattern: dict[Pattern, list[Finding]] = defaultdict(list)
    for f in findings:
        by_pattern[f.pattern].append(f)

    names = {s.id: s.name for s in sessions}

    def examples_for(pattern: Pattern) -> list[Example]:
        seen: set[str] = set()
        examples = []
        for f in by_pattern[pattern]:
            if f.session_id in seen or not f.evidence:
                continue
            seen.add(f.session_id)
            examples.append(Example(names.get(f.session_id, f.session_id), f.evidence[0]))
            if len(examples) >= heuristics.MAX_EXAMPLES:
                break
        return examples

    data = DigestData(
        period_start=period_start,
        period_end=period_end,
        sessions_analyzed=len(sessions),
    )

    if commitment:
        hits = {f.session_id for f in by_pattern.get(commitment.pattern, [])}
        # A good example is a session that did real work and still avoided the
        # pattern — not a trivial chat where the pattern couldn't occur.
        clean = [s for s in sessions if s.id not in hits]
        good = next(
            (s for s in clean if any(t.tool_calls for t in s.turns)),
            clean[0] if clean else None,
        )
        slipping = examples_for(commitment.pattern)
        data.habit = HabitCheck(
            pattern=commitment.pattern,
            old_num=commitment.rate_num,
            old_den=commitment.rate_den,
            new_num=len(hits),
            new_den=len(sessions),
            good_example=Example(good.name, "no recurrence in this session") if good else None,
            slipping_example=slipping[0] if slipping else None,
        )

    ranked = sorted(
        by_pattern.items(),
        key=lambda kv: (-len({f.session_id for f in kv[1]}), kv[0].value),
    )
    if ranked:
        pattern, pattern_findings = ranked[0]
        data.top = TopPattern(
            pattern=pattern,
            session_count=len({f.session_id for f in pattern_findings}),
            total_sessions=len(sessions),
            examples=examples_for(pattern),
            mode=pattern.mode,
            experimental=pattern.experimental,
        )
        # Front-runner for the habit picker: most frequent *trackable* pattern.
        trackable_ranked = [p for p, _ in ranked if p in Pattern.trackable()]
        if trackable_ranked:
            data.recommended = trackable_ranked[0]
            data.commitment_options = (
                data.recommended,
                *(p for p in Pattern.trackable() if p is not data.recommended),
            )
    return data


def pattern_rate(sessions: list[Session], pattern: Pattern) -> tuple[int, int]:
    """(sessions flagged, sessions total) for one pattern — used by commit and trend."""
    flagged = sum(1 for s in sessions if any(f.pattern is pattern for f in detect_all_local(s)))
    return flagged, len(sessions)


def weekly_rates(
    sessions: list[Session],
    pattern: Pattern,
    stored_findings: list[Finding] | None = None,
) -> list[tuple[str, int, int]]:
    """Per ISO-week (label, flagged, total) rows for the tracked pattern (PRD §7.6).

    Local patterns are re-detected live (cheap). API patterns are counted from
    stored findings — they're only measured when a digest or baseline runs, so
    the caller must pass what the DB has.
    """
    weeks: dict[str, list[Session]] = defaultdict(list)
    for s in sessions:
        if s.started_at is None:
            continue
        year, week, _ = s.started_at.isocalendar()
        weeks[f"{year}-W{week:02d}"].append(s)

    if pattern.mode == "local":
        return [(label, *pattern_rate(weeks[label], pattern)) for label in sorted(weeks)]

    flagged_ids = {f.session_id for f in stored_findings or [] if f.pattern is pattern}
    return [
        (label, sum(1 for s in weeks[label] if s.id in flagged_ids), len(weeks[label]))
        for label in sorted(weeks)
    ]
