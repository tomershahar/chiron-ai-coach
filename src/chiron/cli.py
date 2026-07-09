"""Chiron CLI entrypoint. The complete v0.1 surface: backfill, digest, commit, trend."""

import re
from datetime import datetime, timedelta
from pathlib import Path

import click

from chiron import __version__, db
from chiron.backfill import parse_history
from chiron.config import load_config
from chiron.detect_api import evaluate_sessions, generate_counterfactual
from chiron.digest import build_digest, pattern_rate, weekly_rates
from chiron.heuristics import SKELETON_VERSION
from chiron.models import Commitment, Pattern
from chiron.render import write_digest


@click.group()
@click.version_option(__version__, prog_name="chiron")
def main() -> None:
    """Chiron: private AI usage coach for Claude Code sessions."""


def _parse_since(value: str | None) -> datetime | None:
    if not value:
        return None
    m = re.fullmatch(r"(\d+)d", value)
    if not m:
        raise click.BadParameter("use the form '7d' / '30d'", param_hint="--since")
    return datetime.now() - timedelta(days=int(m.group(1)))


@main.command()
@click.option("--since", default=None, help="Only ingest sessions newer than e.g. 30d.")
@click.option(
    "--history-root",
    type=click.Path(path_type=Path),
    default=None,
    help="Override the Claude Code history root from ~/.chironrc.",
)
@click.option(
    "--db-path",
    type=click.Path(path_type=Path),
    default=None,
    help="Override the SQLite path from ~/.chironrc.",
)
def backfill(since: str | None, history_root: Path | None, db_path: Path | None) -> None:
    """Parse existing Claude Code session history into the local Chiron database."""
    cfg = load_config()
    root = (history_root or cfg.history_root).expanduser()
    cutoff = _parse_since(since)

    if not root.is_dir():
        click.echo(f"No session history found at {root} — nothing to backfill.")
        return

    result = parse_history(root)
    sessions = [
        s
        for s in result.sessions
        if cutoff is None or (s.started_at is not None and s.started_at >= cutoff)
    ]

    conn = db.connect((db_path or cfg.db_path).expanduser())
    for session in sessions:
        db.save_session(conn, session)

    turns = sum(len(s.turns) for s in sessions)
    click.echo(
        f"Backfilled {len(sessions)} sessions ({turns} turns), "
        f"skipped {result.skipped} unparseable lines."
    )


def _api_findings_cached(conn, sessions, on_progress) -> tuple[list, list[str]]:
    """API findings for these sessions: stored results for already-scored ones,
    fresh evaluation only for the rest (evaluations are cached per skeleton version)."""
    already = db.evaluated_ids(conn, SKELETON_VERSION)
    pending = [s for s in sessions if s.id not in already]
    cached_count = len(sessions) - len(pending)
    if pending:
        click.echo(
            f"API analysis: {len(pending)} new sessions via claude -p"
            + (f" ({cached_count} already scored)" if cached_count else "")
            + " — skip with --no-api…",
            err=True,
        )
        outcome = evaluate_sessions(pending, on_progress=on_progress)
        db.save_findings(conn, outcome.findings)
        db.mark_evaluated(conn, outcome.evaluated_ids, SKELETON_VERSION)
        notices = outcome.notices
    elif cached_count:
        click.echo(f"API analysis: all {cached_count} sessions already scored (cached).", err=True)
        notices = []
    else:
        notices = []
    session_ids = {s.id for s in sessions}
    findings = [
        f for f in db.load_findings(conn) if f.mode == "api" and f.session_id in session_ids
    ]
    return findings, notices


