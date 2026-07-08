# PRD: Chiron — a private AI usage coach

**Status:** Draft v0.3
**Owner:** Tomer Shahar
**Scope of this draft:** Personal MVP, built and dogfooded solo before any decision to productize

---

## Revision Notes

**v0.1 → v0.2:** moved from prompt-level grading to session-level friction detection, cut model calls out of the live hook path entirely, re-staged the MVP to backfill-first, cut auto-adaptive learning in favor of user-chosen style, decided the rewrite-vs-pattern-only question, resolved config to a dotfile.

**v0.2 → v0.3, adopted:**
- **Token/context window trap (the most important catch this round).** v0.2 never specified what actually gets sent to the async evaluator. Real Claude Code sessions carry full file contents and long tool outputs; sending raw transcripts would burn context, cost, and produce worse judgments as the model gets lost in irrelevant payload. Fixed: a local pre-processing step strips heavy payloads before anything reaches an API call, sending only the conversational skeleton (user prompt → tool call intent → success/fail → next user prompt).
- **Habit commitment must be a structured choice, not free text.** If the "what will you try next week" answer is open text, there's no way to programmatically check whether that specific pattern's rate declined. Fixed: the commitment is a pick from the patterns flagged in that digest, not a sentence you type.
- **Split the 5 patterns by detection method.** Weak validation and correction loop are detectable from local heuristics alone (tool-call presence, keyword/regex scan), zero API calls needed. Missing success criteria, late constraints, and premature implementation need semantic judgment and require API-assisted mode. This makes the local-only vs. API-assisted privacy split in §11 concrete instead of hand-wavy.
- **Premature implementation marked experimental/lower-confidence.** It's the softest of the five, Claude Code often implements because it was asked to; "before the plan was settled" is a judgment call. Kept, but flagged, not treated as equally reliable as the other four.
- **HTML decided, not deferred.** Reversing the v0.2 pushback: generating a static HTML rendering from the same digest data is genuinely low effort, and the whole point of the MVP is testing whether the digest gets read, so it should be as easy to read as possible from day one. Build both `.md` and `.html` in v0.1.
- **Terminal becomes a thin pointer, not a reading surface.** It prints the digest file path(s) and a 3-line summary. The file is the artifact.
- **Removed the unverified "sub-millisecond" performance claim.** Replaced with a behavioral requirement (no model calls, no network calls, no analysis in the hook) rather than a specific number nobody's measured yet.
- **Style presets cut from v0.1 entirely.** One hardcoded tone (direct, not harsh). Presets come after reading several real digests, not before.
- **Gemini CLI wording tightened:** ended service for free, individual, and Google AI Pro/Ultra users on June 18, 2026; enterprise licenses are unaffected. Previous wording overstated it as a blanket sunset.
- **Added a hard success threshold** and a concrete digest template (§7.3.1), both previously missing.

**v0.2 → v0.3, pushed back on:**
- **The proposed pivot to a full habit-training product** (`chiron start`, `chiron focus`, `chiron check`, `chiron review --week` as separate commands, choose-a-habit-first instead of digest-first). The underlying concern is real and actually understated: Anthropic's own `/insights` already explicitly covers "project areas, interaction patterns, and friction points," so "we also detect friction" was never going to be the differentiator, that risk is worse than the review even stated it. But the fix doesn't require a new product shape. §7.4 already had a habit-commitment step; the fix is making it structured and making the digest lead with "how did last week's committed habit do" before the general summary, not standing up four new commands and an interactive onboarding flow. That's real added complexity at exactly the point where the last two rounds were about removing complexity, for a test that's supposed to take three days. Adopted the insight, not the command surface.

---

## 1. Summary

**The core bet:** people don't get better at working with AI agents by consuming more generic training content. They improve when they can see where their own real sessions created avoidable friction, and are asked to deliberately track and improve one specific habit at a time, not just shown everything interesting about their usage.

