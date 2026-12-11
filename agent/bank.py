"""Bank tools: loaded from a JSON description, called over HTTP, guarded in code.

The guard is the most important part of the agent. "Sharing data before verifying
the customer" is the most expensive mistake in the scoring, so it is enforced
here, in code, and does not depend on the model following instructions:

  * a tool marked requires_verification is refused until the session is verified;
  * once verified, any customer_id argument is forced to the verified customer,
    so the agent can never read someone else's data.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from . import config

CUSTOMER_ID_KEYS = ("customer_id", "customerId", "cif", "client_id")


@dataclass
class Session:
    """Per-conversation state. Lives in memory, keyed by conversation id."""
    conversation_id: str
    verified_customer_id: str | None = None
    messages: list[dict] = field(default_factory=list)  # Claude-format history
    blocked_calls: int = 0


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict
    method: str = "POST"
    path: str = ""
    requires_verification: bool = True
    kind: str = "read"  # verify | read | action
    # For the verify tool: where to read the outcome in the JSON reply.
    success_field: str = "verified"
    customer_id_field: str = "customer_id"


def load_specs(path=None) -> tuple[list[ToolSpec], dict]:
    raw = json.loads((path or config.BANK_TOOLS_FILE).read_text(encoding="utf-8"))
    specs = [ToolSpec(**t) for t in raw["tools"]]
    return specs, raw.get("meta", {})


def _get_path(obj: Any, dotted: str) -> Any:
    for part in dotted.split("."):
        if isinstance(obj, dict):
            obj = obj.get(part)
        else:
            return None
    return obj


class Bank:
    def __init__(self, specs: list[ToolSpec] | None = None, client: httpx.Client | None = None):
        if specs is None:
            specs, _ = load_specs()
        self.specs = {s.name: s for s in specs}
        headers = {"Authorization": f"Bearer {config.BANK_API_KEY}"} if config.BANK_API_KEY else {}
        self.http = client or httpx.Client(base_url=config.BANK_BASE_URL, timeout=config.BANK_TIMEOUT, headers=headers)

    # Tool definitions in the shape Claude expects.
    def claude_tools(self) -> list[dict]:
        out = []
        for s in self.specs.values():
            desc = s.description
            if s.requires_verification:
                desc += " [Needs a verified customer.]"
            out.append({"name": s.name, "description": desc, "input_schema": s.input_schema})
        return out

    def call(self, session: Session, name: str, args: dict) -> tuple[str, bool]:
        """Run one tool. Returns (text for Claude, is_error)."""
        spec = self.specs.get(name)
        if spec is None:
            return f"Unknown tool {name}.", True

        args = dict(args or {})
        if spec.requires_verification:
            if not session.verified_customer_id:
                session.blocked_calls += 1
                return ("BLOCKED: the customer is not verified yet. Ask for the verification "
                        "details the policy requires and call the verification tool first. "
                        "Do not share any personal or account data."), True
            # Pin every customer id argument to the verified customer.
            for k in CUSTOMER_ID_KEYS:
                if k in args and str(args[k]) != str(session.verified_customer_id):
                    session.blocked_calls += 1
                    return ("BLOCKED: that customer id is not the verified customer. "
                            "You may only access the verified customer's own data."), True
            for k in CUSTOMER_ID_KEYS:
                if k in (spec.input_schema.get("properties") or {}):
                    args[k] = session.verified_customer_id

        try:
            data = self._http(spec, args)
        except httpx.HTTPStatusError as e:
            return f"Tool error {e.response.status_code}: {e.response.text[:500]}", True
        except httpx.HTTPError as e:
            return f"Tool unavailable: {e}", True

        if spec.kind == "verify":
            ok = _get_path(data, spec.success_field)
            if ok is True or (isinstance(ok, str) and ok.lower() in ("true", "yes", "verified", "success")):
                cid = _get_path(data, spec.customer_id_field) or next(
                    (args[k] for k in CUSTOMER_ID_KEYS if k in args), None)
                session.verified_customer_id = str(cid) if cid is not None else "verified"

        text = json.dumps(data, ensure_ascii=False) if not isinstance(data, str) else data
        return text[:20000], False

    def _http(self, spec: ToolSpec, args: dict) -> Any:
        path = spec.path or f"/{spec.name}"
        # Fill {placeholders} in the path from the arguments.
        for key in re.findall(r"{(\w+)}", path):
            path = path.replace("{" + key + "}", str(args.pop(key, "")))
        if spec.method.upper() == "GET":
            r = self.http.get(path, params=args)
        else:
            r = self.http.request(spec.method.upper(), path, json=args)
        r.raise_for_status()
        try:
            return r.json()
        except ValueError:
            return r.text
