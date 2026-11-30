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
