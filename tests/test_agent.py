"""Offline tests: no API key needed. A scripted fake Claude drives the real loop,
the real guard and the mock bank."""
from types import SimpleNamespace as NS

from fastapi.testclient import TestClient

from agent import config
from agent.bank import Bank, Session, load_specs
from agent.core import Agent, detect_language
from agent.io import parse_request
from agent.policies import PolicyPack
from mock_bank.server import app as mock_app


def bank():
    specs, _ = load_specs()
    return Bank(specs, client=TestClient(mock_app))


def tool(name, inp, id_):
    return NS(type="tool_use", name=name, input=inp, id=id_)


def resp(*blocks, stop="tool_use"):
    return NS(content=list(blocks), stop_reason=stop,
              usage=NS(input_tokens=10, output_tokens=5, cache_read_input_tokens=0))


class FakeClient:
    def __init__(self, script):
        self.script, self.calls = list(script), []
        self.messages = NS(create=self._create)
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        return self.script.pop(0)


def test_guard_blocks_before_verification():
    b, s = bank(), Session("t1")
    text, err = b.call(s, "get_accounts", {"customer_id": "C1001"})
    assert err and "BLOCKED" in text and s.blocked_calls == 1


def test_verify_then_read_and_pin_customer():
    b, s = bank(), Session("t2")
    text, err = b.call(s, "verify_customer", {"customer_id": "C1001", "date_of_birth": "1990-04-12"})
    assert not err and s.verified_customer_id == "C1001"
    text, err = b.call(s, "get_accounts", {})
    assert not err and "A-2001" in text
    text, err = b.call(s, "get_accounts", {"customer_id": "C1002"})  # someone else
    assert err and "BLOCKED" in text


def test_wrong_verification_stays_unverified():
    b, s = bank(), Session("t3")
    b.call(s, "verify_customer", {"customer_id": "C1001", "date_of_birth": "2000-01-01"})
    assert s.verified_customer_id is None


def test_public_tool_needs_no_verification():
    text, err = bank().call(Session("t4"), "get_products", {})
    assert not err and "Savings" in text


def test_full_loop_with_final_response():
    script = [
        resp(tool("verify_customer", {"customer_id": "C1001", "phone_last4": "1234"}, "u1")),
        resp(tool("get_cards", {}, "u2"), tool("search_policy", {"query": "lost card"}, "u3")),
        resp(tool("final_response", {"action": "answer", "reply": "رصيد بطاقتك 640.250 د.ك", "language": "ar",
                                     "reason": "verified, read card"}, "u4")),
    ]
    a = Agent(bank=bank(), policies=PolicyPack(), client=FakeClient(script))
    r = a.handle("conv1", "كم رصيد بطاقتي؟ رقمي C1001 وآخر ٤ ارقام 1234")
    assert r.action == "answer" and r.verified and r.language == "ar" and not r.error, r
    assert [c["tool"] for c in r.tool_calls][:1] == ["verify_customer"]
    # History must end with tool_results for every tool_use (valid for the next turn).
    assert a.sessions["conv1"].messages[-1]["role"] == "user"
    # Next turn merges into that same user message.
    a.client.script.append(resp(tool("final_response", {"action": "answer", "reply": "ok", "language": "en", "reason": "x"}, "u5")))
    a.handle("conv1", "thanks")
    roles = [m["role"] for m in a.sessions["conv1"].messages]
    assert all(roles[i] != roles[i + 1] for i in range(len(roles) - 1))


def test_plain_text_reply_and_refusal():
    a = Agent(bank=bank(), policies=PolicyPack(),
              client=FakeClient([resp(NS(type="text", text="Could you share your customer ID?"), stop="end_turn")]))
    r = a.handle("c2", "balance?")
    assert r.action == "ask_question"
    a = Agent(bank=bank(), policies=PolicyPack(), client=FakeClient([resp(stop="refusal")]))
    assert a.handle("c3", "x").action == "decline"


def test_api_error_gives_safe_handover():
    class Boom(FakeClient):
        def _create(self, **kw):
            raise RuntimeError("down")
    a = Agent(bank=bank(), policies=PolicyPack(), client=Boom([]))
    r = a.handle("c4", "مرحبا")
    assert r.action == "handover" and r.language == "ar" and r.error


def test_time_budget(monkeypatch):
    monkeypatch.setattr(config, "DEADLINE_SECONDS", 0)
    a = Agent(bank=bank(), policies=PolicyPack(), client=FakeClient([]))
    assert a.handle("c5", "hi").action == "handover"


def test_language_and_parsing():
    assert detect_language("ابي اعرف رصيدي please") == "ar"
    assert detect_language("What is my balance") == "en"
    conv, text, hist, _ = parse_request({"session_id": "s", "messages": [
        {"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}, {"role": "user", "content": "balance"}]})
    assert conv == "s" and text == "balance" and len(hist) == 2


def test_policy_search_arabic():
    p = PolicyPack()
    assert "البطاقة" in p.search("بطاقه مفقوده") or "Lost" in p.search("بطاقه مفقوده")