Chiron reads your local Claude Code history, finds recurring friction patterns across sessions, and produces a weekly digest that leads with whatever habit you committed to the week before: did it actually improve. The goal isn't a usage report, `/insights` already does that. The goal is a private, repeating loop: notice a pattern, commit to one change, find out next week whether it stuck.

> **The one thing this MVP needs to prove:** after reading a digest that names one specific habit and reports whether it improved, do you actually change that behavior? Everything else in this document serves that question.

## 2. Problem Statement

- AI adoption failure is well documented and it's a behavior problem, not an access problem: most orgs have the tools, most people don't use them well, and one-time training doesn't stick.
- Existing solutions cluster into buckets that all miss the same thing:
  - **Courses / LMS content:** abundant, often free, but completion doesn't mean behavior change.
  - **One-shot prompt scorers:** score a single message, no memory, no trend, the Clippy failure mode.
  - **Org/team tools:** built for a company to roll out to many people, not for one person privately.
  - **Anthropic's own `/insights`:** already generates a report covering "project areas, interaction patterns, and friction points." This matters more than it first looks: it means "detects friction" cannot be Chiron's differentiator, `/insights` already claims that ground. The actual gap is narrower and sharper: nothing tracks one named habit's rate over time and tells you whether a specific committed change actually stuck.
- Nobody occupies: personal, private, cadence-controlled, and built around tracking one committed behavior change over time rather than reporting everything at once.

## 3. Goals

- Build a working feedback loop that:
  1. Detects recurring friction in real Claude Code sessions, session-level, not prompt-level.
  2. Asks you to commit to one specific, trackable habit at a time.
  3. Reports, the following week, whether that specific habit's rate actually moved.
- Validate, on the builder's own usage first, whether being shown "here's whether your committed change stuck" measurably changes behavior in a way a generic digest would not.

## 4. Non-Goals (v1)

- Not a team, company, or shared-channel tool. Single user only.
- Not a rubric-scoring product. No "score out of 100."
- Live mode is explicitly excluded, not just off by default.
- Not cross-tool in v1. Claude Code only.
- Not an adaptive-learning system. No algorithm infers preferred style from sparse personal data.
- Not a habit-selection product with its own onboarding flow. One digest command; the habit focus lives inside the digest, not a separate `start`/`focus` interaction.
- Not a business yet.

## 5. Target User & Job to Be Done

**User (v1):** the builder, solo, using Claude Code daily for real work.

**Job to be done:** "Tell me the one thing I keep doing that creates friction, let me commit to fixing it, and tell me next week whether I actually did."

## 6. Product Principles

1. **Private by default.** Data stays local (SQLite) unless explicitly opted into sync.
2. **User controls cadence.** Weekly only for v1.
3. **The file is the artifact, not the terminal.** Terminal output is a pointer (file path plus a 3-line summary); the `.md`/`.html` digest is what actually gets read.
4. **Trend over score, and one habit over ten tips.** Every digest names exactly one thing to check on and one thing to try next.
5. **Fail silent, not loud.**
6. **Be honest about what "learning" means.** Style is a setting you choose, not an algorithm's guess.
7. **Don't compete with `/insights` on breadth.** Compete on tracking one committed change over time, that's the actual gap, not "we also find friction points."

## 7. Scope for V1 (MVP)

### 7.1 Capture layer
- Claude Code only for v1. Gemini CLI ended service for free, individual, and Google AI Pro/Ultra users on June 18, 2026, replaced by the closed-source Antigravity CLI; enterprise licenses are unaffected, but the consumer path is gone and the replacement's user base and hook parity are both unproven. Claude Code has the larger, stable base and is the tool being dogfooded.
- Hooks are intentionally dumb and fast: a `UserPromptSubmit` and `Stop` hook append the raw payload (prompt, tool calls, `last_assistant_message`, timestamps) to a local SQLite log and exit. They must not perform model calls, network calls, summarization, or analysis of any kind, full stop, regardless of how fast a call might seem.
- The v0.1 build doesn't need this step at all: Claude Code already stores local session history, so the first test runs on backfilled history before any live hook is written.

