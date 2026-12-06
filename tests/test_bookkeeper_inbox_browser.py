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
