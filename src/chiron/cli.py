"""Chiron CLI entrypoint. The complete v0.1 surface: backfill, digest, commit, trend."""

import click

from chiron import __version__


@click.group()
@click.version_option(__version__, prog_name="chiron")
def main() -> None:
    """Chiron: private AI usage coach for Claude Code sessions."""