### 7.2 Friction detection
- Unit of analysis is the session, not the prompt.
- **Local-only, zero API calls, always available:**
  - **Weak validation** — session ends with no `bash`/test-run tool call or file-read confirming the output.
  - **Correction loop** — regex/keyword scan on user turns (`no`, `stop`, `undo`, `revert`, `not what I meant`, and similar).
- **API-assisted, requires semantic judgment:**
  - **Missing success criteria** — asked for work without saying what "good" looks like.
  - **Late constraints** — a constraint that mattered shows up only after the first attempt.
  - **Premature implementation** *(experimental, lower confidence)* — Claude starts producing output before the problem or plan is settled. Flagged as a weaker signal than the other four; don't over-trust it in early digests.
- **Token handling:** the API-assisted evaluator never receives raw session transcripts. A local pre-processing step strips heavy payloads, file dumps, long terminal output, and sends only the conversational skeleton (user prompt → tool call intent → success/fail → next user prompt). This keeps cost, latency, and evaluator accuracy under control as sessions grow.

### 7.3 Feedback layer
- `chiron digest --last 7d` reads the log and produces a digest with two parts, in this order:
  1. **Habit check** (only present if a habit was committed to last week): did the rate for that specific pattern move, with real examples.
  2. **This week's top pattern**: the single most frequent friction pattern from the period, 2-3 concrete examples, one golden counterfactual (a real prompt from the log, rewritten with its actual session context, not in isolation).
- Ends with a structured habit commitment (see §7.4), never free text.
- Output: both `.md` and a static self-contained `.html` rendering of the same data, generated together in v0.1. Terminal prints the file paths plus a 3-line summary, per principle 3.
- Cadence hardcoded to weekly for the first dogfood round.

#### 7.3.1 Digest template (v0.1)

```
# Chiron Weekly Digest
Period: 1-7 July 2026
Sessions analyzed: 14

## Last week's habit: [pattern name]
Committed rate: 3/10 sessions -> This week: 7/12 sessions
Good example: [session name] - "Do not change the public API. Show me a plan before edits."
Still slipping: [session name] - constraint added only after the first edit

## This week's top pattern: Late constraints
Appeared in 5 of 14 sessions.

### What happened
Important constraints were introduced after Claude had already produced a first answer.

### Examples
1. Session: PRD review - initial ask "review this" -> later constraint "focus only on product risk, not wording"
2. Session: parser refactor - initial ask "clean this up" -> later constraint "do not change public API"

### Golden counterfactual
Instead of: "clean this up"
Try: "Refactor for readability only. Do not change the public API. Show me the diff before applying it."

### Why it matters
Likely cost: extra correction turns and rework.

## Habit commitment
Pick one to track next week:
[ ] Missing success criteria
[ ] Late constraints
[ ] Weak validation
[ ] Correction loop
```

### 7.4 Habit commitment (replaces free-form "adaptive feedback")
- The commitment is a **pick-one from the patterns flagged in that digest**, not free text. This is what makes §7.3's "habit check" section computable next week: the system knows exactly which pattern to re-measure.
- One hardcoded tone for v0.1: direct, not harsh. Style presets (`direct`/`socratic`/`blunt`) deferred to v0.2+, no reason to build them before knowing the digest itself is worth reading.
- No auto-learning of any kind. This is a setting, not an inference.

### 7.5 Reference: what a good prompt looks like (internal rubric only)
Used to tune the friction detector's judgment, not shown to the user as a feature. Kept from v0.2 unchanged.

### 7.6 Trend view
- A simple local report, a generated markdown table is enough, showing the tracked pattern's rate over consecutive weeks, since that's now the actual product loop, not an afterthought.

## 8. User Stories

