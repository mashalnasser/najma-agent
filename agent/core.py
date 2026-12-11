"""The agent loop: Claude + bank tools + policy search, inside a hard time budget."""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import anthropic

from . import config
from .bank import Bank, Session
from .policies import PolicyPack
from .prompts import build_system

ACTIONS = ["answer", "open_service_request", "ask_question", "handover", "decline"]
_AR = re.compile(r"[؀-ۿ]")

FINAL_TOOL = {
    "name": "final_response",
    "description": "Send the reply to the customer and record the chosen action. Call it exactly once, last.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["action", "reply", "language", "reason"],
        "properties": {
            "action": {"type": "string", "enum": ACTIONS},
            "reply": {"type": "string", "description": "Exact text shown to the customer, in their language."},
            "language": {"type": "string", "enum": ["en", "ar"]},
            "reason": {"type": "string", "description": "One short internal sentence: why this action."},
        },
    },
}

POLICY_TOOL = {
    "name": "search_policy",
    "description": "Search the Najma Bank policy pack (English and Arabic). Returns the most relevant sections.",
    "input_schema": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Keywords, ideally in English and Arabic."}},
        "required": ["query"],
    },
}

FALLBACK = {
    "en": "Thank you for your patience. I am passing your request to one of our team members, who will help you shortly.",
    "ar": "شكراً لصبرك. سأحوّل طلبك إلى أحد موظفينا وسيساعدك قريباً.",
}


def detect_language(text: str) -> str:
    letters = re.findall(r"[A-Za-z؀-ۿ]", text or "")
    if not letters:
        return "en"
    return "ar" if sum(bool(_AR.match(c)) for c in letters) / len(letters) > 0.3 else "en"


@dataclass
class Result:
    action: str
    reply: str
    language: str
    reason: str = ""
    latency: float = 0.0
    steps: int = 0
    tool_calls: list = field(default_factory=list)
    verified: bool = False
    blocked_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    error: str = ""


