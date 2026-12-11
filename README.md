# Najma Bank Agent — Gulf Bank Datathon 2026 (Agentic AI track)

AI customer-service agent for the invented Najma Bank. English + Arabic, Claude (Opus 5.5) with tool use,
hard-coded verification guard, policy search, 5 scored actions, 45-second time budget, logging and a team dashboard.

## Run (3 commands)
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # then put your ANTHROPIC_API_KEY in .env
.venv/bin/python -m agent.server          # agent on :9000, dashboard at http://localhost:9000/dashboard
```
Local testing with the fake bank (before the real tools exist): also run `.venv/bin/python -m mock_bank.server` (port 8001).

Tests (no key needed): `.venv/bin/python -m pytest -q tests`
Practice run (each case twice, like the grader): `.venv/bin/python -m eval.run_practice eval/sample_practice.json`

## Layout
| Path | What it does |
|---|---|
| `agent/core.py` | The loop: Claude → tools → … → `final_response` (action + reply). Time budget, refusals, errors → safe hand-over. |
| `agent/bank.py` | Bank tools over HTTP + **the verification guard** (no personal data before verification, customer id pinned). |
| `agent/prompts.py` | System prompt (cached). |
| `agent/policies.py` | Policy pack loader + Arabic-aware search. Small packs are put whole into the prompt. |
| `agent/io.py` | **Request/response JSON shape — match it to the manual on the day.** |
| `agent/server.py` | FastAPI on port 9000, many endpoint aliases, never returns 500. |
| `config/bank_tools.json` | **The tool list — rewrite from the manual / starter agent on the day.** |
| `policies/` | **Put the real policy pack here** (delete the sample file). |
| `dashboard/index.html` | Team dashboard: KPIs, actions, latency, every turn with its trace, a test chat. |
| `eval/run_practice.py` | Runs the 30 practice requests against the agent. |
| `mock_bank/` | Fake bank with invented customers C1001–C1003 for testing. |

See `DAY_PLAN_AR.md` for the plan for the day (Arabic).
