"""SQLite storage. One file, no server. All timestamps stored as ISO-8601 text."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from chiron.models import Commitment, Finding, Pattern, Session, ToolCall, Turn

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    project TEXT NOT NULL,
    started_at TEXT,
    ended_at TEXT
);
CREATE TABLE IF NOT EXISTS turns (
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    timestamp TEXT,
    tool_calls TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (session_id, idx)
);
CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pattern TEXT NOT NULL,
    mode TEXT NOT NULL,
    session_id TEXT NOT NULL,
    evidence TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_findings_pattern_session
    ON findings(pattern, session_id);
CREATE TABLE IF NOT EXISTS evaluations (
    session_id TEXT PRIMARY KEY,
    skeleton_version TEXT NOT NULL,
    evaluated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS commitments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pattern TEXT NOT NULL,
    rate_num INTEGER NOT NULL,
    rate_den INTEGER NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA)
    return conn


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _from_iso(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def save_session(conn: sqlite3.Connection, session: Session) -> None:
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO sessions (id, project, started_at, ended_at) VALUES (?,?,?,?)",
            (session.id, session.project, _iso(session.started_at), _iso(session.ended_at)),
        )
        conn.execute("DELETE FROM turns WHERE session_id = ?", (session.id,))
        conn.executemany(
            "INSERT INTO turns (session_id, idx, role, text, timestamp, tool_calls)"
            " VALUES (?,?,?,?,?,?)",
            [
                (
                    session.id,
                    i,
                    t.role,
                    t.text,
                    _iso(t.timestamp),
                    json.dumps(
                        [
                            {"name": c.name, "summary": c.summary, "success": c.success}
                            for c in t.tool_calls
                        ]
                    ),
                )
                for i, t in enumerate(session.turns)
            ],
        )


def load_sessions(
    conn: sqlite3.Connection,
    since: datetime | None = None,
    until: datetime | None = None,
) -> list[Session]:
    query = "SELECT id, project, started_at, ended_at FROM sessions"
    clauses, params = [], []
    if since:
        clauses.append("started_at >= ?")
        params.append(since.isoformat())
    if until:
        clauses.append("started_at < ?")
        params.append(until.isoformat())
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY started_at"

    sessions = []
    for sid, project, started, ended in conn.execute(query, params):
        turns = [
            Turn(
                role=role,
                text=text,
                timestamp=_from_iso(ts),
                tool_calls=[ToolCall(**c) for c in json.loads(tc)],
            )
            for role, text, ts, tc in conn.execute(
                "SELECT role, text, timestamp, tool_calls FROM turns"
                " WHERE session_id = ? ORDER BY idx",
                (sid,),
            )
        ]
        sessions.append(
            Session(
                id=sid,
                project=project,
                turns=turns,
                started_at=_from_iso(started),
                ended_at=_from_iso(ended),
            )
        )
    return sessions


def save_findings(conn: sqlite3.Connection, findings: list[Finding]) -> None:
    """Persist findings; re-evaluating a session replaces its previous finding."""
    with conn:
        conn.executemany(
            "INSERT OR REPLACE INTO findings (pattern, mode, session_id, evidence)"
            " VALUES (?,?,?,?)",
            [(f.pattern.value, f.mode, f.session_id, json.dumps(f.evidence)) for f in findings],
        )


def load_findings(conn: sqlite3.Connection) -> list[Finding]:
    return [
        Finding(
            pattern=Pattern(pattern),
            mode=mode,
            session_id=session_id,
            evidence=json.loads(evidence),
        )
        for pattern, mode, session_id, evidence in conn.execute(
            "SELECT pattern, mode, session_id, evidence FROM findings ORDER BY id"
        )
    ]


def mark_evaluated(conn: sqlite3.Connection, session_ids: set[str], version: str) -> None:
    """Record that these sessions were API-evaluated under a given skeleton version."""
    with conn:
        conn.executemany(
            "INSERT OR REPLACE INTO evaluations (session_id, skeleton_version) VALUES (?,?)",
            [(sid, version) for sid in session_ids],
        )


def evaluated_ids(conn: sqlite3.Connection, version: str) -> set[str]:
    """Sessions already evaluated under this skeleton version — safe to skip."""
    return {
        row[0]
        for row in conn.execute(
            "SELECT session_id FROM evaluations WHERE skeleton_version = ?", (version,)
        )
    }


def save_commitment(conn: sqlite3.Connection, commitment: Commitment) -> None:
    with conn:
        conn.execute(
            "INSERT INTO commitments (pattern, rate_num, rate_den, period_start, period_end)"
            " VALUES (?,?,?,?,?)",
            (
                commitment.pattern.value,
                commitment.rate_num,
                commitment.rate_den,
                commitment.period_start.isoformat(),
                commitment.period_end.isoformat(),
            ),
        )


def _row_to_commitment(row: tuple) -> Commitment:
    pattern, num, den, start, end, created = row
    return Commitment(
        pattern=Pattern(pattern),
        rate_num=num,
        rate_den=den,
        period_start=datetime.fromisoformat(start),
        period_end=datetime.fromisoformat(end),
        created_at=datetime.fromisoformat(created),
    )


_COMMITMENT_COLS = "pattern, rate_num, rate_den, period_start, period_end, created_at"


def latest_commitment(conn: sqlite3.Connection) -> Commitment | None:
    row = conn.execute(
        f"SELECT {_COMMITMENT_COLS} FROM commitments ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return _row_to_commitment(row) if row else None


def all_commitments(conn: sqlite3.Connection) -> list[Commitment]:
    return [
        _row_to_commitment(r)
        for r in conn.execute(f"SELECT {_COMMITMENT_COLS} FROM commitments ORDER BY id")
    ]
