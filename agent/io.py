"""Request / response shapes. THE ONE FILE TO MATCH TO THE MANUAL ON THE DAY.

We do not know the exact JSON the grader sends until we read the manual, so the
parser accepts many common shapes, and the response carries the usual names.
When you read the manual: make parse_request / build_response match it exactly.
"""
from __future__ import annotations

import uuid

TEXT_KEYS = ("message", "text", "query", "input", "question", "content", "prompt", "user_message")
CONV_KEYS = ("conversation_id", "session_id", "conversationId", "sessionId", "thread_id", "chat_id", "id")


def parse_request(body: dict) -> tuple[str, str, list[dict] | None, dict]:
    """Returns (conversation_id, latest customer text, earlier turns or None, extra fields)."""
    body = body or {}
    conv = next((str(body[k]) for k in CONV_KEYS if body.get(k)), None)

    history = None
    text = next((body[k] for k in TEXT_KEYS if isinstance(body.get(k), str) and body[k].strip()), None)
    msgs = body.get("messages") or body.get("history") or body.get("conversation")
    if isinstance(msgs, list) and msgs:
        norm = []
        for m in msgs:
            if isinstance(m, dict):
                norm.append({"role": m.get("role") or m.get("sender") or "user",
                             "content": m.get("content") or m.get("text") or m.get("message") or ""})
            else:
                norm.append({"role": "user", "content": str(m)})
        if text is None:
            # The last customer message is the one to answer.
            last_user = max((i for i, m in enumerate(norm) if m["role"] not in ("assistant", "agent", "bot")), default=None)
            if last_user is not None:
                text = norm[last_user]["content"]
                norm = norm[:last_user]
        history = norm or None

    if isinstance(body.get("message"), dict):  # {"message": {"text": ...}}
        text = body["message"].get("text") or body["message"].get("content") or text

    extra = {k: v for k, v in body.items() if k not in TEXT_KEYS + CONV_KEYS + ("messages", "history", "conversation")}
    return conv or f"anon-{uuid.uuid4().hex[:10]}", (text or "").strip(), history, extra


def build_response(conversation_id: str, res) -> dict:
    return {
        "conversation_id": conversation_id,
        "action": res.action,
        "reply": res.reply,
        "response": res.reply,
        "language": res.language,
    }
