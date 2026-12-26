"""John's build: a line of the Bookkeeper inbox's statement review opens
on a double-click, as a register line does in QuickBooks, and once that
document is closed the review comes back, matched afresh against the books.

Reuses the contrast sweep's books and harness (tests/test_theme_contrast.py).
Skipped, as one module, where playwright or its Chromium is not installed.
"""

import json

import pytest

pytest.importorskip("playwright.sync_api")

from app.models.settings import Settings  # noqa: E402
from tests.test_dialog_contrast import OPEN  # noqa: E402
from tests.test_theme_contrast import (  # noqa: E402,F401  (the fixtures)
    _open,
    _visit,
    browser_fixture,
    company_fixture,
    settle,
)

REVIEW = "() => !!document.getElementById('bk-recon-review')"


def _expense(client, accts, vendor_id, day, amount):
    r = client.post(
        "/api/expenses",
        json={
            "date": day,
            "vendor_id": vendor_id,
            "paid_from_account_id": accts["1000"].id,
            "amount": amount,
            "lines": [{"account_id": accts["6400"].id, "amount": amount}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_a_reviewed_line_opens_and_the_review_comes_back_up_to_date(
    browser, company, client, db_session, seed_accounts, tmp_path
):
    folder = tmp_path / "Bookkeeper"
    (folder / "To review").mkdir(parents=True)
    db_session.add(Settings(key="bookkeeper_folder", value=str(folder)))
    db_session.commit()
    r = client.post("/api/vendors", json={"name": "Royal Bank"})
    assert r.status_code in (200, 201), r.text
    bank = r.json()["id"]
    # the month's fees kept as an estimate that the statement doesn't bear out
    guess = _expense(client, seed_accounts, bank, "2031-11-30", 37.00)
    item = {
        "id": "1",
        "kind": "reconciliation",
        "account": "Checking",
        "statement_date": "2031-11-30",
        "opening_balance": "0.00",
        "closing_balance": "-108.00",
        "lines": [{"date": "2031-11-30", "description": "Fees", "amount": "-108.00"}],
    }
    (folder / "To review" / "rbc.json").write_text(
        json.dumps({"title": "RBC", "source": [], "items": [item]})
    )

    page, handled = _open(browser, company)
    try:
        _visit(page, handled, "#/bookkeeper")
        # the start-up splash sits over the page in this harness
        page.evaluate(
            "() => { const s = document.getElementById('splash'); if (s) s.classList.add('hidden'); }"
        )
        page.evaluate("() => BookkeeperInbox.review('rbc.json', '1')")
        page.wait_for_function(REVIEW, timeout=5000)
        row = page.locator(f'#modal-body tr[data-link="#/expenses/{guess}"]')
        assert row.count() == 1
        assert "Not in the books: 2031-11-30 Fees -108.00" in page.inner_text(
            "#modal-body"
        )

        row.dblclick()
        page.wait_for_function(
            f"() => {OPEN[6:]} && !document.getElementById('bk-recon-review')",
            timeout=5000,
        )
        settle(page, handled)
        assert "37.00" in page.inner_text("#modal-body")

        # while it is open, the fee is entered as the statement has it
        _expense(client, seed_accounts, bank, "2031-11-30", 108.00)
        page.evaluate("() => closeModal()")
        page.wait_for_function(REVIEW, timeout=8000)
        settle(page, handled)
        text = page.inner_text("#modal-body")
        assert "Not in the books" not in text
        assert page.evaluate("() => (location.hash || '')") == "#/bookkeeper"
    finally:
        page.close()


def test_voiding_the_opened_line_comes_back_to_the_review(
    browser, company, client, db_session, seed_accounts, tmp_path
):
    folder = tmp_path / "Bookkeeper"
    (folder / "To review").mkdir(parents=True)
    db_session.add(Settings(key="bookkeeper_folder", value=str(folder)))
    db_session.commit()
    r = client.post("/api/vendors", json={"name": "Royal Bank"})
    bank = r.json()["id"]
    guess = _expense(client, seed_accounts, bank, "2031-11-30", 37.00)
    item = {
        "id": "1",
        "kind": "reconciliation",
        "account": "Checking",
        "statement_date": "2031-11-30",
        "opening_balance": "0.00",
        "closing_balance": "-108.00",
        "lines": [{"date": "2031-11-30", "description": "Fees", "amount": "-108.00"}],
    }
    (folder / "To review" / "rbc.json").write_text(
        json.dumps({"title": "RBC", "source": [], "items": [item]})
    )
    page, handled = _open(browser, company)
    page.on("dialog", lambda d: d.accept())  # Void's "are you sure"
    try:
        _visit(page, handled, "#/bookkeeper")
        page.evaluate(
            "() => { const s = document.getElementById('splash'); if (s) s.classList.add('hidden'); }"
        )
        page.evaluate("() => BookkeeperInbox.review('rbc.json', '1')")
        page.wait_for_function(REVIEW, timeout=5000)
        page.locator(f'#modal-body tr[data-link="#/expenses/{guess}"]').dblclick()
        page.wait_for_function(
            "() => !document.getElementById('bk-recon-review') && "
            "!!document.querySelector('#modal-body .btn-danger')",
            timeout=5000,
        )
        page.click("#modal-body .btn-danger")  # Void
        page.wait_for_function(REVIEW, timeout=8000)
        settle(page, handled)
        assert page.evaluate("() => location.hash") == "#/bookkeeper"
        text = page.inner_text("#modal-body")
        # the $37.00 and its void, both outstanding now
        assert text.count("37.00") >= 2, text
    finally:
        page.close()


def test_a_prepared_deposit_is_reviewed_and_entered(
    browser, company, client, db_session, seed_accounts, tmp_path
):
    """18 Dec 2026: ASH's transfers in from Alison St Hill, prepared as
    deposit items; Review, then Enter, saves the deposit through /deposits
    with the statement attached, and it is in the bank's register."""
    folder = tmp_path / "Bookkeeper"
    (folder / "To review").mkdir(parents=True)
    db_session.add(Settings(key="bookkeeper_folder", value=str(folder)))
    db_session.commit()
    r = client.post("/api/vendors", json={"name": "Alison St Hill"})
    assert r.status_code in (200, 201), r.text
    (folder / "To review" / "RBC Oct.pdf").write_bytes(b"%PDF-1.4 statement")
    item = {
        "id": "6", "kind": "deposit", "deposit_to": "Checking",
        "received_from": "Alison St Hill", "date": "2031-10-26",
        "reference": "Online transfer 3143", "memo": "Online transfer received",
        "lines": [{"account": "Loan Payable", "amount": "200.00", "memo": ""}],
        "attach": True, "questions": [],
    }
    (folder / "To review" / "rbc.json").write_text(
        json.dumps({"title": "RBC", "source": ["RBC Oct.pdf"], "items": [item]})
    )
    page, handled = _open(browser, company)
    try:
        _visit(page, handled, "#/bookkeeper")
        page.evaluate(
            "() => { const s = document.getElementById('splash'); if (s) s.classList.add('hidden'); }"
        )
        assert "Deposit from Alison St Hill" in page.inner_text("#page-content")
        page.evaluate("() => BookkeeperInbox.review('rbc.json', '6')")
        page.wait_for_function("() => !!document.getElementById('bk-received')", timeout=5000)
        settle(page, handled)
        assert page.evaluate("() => document.getElementById('bk-to').value") == str(
            seed_accounts["1000"].id
        )
        assert page.evaluate("() => document.getElementById('bk-received').value").startswith("v:")
        assert "$200.00" in page.inner_text("#bk-total")
        page.evaluate("() => document.querySelector('#modal-body button[type=submit]').click()")
        page.wait_for_function(
            "() => !(BookkeeperInbox._files || []).some(f => (f.items || []).length)",
            timeout=8000,
        )
        settle(page, handled)
    finally:
        page.close()
    month = next((folder / "Done").iterdir())
    kept = json.loads((month / "rbc.json").read_text())
    entered = kept["items"][0]["entered"]
    assert entered["type"] == "deposit"
    tid = entered["id"]
    reg = client.get(
        f"/api/banking/check-register?account_id={seed_accounts['1000'].id}"
    ).json()
    (row,) = [e for e in reg["entries"] if e.get("transaction_id") == tid]
    assert float(row["deposit"]) == 200.0, row
    files = client.get(f"/api/attachments/deposit/{tid}").json()
    assert [f["filename"] for f in files] == ["RBC Oct.pdf"]


def test_an_expense_to_a_customer_is_entered_with_the_customer_as_payee(
    browser, company, client, db_session, seed_accounts, tmp_path
):
    from app.models.contacts import Vendor
    from app.models.transactions import Transaction

    folder = tmp_path / "Bookkeeper"
    (folder / "To review").mkdir(parents=True)
    db_session.add(Settings(key="bookkeeper_folder", value=str(folder)))
    db_session.commit()
    r = client.post("/api/customers", json={"name": "Alderella Holdings Inc."})
    assert r.status_code in (200, 201), r.text
    item = {"id": "1", "kind": "expense", "vendor": "Alderella Holdings Inc.",
            "date": "2031-10-20", "paid_from": "Checking", "memo": "Online transfer",
            "lines": [{"account": "Loan Payable", "amount": "500.00"}], "attach": False}
    (folder / "To review" / "rbc.json").write_text(
        json.dumps({"title": "RBC", "source": [], "items": [item]})
    )
    page, handled = _open(browser, company)
    try:
        _visit(page, handled, "#/bookkeeper")
        page.evaluate(
            "() => { const s = document.getElementById('splash'); if (s) s.classList.add('hidden'); }"
        )
        page.evaluate("() => BookkeeperInbox.review('rbc.json', '1')")
        page.wait_for_function("() => !!document.getElementById('bk-payee')", timeout=5000)
        assert page.evaluate("() => !document.getElementById('bk-vendor')")
        page.evaluate("() => document.querySelector('#modal-body button[type=submit]').click()")
        page.wait_for_function(
            "() => !(BookkeeperInbox._files || []).some(f => (f.items || []).length)",
            timeout=8000,
        )
        settle(page, handled)
    finally:
        page.close()
    db_session.expire_all()
    txn = db_session.query(Transaction).filter_by(description="Expense: Alderella Holdings Inc.").one()
    assert txn.vendor_id is None
    assert db_session.query(Vendor).filter(Vendor.name.like("Alderella%")).count() == 0


def test_a_ready_item_is_entered_from_its_row_without_opening_it(
    browser, company, client, db_session, seed_accounts, tmp_path
):
    """John, 26 Dec 2026: a ready item has its own Enter beside Review; an
    item with a question has Review only."""
    from app.models.transactions import Transaction

    folder = tmp_path / "Bookkeeper"
    (folder / "To review").mkdir(parents=True)
    db_session.add(Settings(key="bookkeeper_folder", value=str(folder)))
    db_session.commit()
    r = client.post("/api/vendors", json={"name": "Merry Maids"})
    assert r.status_code in (200, 201), r.text
    ready = {"id": "1", "kind": "expense", "vendor": "Merry Maids", "date": "2031-10-20",
             "paid_from": "Checking", "memo": "Cleaning",
             "lines": [{"account": "Office Supplies", "amount": "206.39"}], "attach": False}
    asked = dict(ready, id="2", questions=["Is this right?"])
    (folder / "To review" / "card.json").write_text(
        json.dumps({"title": "Card", "source": [], "items": [ready, asked]})
    )
    page, handled = _open(browser, company)
    try:
        _visit(page, handled, "#/bookkeeper")
        page.evaluate(
            "() => { const s = document.getElementById('splash'); if (s) s.classList.add('hidden'); }"
        )
        buttons = page.evaluate(
            """() => [...document.querySelectorAll('button[data-item]')]
                 .map(b => b.dataset.item + ':' + b.textContent.trim())"""
        )
        assert "1:Enter" in buttons and "1:Review" in buttons
        assert "2:Review" in buttons and "2:Enter" not in buttons
        page.evaluate("() => document.querySelector('button[data-item=\"1\"]').click()")
        page.wait_for_function(
            "() => (BookkeeperInbox._files || []).every(f => !(f.items || []).some(i => String(i.id) === '1'))",
            timeout=8000,
        )
        assert not page.evaluate("() => !!document.getElementById('bk-lines')")  # never opened
        settle(page, handled)
    finally:
        page.close()
    db_session.expire_all()
    assert db_session.query(Transaction).filter_by(description="Expense: Merry Maids").count() == 1
