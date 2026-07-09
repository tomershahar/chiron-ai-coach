# Spec: Chiron v0.1 — backfill-only MVP

Derived from PRD.md (Draft v0.3). The PRD owns product rationale; this spec owns how v0.1 gets built. Where they conflict, flag it — don't silently pick one.

## Assumptions

Confirmed by owner:
- **Stack:** Python 3.12+, managed with `uv`, installed as a CLI tool.
- **API-assisted evaluator:** shells out to `claude -p` (headless Claude Code) — uses the existing subscription, no API key, no separate billing.

Made by the spec — correct these if wrong:
1. Backfill reads Claude Code history from `<history-root>/<project-dir>/<session-id>.jsonl` (one file per session, one JSON record per line, typed records). Default history root is `~/.claude/projects` — verified on this machine — but it is a config value in `~/.chironrc`, not a hardcoded path; other users may have different setups (e.g. `CLAUDE_CONFIG_DIR`).
2. All Chiron state lives in `~/.chiron/`: `chiron.db` (SQLite) and `digests/`. Config stays at `~/.chironrc` per the PRD.
3. `~/.chironrc` is TOML (cadence, output formats, output dir, history root).
4. The habit commitment is recorded via a `chiron commit <pattern>` command run after reading the digest (the digest's checkbox list tells you the exact command to run). The PRD requires structured pick-one; a subcommand is the smallest mechanism that makes next week's habit check computable.
5. Evaluator calls use `claude -p --output-format json --model haiku` — cheap, and classification on a stripped skeleton doesn't need a bigger model.
6. "Session name" in digests = project dir name + first user prompt truncated to ~60 chars.

## Objective

Prove the PRD's core hypothesis: after reading a weekly digest that names one committed habit and reports whether it improved, does behavior actually change. v0.1 is backfill-only — no hooks, no live capture. Parse existing local history, detect the five friction patterns, generate the §7.3.1 digest in `.md` + `.html`, and support committing to one pattern so the next digest can lead with a habit check.

Single user: the builder. Success for v0.1 the build: first digest generated from real backfilled history within days 1–3, feels accurate against memory of those sessions (PRD §12).

## Tech Stack

- Python 3.12+, `uv` for env/deps, `pyproject.toml`
- Dependencies (keep to these): `click` (CLI), `jinja2` (digest templating). Stdlib for everything else: `sqlite3`, `json`, `re`, `subprocess`, `datetime`.
- Dev deps: `pytest`, `ruff`
- External runtime dependency: `claude` CLI on PATH (API-assisted mode only; its absence degrades to local-only with a notice, never a crash — PRD principle 5, fail silent not loud)

## Commands

Development:
```
uv sync                    # install deps
uv run pytest              # run tests
uv run ruff check --fix .  # lint
uv run ruff format .       # format
uv run chiron <cmd>        # run CLI from source
uv tool install -e .       # install `chiron` globally (editable)
```

CLI surface (complete for v0.1 — nothing else, per PRD §4/§9):
```
chiron backfill [--since 30d]        # parse ~/.claude/projects history into SQLite
chiron digest --last 7d              # generate digest .md + .html, print paths + 3-line summary
chiron commit <pattern>              # record habit commitment (one of the 4 trackable pattern slugs)
chiron trend                         # markdown table: tracked pattern's rate per week
```

## Project Structure

```
pyproject.toml
SPEC.md / PRD.md
src/chiron/
  cli.py            # click entrypoint, the 4 subcommands
  backfill.py       # JSONL session parser → sessions/turns in SQLite
  skeleton.py       # pre-processing: strip heavy payloads → conversational skeleton
  detect_local.py   # weak validation + correction loop (zero API)
  detect_api.py     # missing success criteria, late constraints, premature implementation via `claude -p`
  digest.py         # assemble digest data (habit check first, then top pattern)
  render.py         # jinja2 → .md and self-contained .html
  db.py             # SQLite schema + access
  config.py         # ~/.chironrc load/defaults
  heuristics.py     # ALL tunable constants/lists in one place (see Detection Heuristics)
  templates/        # digest.md.j2, digest.html.j2
tests/
  fixtures/         # small sanitized .jsonl session transcripts
  test_*.py         # one per module
```

## Digest Format (decided 2026-07-09, supersedes the PRD §7.3.1 rendering)

The digest follows Situation-Behavior-Impact, written as coaching, not a report. Rules
that must not drift back (owner-set):

1. **Headline is a plain sentence a person would say out loud** ("You keep discovering
   constraints after the fact."), never metric-first. Period/session-count is a small
   subtitle line under the title.
2. **Every example is retold as a 1–2 sentence story** addressed to "you" — never a
   quoted transcript line with a turn number. Applies to both the API evaluator prompt
   and the local detectors' evidence strings.
3. **The counterfactual is one short original ask + ONE added sentence** (`Counterfactual`
   dataclass, hard length caps). If the real fix needs more than one sentence, the
   pattern needs splitting — never lengthen the example.
4. **The habit picker names the current front-runner and why** (most frequent trackable
   pattern this period); the recommended option renders first with "— the one above".
5. **No implementation detail in user-facing copy** — no local/API mode tags, model
   names, or pipeline terms. NOTE: this deliberately supersedes PRD §11's "visible which
   mode produced which finding" for digest copy; `Finding.mode` stays in the data model
   and mode notes stay in CLI stderr output. PRD §11 should be amended at next revision.

## Detection Heuristics (decided)

Process rule for everything in this section: every threshold, keyword list, and tool-name list is a **named, editable constant in `heuristics.py`** — never logic buried inside a detector. These get tuned against real JSONL during days 1–3; tuning means editing a constant and re-running, not re-litigating design.

**Skeleton strip — maximally aggressive, asymmetric.** The design rule is asymmetry, not a uniform "aggressiveness" knob: the three API-assisted patterns judge what the human asked for and when, so user turns stay verbatim; everything else strips hard. Explicit schema per turn:

```
{turn, speaker,
 prompt_text            # user turns: verbatim
 tool_calls: [{name, one_line_summary, success|fail}],
 claude_response_summary # fixed short form, never full text}
```

Tool output, file contents, test logs, stdout → one-line summary + success/fail, nothing else. The strip level is a versioned named constant (`SKELETON_V1`, …) so tuning compares named versions against the same transcripts. Loosen only with evidence that a pattern's accuracy needs it.

**Correction loop.** v0.1: ≥ `CORRECTION_THRESHOLD` (start: 2) keyword hits within the same session — matches the session-level unit and is trivial to implement. Known weakness, first thing to tighten on real data: two scattered corrections in a long session are noise; two in a row on the same stated task are the signal. Same-task scoping is the planned v-next of this detector, not v0.1.

**Weak validation.** Three rules before this counts as trustworthy:
- Validation commands match a real test-runner list (`TEST_RUNNERS`: `pytest`, `jest`, `go test`, `cargo test`, `npm test`, `make test`, …) — exact command matching, not substring "test" (which false-positives on `latest.py`, `test_value`).
- A file-read counts as validation only if it is **not** immediately followed by another edit to the same file. Read-then-edit is mid-iteration; a read that ends the sequence is the "I checked and I'm done" signal.
- Auto-formatter hooks (Prettier, gofmt, ruff format) never count as validation — mechanical, not confirmation. Excluded via `FORMATTER_TOOLS` list.

## Code Style

```python
def detect_correction_loop(turns: list[Turn]) -> Finding | None:
    """Regex scan of user turns for correction keywords (PRD §7.2, local-only)."""
    hits = [t for t in turns if t.role == "user" and CORRECTION_RE.search(t.text)]
    if len(hits) < CORRECTION_THRESHOLD:
        return None
    return Finding(pattern=Pattern.CORRECTION_LOOP, sessions=[], examples=hits[:3])
```

- Type hints everywhere; dataclasses for records (`Session`, `Turn`, `Finding`).
- Pattern names are a single enum with stable slugs (`weak-validation`, `correction-loop`, `missing-success-criteria`, `late-constraints`, `premature-implementation`) — these slugs are the contract between detection, digest, `commit`, and `trend`.
- Detectors are pure functions over parsed sessions; all I/O (DB, `claude` subprocess, files) stays at the edges (`cli.py`, `db.py`, `detect_api.py`).
- Every finding carries which mode produced it: `local` or `api` (PRD §11 — user must see which is which).
- `ruff format` defaults; no comments that restate code.

## Testing Strategy

- `pytest`, tests in `tests/`, fixture-driven: small sanitized `.jsonl` transcripts committed to the repo exercising the parser and both local detectors end-to-end.
- Golden-file test for the markdown digest render (fixed input → exact expected `.md`).
- `detect_api.py` tested with the `claude` subprocess mocked (canned JSON responses); prompt-quality tuning happens by hand against real history, not in CI.
- Skeleton stripper gets explicit tests: file dumps and long tool output removed, user prompts / tool intents / success-fail preserved.
- No coverage gate — this is a 3-day MVP; the bar is "parser, detectors, and render are regression-protected."

## Boundaries

**Always:**
- Run `uv run pytest` and `ruff check` before any commit.
- Open history files read-only; Chiron never writes anywhere under `~/.claude/`.
- Strip payloads locally before anything is passed to `claude -p` — raw transcripts never leave the parser (PRD §7.2/§10).
- Tag every digest finding with its detection mode (`local`/`api`).
- Degrade, don't crash: missing `claude` CLI, malformed JSONL lines, empty history → skip with a short notice (PRD principle 5).
- Mark premature-implementation findings as experimental/lower-confidence in the digest (PRD §7.2).

**Ask first:**
- Adding any dependency beyond click/jinja2/pytest/ruff.
- Changing the SQLite schema after first real backfill (data exists at that point).
- Changing the skeleton *schema* (adding/removing fields, e.g. including more of Claude's response text). Tuning the named constants in `heuristics.py` against real data does NOT need approval — that's the point of putting them there; just note which constant changed and why.
- Anything that expands the CLI surface beyond the four commands.

**Never:**
- Model or network calls anywhere except `detect_api.py`'s `claude -p` path.
- Hooks, live capture, style presets, cadence beyond weekly, team/shared features — all explicitly out of scope for v0.1 (PRD §4/§9).
- Send raw transcripts or file contents to any external process.
- Free-text habit commitments — `chiron commit` accepts only the four trackable pattern slugs (premature-implementation is detected/reported but not committable, per §7.3.1's pick list).

## Success Criteria

v0.1 is done when, on this machine against real history:
1. `chiron backfill` ingests the existing `~/.claude/projects` history into SQLite without error (malformed lines skipped, counted, reported).
2. `chiron digest --last 7d` produces `digest-<date>.md` and a self-contained `.html` matching the PRD §7.3.1 template, terminal prints exactly the two file paths + a 3-line summary.
3. Both local detectors produce findings on real sessions; API-assisted findings appear when `claude` is available and are visibly tagged; with no committed habit the digest simply omits the habit-check section.
4. `chiron commit late-constraints` then a fresh digest → habit check section appears first with a rate comparison.
5. `chiron trend` renders a weekly rate table for the committed pattern.
6. `uv run pytest` passes; fixtures cover parser, both local detectors, skeleton stripper, and md render.

## Open Questions

None blocking. The three former open items (skeleton strip, correction-loop threshold, weak-validation rules) are now decided in Detection Heuristics; what remains for days 1–3 is tuning their named constants against real transcripts, which is build work, not spec work.