- As the user, I can run `chiron backfill` against existing history and get a first digest before installing anything live.
- As the user, the digest tells me whether the habit I picked last week actually improved, not just a general summary.
- As the user, I pick my next habit from a fixed list, not free text, so the tool can actually track it.
- As the user, I know which patterns are detected locally (free) and which need an API call (costs tokens, sends session content out).
- As the user, if I disable the tool, no further capture happens and existing data stays local and inspectable/deletable.

## 9. Out of Scope for V1

- Browser extension, team/shared/admin version, monetization, live mode, adaptive auto-learning, gamification, other CLI/agentic tools, cadence beyond weekly, style presets, a separate habit-selection command surface (`start`/`focus`/`check` as distinct commands, folded into the digest instead).

## 10. Technical Approach

- **Storage:** local SQLite, one file, no server.
- **Capture:** Claude Code hooks, write-only, no model or network call ever in the hook path.
- **Evaluation:** fully async, at digest-generation time, operates on a locally pre-processed conversational skeleton, never raw transcripts, to control token cost and evaluator accuracy as sessions grow.
- **Backfill from history:** parses existing local session transcripts (`/resume`-visible history), same mechanism `/insights` and `/team-onboarding` already use.
- **Config:** `~/.chironrc`, holding cadence and output format for now; style presets added later.
- **Build order:** backfill parser and digest generator (both `.md` and `.html`) first, no hooks. Hooks are v0.2, added once the digest itself has shown signal.

## 11. Privacy & Trust

- **Local-only heuristic mode:** weak validation and correction loop, detected from the session log with no API call, nothing leaves the machine.
- **API-assisted mode:** missing success criteria, late constraints, and premature implementation, which require a model call on the pre-processed (stripped) conversational skeleton. This is the only path where session content reaches an API, and it's visible to the user which mode produced which finding.
- No employer visibility by default; this tool is coaching, not workplace monitoring, which is why it deliberately avoids any shared-channel surface.

## 12. Success Metrics for the MVP

- The v0.1 backfill digest gets read and feels accurate against real memory of those sessions.
- **Hard threshold:** after 4 weekly digests, at least 3 are actually read, at least 2 feel accurate, and at least 1 committed habit shows a visible rate decline the following week. If this bar isn't met, that's a real stop signal, not a reason to add more features.

## 13. Risks & Open Questions

- **Friction-detection validity**, especially for the experimental "premature implementation" pattern.
- **Signal for "did it work"** remains a proxy, not ground truth.
- **Token/cost management**: the pre-processing step needs to actually preserve enough signal after stripping heavy payloads; too aggressive and the API-assisted patterns lose accuracy, too light and the token problem returns.
- **Golden counterfactual accuracy**: a rewrite generated without full context could be confidently wrong; spot-check early ones.
- **Distribution**, deliberately deferred.
- **Platform churn**: the Gemini CLI precedent applies to Claude Code too, no CLI hook surface should be assumed permanent.

## 14. Rough Milestones

- **v0.1, days 1-3:** backfill only, no hooks. Parse history, detect friction (local + API-assisted), produce the digest (§7.3.1) in both formats. Tests the core hypothesis before any live capture exists.
- **v0.2, week 1-2:** if the digest felt useful, add the dumb write-only hooks for ongoing capture.
- **Week 3-4:** live on the weekly loop for real, tracking whatever habit was committed to.
- **Week 5-8:** check whether the hard threshold in §12 is actually met.
- **After ~2 months:** decide whether to extend, based on evidence, not before.

## 15. Open Decisions

- ~~Name~~ — decided: Chiron.
- ~~Rewrites vs. pattern-only~~ — decided: one golden counterfactual per flagged pattern, generated with session context.
- ~~Config~~ — decided: `~/.chironrc`.
- ~~HTML timing~~ — decided: built in v0.1 alongside markdown.
- ~~Habit commitment format~~ — decided: structured pick-one, not free text.
- Still open: exactly how aggressive the token pre-processing strip should be, this will need real tuning against actual session transcripts, not a guess made now.