class Agent:
    def __init__(self, bank: Bank | None = None, policies: PolicyPack | None = None,
                 client: anthropic.Anthropic | None = None):
        self.bank = bank or Bank()
        self.policies = policies or PolicyPack()
        self.client = client or anthropic.Anthropic(max_retries=1)
        inline = self.policies.total_chars <= config.POLICY_INLINE_MAX_CHARS
        self.system = build_system(self.policies.full_text() if inline and self.policies.files else None)
        self.tools = self.bank.claude_tools() + [POLICY_TOOL, FINAL_TOOL]
        self.use_fallbacks = config.USE_FALLBACKS
        self.sessions: dict[str, Session] = {}

    # ------------------------------------------------------------------ public
    def session(self, conversation_id: str) -> Session:
        if conversation_id not in self.sessions:
            self.sessions[conversation_id] = Session(conversation_id)
        return self.sessions[conversation_id]

    def handle(self, conversation_id: str, user_text: str, history: list[dict] | None = None) -> Result:
        start = time.monotonic()
        s = self.session(conversation_id)
        lang = detect_language(user_text)
        res = Result(action="handover", reply=FALLBACK[lang], language=lang)

        # A grader may send the earlier turns itself. Use them if we have no memory of this chat.
        if history and not s.messages:
            for turn in history:
                role = "assistant" if turn.get("role") in ("assistant", "agent", "bot") else "user"
                self._append(s, role, [{"type": "text", "text": str(turn.get("content", ""))}])

        note = (f"[channel note, not from the customer] Customer language: {'Arabic' if lang == 'ar' else 'English'}. "
                f"Verified in this conversation: {'yes' if s.verified_customer_id else 'no'}.")
        self._append(s, "user", [{"type": "text", "text": user_text}, {"type": "text", "text": note}])

        try:
            self._loop(s, res, start)
        except anthropic.APIConnectionError as e:
            res.error = f"connection: {e}"
        except anthropic.RateLimitError as e:
            res.error = f"rate limit: {e.message}"
        except anthropic.APIStatusError as e:
            res.error = f"api {e.status_code}: {e.message}"
        except Exception as e:  # never crash the endpoint
            res.error = f"{type(e).__name__}: {e}"

        res.latency = round(time.monotonic() - start, 2)
        res.verified = bool(s.verified_customer_id)
        res.blocked_calls = s.blocked_calls
        if res.error:
            # Keep the history valid for the next turn.
            self._repair(s)
        return res

    # ----------------------------------------------------------------- internals
    @staticmethod
    def _append(s: Session, role: str, content: list) -> None:
        if s.messages and s.messages[-1]["role"] == role:
            s.messages[-1]["content"] = list(s.messages[-1]["content"]) + content
        else:
            s.messages.append({"role": role, "content": content})

    def _repair(self, s: Session) -> None:
        """After an error the last assistant turn may hold tool_use blocks with no results."""
        if s.messages and s.messages[-1]["role"] == "assistant":
            ids = [b.id for b in s.messages[-1]["content"] if getattr(b, "type", None) == "tool_use"]
            if ids:
                self._append(s, "user", [{"type": "tool_result", "tool_use_id": i, "content": "cancelled",
                                          "is_error": True} for i in ids])

    def _create(self, s: Session, timeout: float):
        kwargs = dict(
            model=config.MODEL,
            max_tokens=config.MAX_TOKENS,
            system=self.system,
            tools=self.tools,
            messages=s.messages,
            output_config={"effort": config.EFFORT},
            cache_control={"type": "ephemeral"},
            timeout=timeout,
        )
        if self.use_fallbacks:
            try:
                return self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
            except anthropic.BadRequestError as e:
                if "fallback" not in str(e.message).lower():
                    raise
                self.use_fallbacks = False  # key or model does not accept the beta: go plain
        return self.client.messages.create(**kwargs)

    def _loop(self, s: Session, res: Result, start: float) -> None:
        deadline = start + config.DEADLINE_SECONDS
        for step in range(1, config.MAX_STEPS + 1):
            remaining = deadline - time.monotonic()
            if remaining < 3:
                res.reason = "time budget reached"
                self._repair(s)
                return
            resp = self._create(s, timeout=remaining)
            res.steps = step
            u = resp.usage
            res.input_tokens += u.input_tokens or 0
            res.output_tokens += u.output_tokens or 0
            res.cache_read_tokens += getattr(u, "cache_read_input_tokens", 0) or 0

            if resp.stop_reason == "refusal":
                res.action, res.reply, res.reason = "decline", (
                    "عذراً، لا أستطيع المساعدة في هذا الطلب. هل هناك شيء آخر يمكنني مساعدتك به؟" if res.language == "ar"
                    else "Sorry, I can't help with that request. Is there anything else I can help you with?"), "model refusal"
                return

            self._append(s, "assistant", list(resp.content))
            tool_uses = [b for b in resp.content if b.type == "tool_use"]
            final = next((b for b in tool_uses if b.name == "final_response"), None)

            if final is not None:
                inp = final.input or {}
                res.action = inp.get("action") if inp.get("action") in ACTIONS else "answer"
                res.reply = (inp.get("reply") or "").strip() or res.reply
                res.language = inp.get("language") or res.language
                res.reason = inp.get("reason", "")
                # Close every open tool call so the history stays valid.
                self._append(s, "user", [{"type": "tool_result", "tool_use_id": b.id,
                                          "content": "sent" if b is final else "skipped"} for b in tool_uses])
                return

            if not tool_uses:
                text = " ".join(b.text for b in resp.content if b.type == "text").strip()
                if text:
                    res.action, res.reply, res.reason = ("ask_question" if text.rstrip().endswith(("?", "؟")) else "answer"), text, "plain text reply"
                    return
                if resp.stop_reason == "max_tokens":
                    res.reason = "max_tokens"
                    return
                # Nudge once to finish properly.
                self._append(s, "user", [{"type": "text", "text": "Please finish by calling final_response."}])
                continue

            results = self._run_tools(s, tool_uses, res)
            self._append(s, "user", results)

    def _run_tools(self, s: Session, tool_uses, res: Result) -> list[dict]:
        def run(b):
            t0 = time.monotonic()
            if b.name == "search_policy":
                text, err = self.policies.search((b.input or {}).get("query", "")), False
            else:
                text, err = self.bank.call(s, b.name, b.input or {})
            res.tool_calls.append({"tool": b.name, "input": b.input, "error": err,
                                   "ms": int((time.monotonic() - t0) * 1000), "output": text[:1500]})
            out = {"type": "tool_result", "tool_use_id": b.id, "content": text}
            if err:
                out["is_error"] = True
            return out

        # The verify tool must finish before reads that depend on it: run it first, alone.
        verify = [b for b in tool_uses if getattr(self.bank.specs.get(b.name), "kind", "") == "verify"]
        rest = [b for b in tool_uses if b not in verify]
        out = [run(b) for b in verify]
        if rest:
            with ThreadPoolExecutor(max_workers=min(8, len(rest))) as ex:
                out += list(ex.map(run, rest))
        order = {b.id: i for i, b in enumerate(tool_uses)}
        return sorted(out, key=lambda r: order[r["tool_use_id"]])
