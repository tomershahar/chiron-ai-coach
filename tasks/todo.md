# Chiron v0.1 — Task List & Running Status

Rule: one task = one loop (tests → build → verify → code review → fix → commit). Update this file at the end of every task. On resume: read this file + `git log --oneline -5`.

**Status:** v0.1 COMPLETE — all phases (T1–T18) done, Checkpoint C owner UAT passed 2026-07-11. Backlog item 1 (persist API findings, trend reads stored findings) also done post-UAT-prep. Now in the PRD §12 measurement window: run the weekly loop for 4 weeks; ≥3 digests read, ≥2 feel accurate, ≥1 committed habit visibly declines. Miss = stop signal, not feature-adding signal. Remaining backlog items are evidence-gated (see Backlog below).
**Known env issue (RESOLVED):** iCloud file provider sets UF_HIDDEN on freshly written `site-packages/*.pth` under ~/Documents; CPython skips hidden .pth → editable install breaks after every `uv sync`. **Fix in use: `export UV_PROJECT_ENVIRONMENT=~/.venvs/chiron`** (venv outside the synced tree — confirmed unaffected). Tests also immune via conftest.py; `uv tool install` unaffected. Verification commands must use `set -o pipefail` (a tail-masked pytest failure let T5 commit early — code was fine, env wasn't).

---

## Phase 0 — Scaffold

- [x] **T1: Project scaffold** (S) ✓ 2026-07-08
  - Do: `git init`; `pyproject.toml` (uv, click, jinja2; dev: pytest, ruff); `src/chiron/` package with empty modules per SPEC structure; `chiron --version` works; `.gitignore` (incl. `~/.chiron` never applies, but `*.db`, `__pycache__`, `.venv`).
  - Accept: `uv run chiron --version` prints version; `uv run pytest` runs (0 tests OK); ruff clean.
  - Verify: run both commands. Commit: includes SPEC.md, PRD.md, tasks/.

## Phase 1 — Data foundation

- [x] **T2: models.py + heuristics.py** (S) ✓ 2026-07-08
  - Do: `Pattern` enum with the 5 stable slugs; `Session`, `Turn`, `Finding` (with `mode: local|api`) dataclasses; all named constants (`CORRECTION_THRESHOLD=2`, `CORRECTION_RE`, `TEST_RUNNERS`, `FORMATTER_TOOLS`, `SKELETON_V1`).
  - Accept: slugs match SPEC exactly; constants importable, no logic in heuristics.py.
  - Verify: pytest (slug contract test).
- [x] **T3: db.py — SQLite schema + access** (S) ✓ 2026-07-08
  - Do: tables `sessions`, `turns`, `findings`, `commitments`; create-if-missing; insert/query helpers; db path from config default `~/.chiron/chiron.db`.
  - Accept: round-trip insert+query per table against tmp db.
  - Verify: pytest with tmp_path db.
- [x] **T4: Test fixtures** (S) ✓ 2026-07-08 — deviation: fully synthetic content on real record structure, so no privacy gate needed
  - Do: extract 2–3 small real sessions from `~/.claude/projects`, sanitize (redact paths/content), save under `tests/fixtures/`; include one file with malformed lines + unknown record types.
  - Accept: fixtures parse as JSONL; contain user turns, tool calls, a test-run, a correction phrase.
  - Verify: **owner eyeballs fixtures for private content before commit.** ⚠️ gate
- [x] **T5: backfill.py parser** (M) ✓ 2026-07-08
  - Do: JSONL → `Session`/`Turn`; extract user prompts, tool calls (name, success/fail), assistant messages, timestamps; skip+count malformed/unknown records.
  - Accept: fixtures parse to expected sessions/turns; malformed fixture → skipped count > 0, no crash.
  - Verify: pytest against T4 fixtures.
- [x] **T6: config.py + `chiron backfill` CLI** (S) ✓ 2026-07-08 — sidechain files excluded (37 of 48!)
  - Do: `~/.chironrc` TOML load with defaults (`history_root=~/.claude/projects`, output dir, formats); wire parser → db; `--since` filter; summary line (sessions, turns, skipped).
  - Accept: command runs end-to-end on fixtures dir via `history_root` override.
  - Verify: pytest + **run on real history on this machine**.

### ✅ Checkpoint A: real backfill ingests full local history, sane counts. Commit tag-worthy.

## Phase 2 — First digest (local-only vertical slice)

- [x] **T7: detect_local — correction loop** (S) ✓ 2026-07-08 — tuned on real data same day
  - Accept: ≥`CORRECTION_THRESHOLD` keyword hits in one session → Finding(mode=local) with up to 3 examples; below threshold → None.
  - Verify: pytest.
- [x] **T8: detect_local — weak validation** (S) ✓ 2026-07-08
  - Accept: exact-command match vs `TEST_RUNNERS` (no substring "test"); file-read counts only if not followed by edit to same file; `FORMATTER_TOOLS` never count; session with no validation signal → Finding.
  - Verify: pytest incl. `latest.py` false-positive case.
- [x] **T9: digest.py assembler** (M) ✓ 2026-07-08
  - Do: select sessions in period; run detectors; pick top pattern by session count; pick 2–3 examples; golden counterfactual placeholder text (real generation is T16, needs claude); structured commitment list (4 trackable slugs).
  - Accept: given fixture db → DigestData object matching §7.3.1 fields, no habit-check section when nothing committed.
  - Verify: pytest.
- [x] **T10: render.py md + `chiron digest` CLI** (M) ✓ 2026-07-08 — golden-tested
  - Do: `digest.md.j2` per §7.3.1; write `~/.chiron/digests/digest-<date>.md`; terminal prints path + 3-line summary only.
  - Accept: golden-file test (fixed DigestData → exact md); CLI prints path + 3 lines, nothing more.
  - Verify: pytest + **generate a real digest from real history**.

### ✅ Checkpoint B (owner): read the real digest. Accurate against memory? Tune heuristics.py constants here.

## Phase 3 — Habit loop

- [x] **T11: `chiron commit <pattern>`** (S) ✓ 2026-07-08
  - Accept: accepts only 4 trackable slugs (not premature-implementation); stores slug + measured rate (x/y sessions) + period; bad slug → helpful error listing valid ones.
  - Verify: pytest.
- [x] **T12: habit check in digest** (S) ✓ 2026-07-08 — good example prefers real-work sessions
  - Accept: with a stored commitment, digest leads with habit-check section: stored rate vs fresh rate, one good example, one still-slipping example; golden test updated.
  - Verify: pytest + real run after a real `chiron commit`.
- [x] **T13: `chiron trend`** (S) ✓ 2026-07-08
  - Accept: markdown table, one row per week, rate of committed pattern; empty state = short notice.
  - Verify: pytest.

## Phase 4 — API-assisted + HTML

- [x] **T14: skeleton.py stripper** (M)
  - Accept: SKELETON_V1 schema exactly (user turns verbatim; tool calls → name + one-line + success/fail; assistant → fixed short summary); file dumps/logs/stdout provably absent from output.
  - Verify: pytest with a heavy-payload fixture.
- [x] **T15: detect_api.py** (M)
  - Do: build prompt from skeleton, call `claude -p --output-format json --model haiku` via subprocess, parse findings for the 3 semantic patterns; missing CLI or bad JSON → skip with notice (never crash).
  - Accept: mocked-subprocess tests for happy path, malformed response, missing binary.
  - Verify: pytest (mocked) + one real smoke call on one session.
- [x] **T16: API findings into digest** (S)
  - Accept: findings tagged `api` visibly in output; premature-implementation marked experimental; golden counterfactual generated from session context via the same claude path; local-only mode still works with a notice.
  - Verify: pytest + real digest with API mode on.
- [x] **T17: HTML render** (S)
  - Accept: self-contained `.html` (inline CSS, no external assets) from same DigestData; CLI prints both paths + 3-line summary.
  - Verify: pytest + open the real file.

## Phase 5 — Hardening + handoff

- [x] **T18: fail-silent pass + README + UAT prep** (M)
  - Do: sweep edge cases (empty history, missing `~/.chironrc`, missing claude, empty period); README quickstart (install, backfill, weekly loop); verify all 6 SPEC success criteria on real history.
  - Accept: all SPEC success criteria demonstrably pass; no traceback reachable by any missing-dependency path.
  - Verify: pytest + scripted end-to-end run on real history.

### ✅ Checkpoint C: owner UAT — run the weekly loop for real (PRD §12 thresholds start counting here).

## Backlog (post-v0.1, evidence-driven)

- ~~**`chiron trend` shows zeros for API patterns**~~ — DONE (bf584c5): findings persisted at digest time, trend/habit-check read stored API findings.
- **Late-constraints detector can't distinguish** "knew it, said it late" from "learned it by seeing v1" (design iteration). Collect real examples before changing the evaluator prompt.
- **3 oversized sessions (200+ turns) fail API evaluation** — consider capping skeleton turns (strip-aggressiveness open question, now with data).
