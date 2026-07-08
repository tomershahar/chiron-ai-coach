"""Chiron CLI entrypoint. The complete v0.1 surface: backfill, digest, commit, trend."""

import re
from datetime import datetime, timedelta
from pathlib import Path

import click

from chiron import __version__, db
from chiron.backfill import parse_history
from chiron.config import load_config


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