@main.command()
@click.option("--last", "last", default="7d", help="Period to analyze, e.g. 7d.")
@click.option(
    "--db-path",
    type=click.Path(path_type=Path),
    default=None,
    help="Override the SQLite path from ~/.chironrc.",
)
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    default=None,
    help="Override the digest output dir from ~/.chironrc.",
)
@click.option(
    "--api/--no-api",
    "use_api",
    default=True,
    help="API-assisted patterns send stripped session skeletons to claude -p; "
    "--no-api keeps everything local.",
)
def digest(last: str, db_path: Path | None, output_dir: Path | None, use_api: bool) -> None:
    """Generate the weekly digest. The file is the artifact; this prints a pointer."""
    cfg = load_config()
    now = datetime.now()
    since = _parse_since(last)
    assert since is not None  # --last has a default

    conn = db.connect((db_path or cfg.db_path).expanduser())
    sessions = db.load_sessions(conn, since=since)
    commitment = db.latest_commitment(conn)

    def _progress(i: int, total: int, session) -> None:
        click.echo(f"  [{i}/{total}] {session.name[:56]}", err=True)

    api_findings: list = []
    notices: list[str] = []
    if use_api:
        api_findings, notices = _api_findings_cached(conn, sessions, _progress)

    data = build_digest(
        sessions,
        period_start=since,
        period_end=now,
        commitment=commitment,
        api_findings=api_findings,
    )
    if use_api and data.top and data.top.examples:
        # The counterfactual rewrites a real prompt from a session where the top
        # pattern actually occurred — the first example names that session.
        example_name = data.top.examples[0].session_name
        example_session = next((s for s in sessions if s.name == example_name), None)
        if example_session:
            click.echo("  generating golden counterfactual…", err=True)
            data.top.counterfactual = generate_counterfactual(example_session, data.top.pattern)
    paths = write_digest(data, (output_dir or cfg.output_dir).expanduser(), cfg.formats)

    for path in paths:
        click.echo(f"Digest: {path}")
    if data.habit:
        arrow = "improved ✅" if data.habit.improved else "not yet moving"
        click.echo(
            f"Habit check — {data.habit.pattern.title}: "
            f"{data.habit.old_num}/{data.habit.old_den} → "
            f"{data.habit.new_num}/{data.habit.new_den} ({arrow})"
        )
    if data.top:
        click.echo(
            f"Top pattern: {data.top.pattern.title} in "
            f"{data.top.session_count} of {data.top.total_sessions} sessions."
        )
    else:
        click.echo(f"No friction patterns flagged across {data.sessions_analyzed} sessions.")
    click.echo("Pick next habit: chiron commit <pattern>  (options listed in the digest)")
    for notice in notices:
        click.echo(f"note: {notice}")


@main.command()
@click.argument("pattern_slug", metavar="PATTERN")
@click.option("--last", "last", default="7d", help="Period the committed rate is measured over.")
@click.option(
    "--db-path",
    type=click.Path(path_type=Path),
    default=None,
    help="Override the SQLite path from ~/.chironrc.",
)
def commit(pattern_slug: str, last: str, db_path: Path | None) -> None:
    """Commit to one trackable habit; next week's digest leads with how it moved."""
    valid = {p.value: p for p in Pattern.trackable()}
    if pattern_slug not in valid:
        options = "\n  ".join(valid)
        raise click.ClickException(
            f"'{pattern_slug}' is not a trackable pattern. Pick one of:\n  {options}"
        )
    pattern = valid[pattern_slug]

    cfg = load_config()
    now = datetime.now()
    since = _parse_since(last)
    assert since is not None

    conn = db.connect((db_path or cfg.db_path).expanduser())
    sessions = db.load_sessions(conn, since=since)
    if pattern.mode == "api":
        # API-detected pattern: local detectors can't see it, so the baseline
        # must be measured the same way the habit check will measure it.
        findings, notices = _api_findings_cached(
            conn,
            sessions,
            lambda i, t, s: click.echo(f"  [{i}/{t}] {s.name[:56]}", err=True),
        )
        for notice in notices:
            click.echo(f"note: {notice}", err=True)
        hits = {f.session_id for f in findings if f.pattern is pattern}
        num, den = len(hits), len(sessions)
    else:
        num, den = pattern_rate(sessions, pattern)
    db.save_commitment(
        conn,
        Commitment(pattern=pattern, rate_num=num, rate_den=den, period_start=since, period_end=now),
    )
    click.echo(f"Committed to: {pattern.title} — current rate {num}/{den} sessions (last {last}).")
    click.echo("Next week's digest will lead with whether this moved.")


@main.command()
@click.option(
    "--db-path",
    type=click.Path(path_type=Path),
    default=None,
    help="Override the SQLite path from ~/.chironrc.",
)
def trend(db_path: Path | None) -> None:
    """Weekly rate table for the committed habit (PRD §7.6)."""
    cfg = load_config()
    conn = db.connect((db_path or cfg.db_path).expanduser())
    commitment = db.latest_commitment(conn)
    if commitment is None:
        click.echo("No habit committed yet — run `chiron commit <pattern>` after your next digest.")
        return

    rows = weekly_rates(
        db.load_sessions(conn), commitment.pattern, stored_findings=db.load_findings(conn)
    )
    click.echo(f"Trend: {commitment.pattern.title}\n")
    click.echo("| Week | Rate | Sessions |")
    click.echo("|------|------|----------|")
    for label, num, den in rows:
        click.echo(f"| {label} | {num}/{den} | {den} |")
    if commitment.pattern.mode == "api":
        click.echo(
            "\nThis pattern is measured when a digest or baseline runs — weeks that were "
            "never analyzed show 0. Run `chiron digest --last 60d` once to score history."
        )
