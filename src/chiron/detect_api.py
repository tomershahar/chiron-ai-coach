"""API-assisted detectors: the only module that sends anything to a model (SPEC boundary).

Shells out to headless Claude Code (`claude -p`) with a stripped skeleton — never a
raw transcript. Missing binary, timeouts, or unparseable replies degrade to
local-only with a notice; they never crash a digest (PRD principle 5).
"""

import json
import shutil
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from chiron.models import Counterfactual, Finding, Pattern, Session
from chiron.skeleton import build_skeleton

CLAUDE_BIN = "claude"
CLAUDE_MODEL = "haiku"  # classification on a skeleton doesn't need a bigger model
TIMEOUT_SECONDS = 240
EVAL_CONCURRENCY = 4  # independent subprocess calls; wall time ÷ workers

_API_PATTERNS = {p.value: p for p in Pattern if p.mode == "api"}

_EVAL_PROMPT = """You are auditing ONE coding-assistant session for prompting friction.
The input is a stripped session skeleton: user turns are verbatim; assistant output
and tool calls are reduced to one-line summaries with success/fail.

Evaluate ONLY these three patterns:
- missing-success-criteria: the user asked for work without ever stating what "good" or "done" looks like.
- late-constraints: a constraint that clearly mattered was introduced only after a first attempt already existed.
- premature-implementation: the assistant started producing output before the problem or plan was settled.

Be conservative — flag only clear cases.

The "evidence" field must be a tiny story told TO the user in second person ("you"), 1–2
plain sentences. "You" is ALWAYS the human user, never the assistant: describe what the
user said or didn't say and when ("you asked for X, then only later mentioned Y"), and
what got redone as a result. Never describe the assistant's work as "you".
Never mention turn numbers, never write "User reveals/asks", never quote log lines.
Good: "you'd already written the repo structure and README before mentioning the PDF
might not be shareable — that one late sentence meant a rewritten README."

Respond with ONLY a JSON object, no prose:
{"findings": [{"pattern": "<slug>", "evidence": "<the 1-2 sentence story>"}]}

Session skeleton:
"""

_COUNTERFACTUAL_PROMPT = """Below is a stripped skeleton of a real coding-assistant session where the
pattern "{pattern}" occurred. Find the user's actual opening ask, and write the SMALLEST possible fix:
ONE added sentence that, said up front, would have prevented the pattern. Not a rewritten plan — one
sentence a person could remember to add next time. Respond with ONLY a JSON object:
{{"instead_of": "<the user's actual opening ask, verbatim, trimmed to <=120 chars>",
  "add": "<the ONE sentence to add up front, <=160 chars>"}}

Session skeleton:
"""

Runner = Callable[..., subprocess.CompletedProcess]


def _call_claude(prompt: str, runner: Runner) -> str | None:
    """Run claude -p, return the result text, or None on any failure."""
    try:
        # Prompt goes via stdin: a 300-turn skeleton as an argv argument can
        # exceed ARG_MAX.
        proc = runner(
            [CLAUDE_BIN, "-p", "--output-format", "json", "--model", CLAUDE_MODEL],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout).get("result")
    except (json.JSONDecodeError, AttributeError):
        return None


def _parse_json_reply(text: str | None) -> dict | None:
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.removeprefix("json").strip()
    try:
        reply = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    return reply if isinstance(reply, dict) else None


def evaluate_session(session: Session, runner: Runner = subprocess.run) -> list[Finding] | None:
    """Findings for one session; [] is a clean pass, None means evaluation failed."""
    prompt = _EVAL_PROMPT + json.dumps(build_skeleton(session))
    reply = _parse_json_reply(_call_claude(prompt, runner))
    if reply is None:
        return None
    findings = []
    for item in reply.get("findings", []):
        if not isinstance(item, dict):
            continue
        pattern = _API_PATTERNS.get(item.get("pattern", ""))
        if pattern is None:
            continue  # unknown or non-API slug from the model — drop it
        findings.append(
            Finding(
                pattern=pattern,
                mode="api",
                session_id=session.id,
                evidence=[str(item.get("evidence", ""))[:300]],
            )
        )
    return findings


ProgressHook = Callable[[int, int, Session], None]


@dataclass
class EvalOutcome:
    findings: list[Finding] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    evaluated_ids: set[str] = field(default_factory=set)  # succeeded — cacheable


def evaluate_sessions(
    sessions: list[Session],
    runner: Runner = subprocess.run,
    on_progress: ProgressHook | None = None,
) -> EvalOutcome:
    """Evaluate sessions concurrently. Failures are reported, never cached."""
    if shutil.which(CLAUDE_BIN) is None:
        return EvalOutcome(
            notices=[f"'{CLAUDE_BIN}' CLI not found — API-assisted patterns skipped."]
        )
    outcome = EvalOutcome()
    if not sessions:
        return outcome

    failures = 0
    done = 0
    with ThreadPoolExecutor(max_workers=min(EVAL_CONCURRENCY, len(sessions))) as pool:
        futures = {pool.submit(evaluate_session, s, runner): s for s in sessions}
        for future in as_completed(futures):
            session = futures[future]
            done += 1
            if on_progress:
                on_progress(done, len(sessions), session)
            result = future.result()
            if result is None:
                failures += 1
            else:
                outcome.findings.extend(result)
                outcome.evaluated_ids.add(session.id)
    if failures:
        outcome.notices.append(f"{failures} session(s) could not be evaluated via API — skipped.")
    return outcome


def generate_counterfactual(
    session: Session, pattern: Pattern, runner: Runner = subprocess.run
) -> Counterfactual | None:
    if shutil.which(CLAUDE_BIN) is None:
        return None
    prompt = _COUNTERFACTUAL_PROMPT.format(pattern=pattern.value) + json.dumps(
        build_skeleton(session)
    )
    reply = _parse_json_reply(_call_claude(prompt, runner))
    if not reply or "add" not in reply:
        return None
    instead = str(reply.get("instead_of", "")).strip()[:160]
    addition = str(reply["add"]).strip()[:200]
    if not addition or not instead:
        return None
    return Counterfactual(instead_of=instead, addition=addition)
