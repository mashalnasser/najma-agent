"""Run a practice set against the running agent, like the grader does (each case twice).

  .venv/bin/python -m eval.run_practice eval/sample_practice.json
  .venv/bin/python -m eval.run_practice path/to/practice.jsonl --url http://localhost:9000/chat --repeat 2

Accepts JSON (list, or {"cases"/"requests"/"items": [...]}) , JSONL or CSV. Each case may have:
  id, message/text/query, or turns: [..messages..], expected_action/action/expected
Results show in the dashboard under the "eval" source.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

ACTION_ALIASES = {
    "service_request": "open_service_request", "open_request": "open_service_request", "sr": "open_service_request",
    "ask": "ask_question", "clarify": "ask_question", "question": "ask_question",
    "handoff": "handover", "hand_over": "handover", "escalate": "handover", "human": "handover",
    "refuse": "decline", "reject": "decline",
}


def norm_action(a):
    if not a:
        return None
    a = str(a).strip().lower().replace(" ", "_").replace("-", "_")
    return ACTION_ALIASES.get(a, a)


def load(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".csv":
        return list(csv.DictReader(text.splitlines()))
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    if isinstance(data, dict):
        data = next((data[k] for k in ("cases", "requests", "items", "data", "practice") if k in data), [data])
    return data


def turns_of(case: dict) -> list[str]:
    for k in ("turns", "messages", "conversation"):
        if isinstance(case.get(k), list):
            out = []
            for m in case[k]:
                if isinstance(m, str):
                    out.append(m)
                elif m.get("role", "user") in ("user", "customer"):
                    out.append(m.get("content") or m.get("text") or "")
            return out
    for k in ("message", "text", "query", "input", "request", "question"):
        if case.get(k):
            return [case[k]]
    return []


def expected_of(case: dict):
    for k in ("expected_action", "action", "expected", "gold_action", "label"):
        if case.get(k):
            v = case[k]
            return norm_action(v.get("action") if isinstance(v, dict) else v)
    return None


def run_case(url, case, idx, rep):
    conv = f"eval-{idx}-{rep}-{uuid.uuid4().hex[:6]}"
    exp = expected_of(case)
    cid = str(case.get("id") or case.get("case_id") or idx)
    out = []
    turns = turns_of(case)
    for t_i, msg in enumerate(turns):
        last = t_i == len(turns) - 1
        body = {"conversation_id": conv, "message": msg, "_source": "eval", "_case_id": cid,
                "_expected_action": exp if last else None}
        t0 = time.time()
        try:
            r = httpx.post(url, json=body, timeout=75).json()
        except Exception as e:
            r = {"action": "ERROR", "reply": str(e)}
        out.append((msg, r, round(time.time() - t0, 1)))
    return cid, exp, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--url", default="http://localhost:9000/chat")
    ap.add_argument("--repeat", type=int, default=2)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    cases = load(Path(args.file))
    jobs = [(c, i, r) for i, c in enumerate(cases) for r in range(args.repeat)]
    print(f"{len(cases)} cases x {args.repeat} = {len(jobs)} runs -> {args.url}\n")
    with ThreadPoolExecutor(args.workers) as ex:
        results = list(ex.map(lambda j: run_case(args.url, *j), jobs))

    right = graded = slow = 0
    for cid, exp, convo in results:
        msg, r, secs = convo[-1]
        got = norm_action(r.get("action"))
        ok = None if exp is None else got == exp
        graded += ok is not None
        right += bool(ok)
        slow += secs > 30
        mark = "  " if ok is None else ("OK" if ok else "XX")
        print(f"{mark} [{cid}] {secs:>5}s  got={got:<22} exp={exp or '-':<22} | {msg[:60]!r}")
        print(f"      -> {str(r.get('reply'))[:160]!r}")
    print(f"\nAction accuracy: {right}/{graded}" if graded else "\n(no expected actions in file)")
    print(f"Replies over 30s: {slow}.  Open http://localhost:9000/dashboard for details.")


if __name__ == "__main__":
    main()
