"""Chiron CLI entrypoint. The complete v0.1 surface: backfill, digest, commit, trend."""

import re
from datetime import datetime, timedelta
from pathlib import Path

import click

from chiron import __version__, db
from chiron.backfill import parse_history
from chiron.config import load_config
from chiron.digest import build_digest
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
def digest(last: str, db_path: Path | None, output_dir: Path | None) -> None:
    """Generate the weekly digest. The file is the artifact; this prints a pointer."""
    cfg = load_config()
    now = datetime.now()
    since = _parse_since(last)
    assert since is not None  # --last has a default

    conn = db.connect((db_path or cfg.db_path).expanduser())
    sessions = db.load_sessions(conn, since=since)
    commitment = db.latest_commitment(conn)

    data = build_digest(sessions, period_start=since, period_end=now, commitment=commitment)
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
