# Chiron v0.1 — UAT Test Plan

Owner-run acceptance testing. Work top to bottom; each test says what to run, what you
should see, and what counts as **FAIL**. Record ✅/❌ + a note per test. The design rule
being tested throughout: **fail silent, not loud** — a traceback anywhere is always a FAIL,
even if the feature "worked".

Reference: SPEC.md success criteria (6 items), PRD §12 hard threshold.

---

## 0. Setup sanity

| # | Run | Expect |
|---|-----|--------|
| 0.1 | `which chiron` | `~/.local/bin/chiron` |
| 0.2 | `chiron --version` | `chiron, version 0.1.0` |
| 0.3 | `chiron --help` | exactly 4 commands: backfill, digest, commit, trend |

## 1. Happy path — the weekly loop

Do these in order; this is the product.

**1.1 Backfill real history**
```bash
chiron backfill
```
- Expect: `Backfilled N sessions (M turns), skipped K unparseable lines.` N should roughly
  match your sense of how many *real* (non-subagent) sessions you've had. K should be 0 or tiny.
- FAIL if: traceback; N wildly off (e.g. counts 40+ when you've had ~10 real sessions —
  would mean subagent sidechains leaked in).

**1.2 Generate the digest**
```bash
chiron digest --last 60d
```
- Expect: two file paths (`.md` and `.html`) + a ≤3-line summary. Terminal shows **no**
  digest body — the file is the artifact.
- Open the `.md`: sections match the SPEC §7.3.1 template; every finding says whether it
  was detected **locally** or **via API**; premature-implementation (if present) carries
  the ⚠️ experimental warning.
- Open the `.html` in a browser **with Wi-Fi off**: renders fully (it must be
  self-contained — no external fonts/scripts).
- FAIL if: only one file; terminal dumps the whole digest; a finding has no mode tag;
  HTML needs network.

**1.3 The accuracy read (the real test)**
Read the digest against your own memory of those sessions.
- Do the flagged examples correspond to sessions where that friction actually happened?
- Is the golden counterfactual something you'd actually have written? (PRD flags this as
  a risk: a confident-but-wrong rewrite is worse than none.)
- Record: accurate / partly / off — this feeds PRD §12 directly.

**1.4 Commit a habit**
```bash
chiron commit late-constraints   # or whichever the digest suggests
```
- Expect: `Committed to: … — current rate X/Y sessions (last 7d).`

**1.5 Digest again — habit check must lead**
```bash
chiron digest --last 7d
```
- Expect: digest now **opens** with "Last week's habit" showing stored rate → fresh rate,
  a good example, and (if slipping) a slipping example. Habit section comes *before* the
  top-pattern section.

**1.6 Trend**
```bash
chiron trend
```
- Expect: a markdown table, one row per ISO week, rates for your committed pattern only.

## 2. Unhappy paths — input errors

| # | Run | Expect (no tracebacks anywhere) |
|---|-----|--------|
| 2.1 | `chiron commit banana` | error listing the 4 valid slugs; exit code ≠ 0 |
| 2.2 | `chiron commit premature-implementation` | rejected — it's detectable but not committable (experimental) |
| 2.3 | `chiron digest --last banana` | clean usage error mentioning the `7d` form |
| 2.4 | `chiron digest --last 0d` | runs; 0 sessions; calm "No friction patterns flagged across 0 sessions" |
| 2.5 | `chiron backfill --history-root /nope` | `No session history found at /nope — nothing to backfill.` exit 0 |
| 2.6 | `chiron trend` on a fresh db: `chiron trend --db-path /tmp/uat-fresh.db` | "No habit committed yet — run `chiron commit <pattern>` …" |

## 3. Unhappy paths — environment degradation

**3.1 claude CLI missing (API-assisted mode degrades, never crashes)**
```bash
PATH=/usr/bin:/bin chiron digest --last 60d --db-path ~/.chiron/chiron.db
```
- Expect: digest still generated from the two local patterns; a `note: 'claude' CLI not
  found — API-assisted patterns skipped.` line; no traceback.

**3.2 Explicit local-only mode**
```bash
chiron digest --last 60d --no-api
```
- Expect: works, fast (no model calls at all), no API-tagged findings in the file.

**3.3 Malformed config**
```bash
echo "this is [not toml" > ~/.chironrc
chiron digest --last 7d
rm ~/.chironrc
```
- Expect: silently falls back to defaults; digest generates normally.

**3.4 Re-run safety (idempotency)**
```bash
chiron backfill && chiron backfill
```
- Expect: same session count both times; no duplicates in later digests.

**3.5 Same-day digest overwrite**
Run `chiron digest` twice in one day → same filename, file replaced, not duplicated.
Known v0.1 behavior — confirm it doesn't corrupt the file.

## 4. Privacy verification (worth doing once, carefully)

**4.1 Inspect exactly what would be sent to the API.** This prints the skeleton for your
biggest session — confirm there are **no file contents, diffs, or logs** in it, only your
prompts + one-line tool summaries:
```bash
~/.venvs/chiron/bin/python -c "
from pathlib import Path; import json
from chiron import db
from chiron.skeleton import build_skeleton
conn = db.connect(Path.home()/'.chiron/chiron.db')
s = max(db.load_sessions(conn), key=lambda x: len(x.turns))
print(json.dumps(build_skeleton(s), indent=1)[:4000])"
```
- FAIL if: you see file dumps, terminal output, code blocks from tool results, or
  anything from `thinking` blocks.

**4.2 Nothing writes into `~/.claude/`.**
```bash
find ~/.claude -newer ~/.chiron/chiron.db -name "*.jsonl" | wc -l   # sessions Claude wrote since backfill are fine;
ls ~/.claude/projects | head                                         # just confirm no chiron-* files appear anywhere
```
- Expect: no Chiron-created files under `~/.claude/`.

**4.3 Data is inspectable/deletable** (PRD user story): open `~/.chiron/chiron.db` with
any SQLite browser; `rm -rf ~/.chiron` fully resets the tool.

## 5. Detector spot-checks (catch over/under-firing)

- 5.1 Pick one session you *know* ended without running tests → is it flagged weak-validation?
- 5.2 Pick one session where you *know* you corrected Claude twice+ → flagged correction-loop?
- 5.3 Pick one clean session → confirm it is NOT flagged.
- If any miss: note which, don't fix mid-UAT — thresholds live in `src/chiron/heuristics.py`
  and get tuned after, with evidence.

## 6. Verdict

- [ ] All §1 happy-path steps pass
- [ ] No traceback anywhere in §2–§3
- [ ] §4 privacy checks pass
- [ ] Accuracy read (§1.3): digest feels accurate against memory
- Notes / misses:

Remember the PRD §12 bar for the coming weeks: 4 weekly digests → ≥3 read, ≥2 feel
accurate, ≥1 committed habit shows a visible decline. Miss = stop signal, not
feature-adding signal.
