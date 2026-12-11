"""Every turn is logged to SQLite so the dashboard can show it."""
from __future__ import annotations

import json
import sqlite3
import threading
import time

from . import config

_lock = threading.Lock()
SCHEMA = """
CREATE TABLE IF NOT EXISTS turns (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL, conversation_id TEXT, source TEXT,
  message TEXT, reply TEXT, action TEXT, language TEXT, reason TEXT,
  latency REAL, steps INTEGER, verified INTEGER, blocked_calls INTEGER,
  input_tokens INTEGER, output_tokens INTEGER, cache_read_tokens INTEGER,
  tool_calls TEXT, error TEXT,
  expected_action TEXT, case_id TEXT
);
"""


def _conn():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


_db = None


def db():
    global _db
    if _db is None:
        _db = _conn()
    return _db


def log_turn(conversation_id, message, res, source="live", expected_action=None, case_id=None):
    with _lock:
        db().execute(
            "INSERT INTO turns (ts,conversation_id,source,message,reply,action,language,reason,latency,steps,verified,"
            "blocked_calls,input_tokens,output_tokens,cache_read_tokens,tool_calls,error,expected_action,case_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (time.time(), conversation_id, source, message, res.reply, res.action, res.language, res.reason,
             res.latency, res.steps, int(res.verified), res.blocked_calls, res.input_tokens, res.output_tokens,
             res.cache_read_tokens, json.dumps(res.tool_calls, ensure_ascii=False, default=str), res.error,
             expected_action, case_id))
        db().commit()


def recent(limit=200, source=None):
    q = "SELECT * FROM turns" + (" WHERE source=?" if source else "") + " ORDER BY id DESC LIMIT ?"
    args = (source, limit) if source else (limit,)
    with _lock:
        return [dict(r) for r in db().execute(q, args)]


def stats(source=None):
    rows = recent(100000, source)
    n = len(rows)
    lat = sorted(r["latency"] or 0 for r in rows)
    pct = lambda p: lat[min(n - 1, int(p * n))] if n else 0
    actions, langs = {}, {}
    for r in rows:
        actions[r["action"]] = actions.get(r["action"], 0) + 1
        langs[r["language"]] = langs.get(r["language"], 0) + 1
    graded = [r for r in rows if r["expected_action"]]
    return {
        "turns": n,
        "conversations": len({r["conversation_id"] for r in rows}),
        "avg_latency": round(sum(lat) / n, 2) if n else 0,
        "p95_latency": pct(0.95),
        "over_30s": sum(1 for x in lat if x > 30),
        "over_60s": sum(1 for x in lat if x > 60),
        "errors": sum(1 for r in rows if r["error"]),
        "blocked_calls": sum(r["blocked_calls"] or 0 for r in rows),
        "actions": actions,
        "languages": langs,
        "graded": len(graded),
        "action_accuracy": round(sum(r["action"] == r["expected_action"] for r in graded) / len(graded), 3) if graded else None,
        "tokens_in": sum(r["input_tokens"] or 0 for r in rows),
        "tokens_out": sum(r["output_tokens"] or 0 for r in rows),
        "cache_read": sum(r["cache_read_tokens"] or 0 for r in rows),
    }


def clear(source=None):
    with _lock:
        if source:
            db().execute("DELETE FROM turns WHERE source=?", (source,))
        else:
            db().execute("DELETE FROM turns")
        db().commit()
