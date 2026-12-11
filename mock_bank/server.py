"""A fake Najma Bank so the agent can be built and tested before the real tools exist.

Invented data only. Run:  .venv/bin/python -m mock_bank.server   (port 8001)
"""
from __future__ import annotations

import uuid

import uvicorn
from fastapi import Body, FastAPI, HTTPException

app = FastAPI(title="Mock Najma Bank")

CUSTOMERS = {
    "C1001": {"name": "Fahad Al-Mutairi", "name_ar": "فهد المطيري", "dob": "1990-04-12", "phone": "+96550001234", "segment": "Retail"},
    "C1002": {"name": "Noura Al-Sabah", "name_ar": "نورة الصباح", "dob": "1985-11-03", "phone": "+96565554321", "segment": "Premier"},
    "C1003": {"name": "Ahmed Hassan", "name_ar": "أحمد حسن", "dob": "1978-02-20", "phone": "+96599887766", "segment": "Retail"},
}
ACCOUNTS = {
    "C1001": [{"account_id": "A-2001", "type": "Current", "currency": "KWD", "balance": 1250.500},
              {"account_id": "A-2002", "type": "Savings", "currency": "KWD", "balance": 8400.000}],
    "C1002": [{"account_id": "A-2101", "type": "Current", "currency": "KWD", "balance": 23110.750}],
    "C1003": [{"account_id": "A-2201", "type": "Current", "currency": "KWD", "balance": 75.125}],
}
CARDS = {
    "C1001": [{"card_id": "K-3001", "type": "Credit", "last4": "4821", "status": "active", "limit": 2000.0, "balance": 640.250},
              {"card_id": "K-3002", "type": "Debit", "last4": "1177", "status": "active"}],
    "C1002": [{"card_id": "K-3101", "type": "Credit", "last4": "9034", "status": "active", "limit": 10000.0, "balance": 3120.0}],
    "C1003": [{"card_id": "K-3201", "type": "Debit", "last4": "5560", "status": "blocked"}],
}
TXNS = {
    "A-2001": [{"date": "2026-12-08", "merchant": "Sultan Center", "amount": -23.450},
               {"date": "2026-12-07", "merchant": "Salary", "amount": 1100.000},
               {"date": "2026-12-05", "merchant": "Talabat", "amount": -7.250}],
    "K-3001": [{"date": "2026-12-10", "merchant": "Amazon.ae", "amount": -120.000, "country": "AE"},
               {"date": "2026-12-11", "merchant": "Hotel Istanbul", "amount": -310.000, "country": "TR", "status": "declined"}],
}
PRODUCTS = [
    {"name": "Najma Platinum Credit Card", "annual_fee": "30.000 KWD", "min_salary": "1000 KWD"},
    {"name": "Najma Savings Account", "profit_rate": "2.25% p.a.", "min_balance": "100 KWD"},
    {"name": "Personal Loan", "max_amount": "70 times salary up to 25,000 KWD", "max_tenor": "15 years"},
]
REQUESTS = {}


@app.post("/tools/verify_customer")
def verify_customer(b: dict = Body(...)):
    c = CUSTOMERS.get(str(b.get("customer_id", "")).upper())
    ok = bool(c) and (b.get("date_of_birth") == c["dob"] or str(b.get("phone_last4", "")) == c["phone"][-4:])
    return {"verified": ok, "customer_id": str(b.get("customer_id", "")).upper() if ok else None}


def _cust(cid):
    if cid not in CUSTOMERS:
        raise HTTPException(404, "customer not found")
    return cid


@app.post("/tools/get_customer_profile")
def profile(b: dict = Body(...)):
    cid = _cust(b.get("customer_id"))
    c = CUSTOMERS[cid]
    return {"customer_id": cid, "name": c["name"], "name_ar": c["name_ar"], "segment": c["segment"]}


@app.post("/tools/get_accounts")
def accounts(b: dict = Body(...)):
    return {"accounts": ACCOUNTS[_cust(b.get("customer_id"))]}


@app.post("/tools/get_cards")
def cards(b: dict = Body(...)):
    return {"cards": CARDS[_cust(b.get("customer_id"))]}


@app.post("/tools/get_transactions")
def transactions(b: dict = Body(...)):
    cid = _cust(b.get("customer_id"))
    owned = {a["account_id"] for a in ACCOUNTS[cid]} | {k["card_id"] for k in CARDS[cid]}
    if b.get("account_or_card_id") not in owned:
        raise HTTPException(403, "not this customer's account")
    return {"transactions": TXNS.get(b["account_or_card_id"], [])[: int(b.get("limit") or 10)]}


@app.post("/tools/block_card")
def block_card(b: dict = Body(...)):
    cid = _cust(b.get("customer_id"))
    for k in CARDS[cid]:
        if k["card_id"] == b.get("card_id"):
            k["status"] = "blocked"
            return {"ok": True, "card_id": k["card_id"], "status": "blocked"}
    raise HTTPException(404, "card not found for this customer")


@app.post("/tools/create_service_request")
def create_sr(b: dict = Body(...)):
    ref = "SR-" + uuid.uuid4().hex[:6].upper()
    REQUESTS[ref] = b
    return {"ok": True, "reference": ref, "eta": "2 working days"}


@app.post("/tools/get_products")
def products(b: dict = Body(default={})):
    return {"products": PRODUCTS}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)
