# Implementation Plan: Chiron v0.1 (backfill-only MVP)

Source of truth: SPEC.md (approved). This plan turns it into small loops sized for token limits: every task is one self-contained cycle, committed at the end, so an interruption never loses more than one task. `tasks/todo.md` is the running status file — update it at the end of every task (per-task status + one-line note), so any session can resume cleanly.

## The per-task loop (applies to every task)

1. Write failing tests for the task's acceptance criteria
2. Implement until tests pass
3. `uv run pytest && uv run ruff check .`
4. Code review the task's diff (`/code-review` at low/medium effort — keep it cheap); fix findings
5. Commit with a message referencing the task ID; tick it in `tasks/todo.md`
6. Stop. Next task is a fresh loop.

Never start a task you can't finish in one loop — split it first.

## Dependency graph

```
T1 scaffold
 └─ T2 models + heuristics.py
     ├─ T3 db.py (SQLite)
     │   └─ T5 backfill parser ── T6 CLI backfill + config  ← needs T4 fixtures
     │        ├─ T7/T8 local detectors
     │        │    └─ T9 digest assembler ─ T10 md render + CLI digest
     │        │         ├─ T11 commit cmd ─ T12 habit check ─ T13 trend
     │        │         └─ T16 api findings in digest ─ T17 html render
     │        └─ T14 skeleton stripper ─ T15 detect_api (claude -p)
     └─ T4 fixtures (sanitized real JSONL — owner eyeballs before commit)
```

## Architecture decisions (delta beyond SPEC.md)

- Dataclasses (`Session`, `Turn`, `Finding`, `Pattern` enum) live in `src/chiron/models.py` (small addition to the spec's module list; everything imports from it).
- Committed habit stores the pattern slug **and** the measured rate at commit time (numerator/denominator + period), so next week's habit check is a stored-vs-fresh comparison, not a recomputation of the past.
- Phase 2 ends at a real, readable `.md` digest from real history (local detectors only) — the earliest possible signal on the PRD's core hypothesis. API-assisted detection and HTML come after, not before.

## Phases and checkpoints

- **Phase 0 — Scaffold:** T1
- **Phase 1 — Data foundation:** T2, T3, T4, T5, T6
  - **Checkpoint A:** `chiron backfill` ingests this machine's real history; row counts look sane; malformed lines skipped + counted.
- **Phase 2 — First digest (vertical slice, local-only):** T7, T8, T9, T10
  - **Checkpoint B (owner):** read the real digest — does it feel accurate against memory? (PRD §12 first bullet). Tune `heuristics.py` constants here if it doesn't.
- **Phase 3 — Habit loop:** T11, T12, T13
- **Phase 4 — API-assisted + HTML:** T14, T15, T16, T17
- **Phase 5 — Hardening + handoff:** T18
  - **Checkpoint C (owner UAT):** all six SPEC success criteria pass on real history; owner runs the weekly loop on himself.

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Token limit hits mid-task | Med | Small tasks, commit per task, todo.md always current — resume = read todo.md + last commit |
| Local detectors false-positive on real history | High (kills digest credibility) | Checkpoint B is an explicit owner read; constants in heuristics.py tuned there |
| `claude -p` output shape drifts / call fails | Med | detect_api fully mocked in tests; runtime degrades to local-only with notice |
| Fixture transcripts leak something private | Med | T4 is sanitize + owner eyeball before first commit of fixtures |
| Real JSONL has record types the parser doesn't expect | Med | Parser skips unknown types by design; T5 tested against real-derived fixtures, T6 verified on full history |

## Parallelization

Designed for sequential solo loops (token budget). If ever parallelized: T7/T8 are independent of each other; T14–T15 are independent of T11–T13. Everything else is a chain.
