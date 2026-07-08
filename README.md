# Chiron — a private AI usage coach

Chiron reads your **local** Claude Code history, finds recurring friction patterns across
sessions, and produces a weekly digest built around one question: *did the one habit you
committed to last week actually improve?*

Private by default: everything lives in local SQLite. The only thing that can leave your
machine is a stripped conversational skeleton sent to `claude -p` for the three
API-assisted patterns — and `--no-api` turns even that off.

See `PRD.md` for the product rationale and `SPEC.md` for the build contract.

## Install

```bash
uv tool install -e .     # installs the `chiron` command (editable)
```

## The weekly loop

```bash
chiron backfill          # 1. parse existing ~/.claude/projects history (read-only)
chiron digest --last 7d  # 2. generate the digest (.md + .html) — read the file
chiron commit <pattern>  # 3. pick ONE habit from the digest's list to track
chiron trend             # 4. anytime: weekly rate table for the tracked habit
```

The digest terminal output is just a pointer — the `.md`/`.html` file in
`~/.chiron/digests/` is the artifact.

## Patterns detected

| Pattern | Mode | Notes |
|---|---|---|
| Weak validation | local, zero API | session modified files, ended with no test run / confirming read |
| Correction loop | local, zero API | ≥2 correcting turns in one session |
| Missing success criteria | API-assisted | asked for work without saying what "good" looks like |
| Late constraints | API-assisted | a constraint that mattered arrived only after the first attempt |
| Premature implementation | API-assisted, **experimental** | lower confidence; don't over-trust it |

API-assisted findings are visibly tagged in the digest. The evaluator receives only a
skeleton: your prompts verbatim, tool calls as one-line summaries with success/fail,
assistant output hard-capped — never file contents, diffs, or logs.

## Config (optional)

`~/.chironrc` (TOML), everything has defaults:

```toml
history_root = "~/.claude/projects"
db_path      = "~/.chiron/chiron.db"
output_dir   = "~/.chiron/digests"
formats      = ["md", "html"]
```

## Tuning

All detection thresholds and keyword lists live in `src/chiron/heuristics.py` as named
constants — tune them against your own history, not in your head.

## Development

```bash
export UV_PROJECT_ENVIRONMENT=~/.venvs/chiron  # see pyproject.toml note re: iCloud + .pth
uv sync && uv run pytest
```
