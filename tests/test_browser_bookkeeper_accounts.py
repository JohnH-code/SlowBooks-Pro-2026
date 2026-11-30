"""John's build: the Bookkeeper inbox's Review window names accounts as the
Chart of Accounts does. A sub-account reads under its parent ("Office &
general: Cleaning") and sits with it in the list; an ampersand reads as one
("Office &amp; general" was escaped twice)."""

import json

import pytest

pytest.importorskip("playwright.sync_api")

from app.models.settings import Settings  # noqa: E402
from tests.test_bookkeeper_inbox import _sub_account  # noqa: E402
from tests.test_browser_grid import _open_at  # noqa: E402
from tests.test_theme_contrast import browser_fixture  # noqa: E402,F401


def test_review_shows_a_sub_account_under_its_parent_and_an_ampersand_once(
    browser, client, seed_accounts, tmp_path, TestSession
):
    f = tmp_path / "Bookkeeper"
    (f / "To review").mkdir(parents=True)
    with TestSession() as s:
        s.add(Settings(key="bookkeeper_folder", value=str(f)))
        s.commit()
    r = client.post("/api/vendors", json={"name": "Merry Maids"})
    assert r.status_code in (200, 201), r.text
    parent, cleaning = _sub_account(client)
    (f / "To review" / "visa.json").write_text(
        json.dumps(
            {
                "title": "Visa",
                "source": [],
                "items": [
                    {
                        "id": "1",
                        "kind": "expense",
                        "vendor": "Merry Maids",
                        "date": "2026-11-13",
                        "paid_from": "Credit Card",
                        "lines": [{"account": "Office & general: Cleaning", "amount": "182.65"}],
                    }
                ],
            }
        )
    )
    page, _ = _open_at(browser, client, "#/bookkeeper")
    assert page.is_visible("text=Office & general: Cleaning")  # the inbox's row
    page.get_by_role("button", name="Review").first.click()
    page.wait_for_selector(".bk-acct")
    texts = page.eval_on_selector(
        ".bk-acct", "s => Array.from(s.options).map(o => o.textContent)"
    )
    chosen = page.eval_on_selector(".bk-acct", "s => s.selectedOptions[0].textContent")
    assert chosen.endswith("Office & general: Cleaning")
    assert not any("&amp;" in t for t in texts)
    # the sub-account comes right after its parent
    i = next(n for n, t in enumerate(texts) if t.endswith("Office & general"))
    assert texts[i + 1].endswith("Office & general: Cleaning")
    page.close()


def test_an_account_the_chart_lacks_is_added_from_its_line_filled_in(
    browser, client, seed_accounts, tmp_path, TestSession
):
    f = tmp_path / "Bookkeeper"
    (f / "To review").mkdir(parents=True)
    with TestSession() as s:
        s.add(Settings(key="bookkeeper_folder", value=str(f)))
        s.commit()
    r = client.post("/api/vendors", json={"name": "Merry Maids"})
    assert r.status_code in (200, 201), r.text
    r = client.post(
        "/api/accounts", json={"name": "Office & general", "account_type": "expense"}
    )
    parent = r.json()["id"]
    (f / "To review" / "visa.json").write_text(
        json.dumps(
            {
                "title": "Visa",
                "source": [],
                "items": [
                    {
                        "id": "1",
                        "kind": "expense",
                        "vendor": "Merry Maids",
                        "date": "2026-11-13",
                        "paid_from": "Credit Card",
                        "lines": [
                            {"account": "Office & general: Cleaning", "amount": "182.65"},
                            {"account": "Office Supplies", "amount": "23.74"},
                        ],
                    }
                ],
            }
        )
    )
    page, _ = _open_at(browser, client, "#/bookkeeper")
    page.get_by_role("button", name="Review").first.click()
    page.wait_for_selector(".bk-acct")
    first = page.locator("#bk-lines tr.bk-line").first
    assert first.locator("select.bk-acct").input_value() == ""
    first.get_by_role("button", name="Add a new account").click()
    panel = page.locator(".aqa-panel")
    assert panel.locator(".aqa-name").input_value() == "Cleaning"
    assert panel.locator(".aqa-parent").input_value() == str(parent)
    panel.get_by_role("button", name="Add account").click()
    page.wait_for_selector(".aqa-panel", state="detached")
    accounts = client.get("/api/accounts").json()
    (made,) = [a for a in accounts if a["name"] == "Cleaning"]
    assert made["parent_id"] == parent
    assert first.locator("select.bk-acct").input_value() == str(made["id"])
    # the other line's list has it too, and its own choice is kept
    second = page.locator("#bk-lines tr.bk-line").nth(1).locator("select.bk-acct")
    assert second.input_value() != ""
    assert second.locator(f'option[value="{made["id"]}"]').count() == 1
    page.click("#modal button[type=submit]")
    page.wait_for_selector("text=Entered: Merry Maids")
    (e,) = client.get("/api/expenses").json()
    assert e["vendor_id"] and float(e["amount"]) == 206.39
    page.close()
