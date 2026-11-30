"""John's build: a vendor the books don't have yet is added from the
Bookkeeper inbox's Review window. The agent names the vendor as on the
statement; when the books have no such vendor, Review opens "+ New Vendor"
with that name filled in, and Enter adds the vendor and then enters the
charge. Before, the Vendor box listed only vendors already in the books, so
a new one meant leaving the review, adding it under Vendors and coming
back."""

import json

import pytest

pytest.importorskip("playwright.sync_api")

from app.models.contacts import Vendor  # noqa: E402
from app.models.settings import Settings  # noqa: E402
from tests.test_browser_grid import _open_at  # noqa: E402
from tests.test_theme_contrast import browser_fixture  # noqa: E402,F401


@pytest.fixture
def folder(tmp_path, TestSession):
    f = tmp_path / "Bookkeeper"
    (f / "To review").mkdir(parents=True)
    with TestSession() as s:
        s.add(Settings(key="bookkeeper_folder", value=str(f)))
        s.commit()
    (f / "To review" / "Amex.pdf").write_bytes(b"%PDF-1.4 statement")
    (f / "To review" / "amex.json").write_text(
        json.dumps(
            {
                "title": "American Express statement",
                "source": ["Amex.pdf"],
                "items": [
                    {
                        "id": "1",
                        "kind": "expense",
                        "vendor": "Tin Cup Grill",
                        "date": "2026-10-12",
                        "paid_from": "Credit Card",
                        "lines": [{"account": "Office Supplies", "amount": "42.50"}],
                        "questions": [
                            "New vendor: add Tin Cup Grill in Slowbooks, or pick an existing one."
                        ],
                    }
                ],
            }
        )
    )
    return f


def _review(browser, client):
    page, _ = _open_at(browser, client, "#/bookkeeper")
    page.get_by_role("button", name="Review").first.click()
    page.wait_for_selector("#bk-vendor")
    return page


def test_review_offers_the_statements_vendor_as_a_new_one_and_enter_adds_it(
    browser, client, seed_accounts, folder, TestSession
):
    page = _review(browser, client)
    assert page.eval_on_selector("#bk-vendor", "s => s.value") == "__new__"
    assert page.is_visible("#bk-vendor-new")
    assert page.input_value("#bk-vendor-new-name") == "Tin Cup Grill"
    page.click("#modal button[type=submit]")
    page.wait_for_selector("text=Entered: Tin Cup Grill")
    with TestSession() as s:
        (v,) = s.query(Vendor).filter(Vendor.name == "Tin Cup Grill").all()
    (e,) = client.get("/api/expenses").json()
    assert e["vendor_id"] == v.id and float(e["amount"]) == 42.50
    # the inbox has it as entered: nothing left to review
    assert client.get("/api/bookkeeper/inbox").json()["files"] == []
    page.close()


def test_a_vendor_the_books_have_is_picked_and_nothing_is_added(
    browser, client, seed_accounts, folder, TestSession
):
    r = client.post("/api/vendors", json={"name": "Tin Cup Grill"})
    assert r.status_code in (200, 201), r.text
    vid = r.json()["id"]
    page = _review(browser, client)
    assert page.eval_on_selector("#bk-vendor", "s => s.value") == str(vid)
    assert not page.is_visible("#bk-vendor-new")
    page.close()


def test_nothing_is_added_when_the_rest_of_the_form_is_not_in_order(
    browser, client, seed_accounts, folder, TestSession
):
    page = _review(browser, client)
    page.fill("#bk-date", "")
    page.click("#modal button[type=submit]")
    page.wait_for_selector("text=Enter the date.")
    with TestSession() as s:
        assert s.query(Vendor).filter(Vendor.name == "Tin Cup Grill").count() == 0
    page.close()
