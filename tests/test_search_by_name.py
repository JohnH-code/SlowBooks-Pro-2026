"""John's build: the top search finds documents and cheques by the vendor's
or customer's name, as QuickBooks' Find does. A vendor's name finds its
bills, its cheques and its bill payments; a customer's name its invoices
and payments. A vendor or customer opens its own page, and a vendor also
offers Enter Cheques narrowed to its cheques (the list's Find box)."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _post(client, path, body):
    r = client.post(path, json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()


@pytest.fixture
def books(client, db_session, seed_accounts, seed_customer):
    from app.models.contacts import Vendor

    acct = seed_accounts
    vendor = Vendor(name="Northgate Lumber", is_active=True)
    other = Vendor(name="City Water", is_active=True)
    db_session.add_all([vendor, other])
    db_session.commit()
    cheque = _post(client, "/api/expenses", {
        "date": "2026-09-04", "vendor_id": vendor.id,
        "expense_account_id": acct["6000"].id, "paid_from_account_id": acct["1000"].id,
        "amount": "48.10", "reference": "1201", "memo": "Two-by-fours",
    })
    other_cheque = _post(client, "/api/expenses", {
        "date": "2026-09-05", "vendor_id": other.id,
        "expense_account_id": acct["6000"].id, "paid_from_account_id": acct["1000"].id,
        "amount": "22.00", "reference": "1202", "memo": "Water",
    })
    bill = _post(client, "/api/bills", {
        "vendor_id": vendor.id, "bill_number": "NL-77", "date": "2026-09-01",
        "lines": [{"account_id": acct["6000"].id, "description": "Studs", "quantity": 1, "rate": 300}],
    })
    pay = _post(client, "/api/bill-payments", {
        "vendor_id": vendor.id, "date": "2026-09-06", "amount": 90.0,
        "method": "check", "check_number": "1203", "pay_from_account_id": acct["1000"].id,
    })
    return {"vendor": vendor.id, "cheque": cheque["id"], "other": other_cheque["id"],
            "bill": bill["id"], "pay": pay["id"], "customer": seed_customer}


def test_a_vendor_name_finds_its_bills_and_cheques(client, books):
    r = client.get("/api/search", params={"q": "northgate"}).json()
    assert [v["id"] for v in r["vendors"]] == [books["vendor"]]
    assert [b["id"] for b in r["bills"]] == [books["bill"]]
    kinds = sorted(t["source_type"] for t in r["transactions"])
    assert kinds == ["bill_payment", "expense"]
    assert all(t["payee"] == "Northgate Lumber" for t in r["transactions"])


def test_another_vendors_cheques_are_not_found(client, books):
    r = client.get("/api/search", params={"q": "northgate"}).json()
    assert all(t["reference"] != "1202" for t in r["transactions"])


def test_a_customer_name_finds_its_invoices(client, books, seed_accounts):
    c = books["customer"]
    inv = _post(client, "/api/invoices", {
        "customer_id": c.id, "date": "2026-09-02",
        "lines": [{"description": "Work", "quantity": 1, "rate": 100}],
    })
    r = client.get("/api/search", params={"q": c.name[:6]}).json()
    assert inv["id"] in [i["id"] for i in r.get("invoices", [])]


def test_the_page_opens_the_vendors_page_and_its_cheques():
    js = (ROOT / "app/static/js/app.js").read_text(encoding="utf-8")
    assert "App.navigate('#/vendors/${Number(item.id)}')" in js
    assert "App.navigate('#/customers/${Number(item.id)}')" in js
    assert "All cheques to ${v.name}" in js
    assert "ExpensesPage._chequeFind = v.name" in js


def test_enter_cheques_has_a_find_box():
    js = (ROOT / "app/static/js/write_cheques.js").read_text(encoding="utf-8")
    assert 'id="cheques-find"' in js and "ExpensesPage.findCheques = function" in js
    body = js[js.index("ExpensesPage.findCheques = function"):]
    body = body[: body.index("\n    };")]
    assert "words.every" in body  # every word typed, in any column
