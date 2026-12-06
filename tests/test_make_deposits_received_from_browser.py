"""John's build: Make Deposits' Received From, as QuickBooks has it. The box
takes a name from the customer and vendor lists, typed into and picked; a
name on neither list is set up there and then ("+ New Customer" / "+ New
Vendor", the name typed carried into the quick add). A saved deposit's name
that is on neither list stays as it was.

Reuses the contrast sweep's books and harness (tests/test_theme_contrast.py).
Skipped, as one module, where playwright or its Chromium is not installed.
"""

import pytest

pytest.importorskip("playwright.sync_api")

from tests.test_theme_contrast import (  # noqa: E402,F401  (the fixtures)
    _open,
    _visit,
    browser_fixture,
    company_fixture,
    settle,
)

FIRST_FROM = "#qbd-page tr.qbd-other .qbd-from-cell"


def _hide_splash(page):
    # the start-up splash sits over the page in this harness
    page.evaluate(
        "() => { const s = document.getElementById('splash'); if (s) s.classList.add('hidden'); }"
    )


def _choose(page, text):
    """The option of the open list whose words are `text`."""
    page.locator("#cbx-listbox [role=option]", has_text=text).first.click()


def _deposits(client):
    return client.get("/api/deposits?limit=50").json()


def test_received_from_lists_customers_and_vendors_and_sets_up_a_new_one(
    browser, company, client, seed_accounts
):
    assert client.post(
        "/api/vendors", json={"name": "Zephyr Holdings"}
    ).status_code in (200, 201)
    page, handled = _open(browser, company)
    try:
        _visit(page, handled, "#/deposits")
        _hide_splash(page)
        page.wait_for_selector(f"{FIRST_FROM} .cbx-input", timeout=5000)
        names = page.evaluate(
            f"""() => Array.from(document.querySelectorAll('{FIRST_FROM} select.qbd-from optgroup'))
                .map(g => g.label + ':' + g.children.length)"""
        )
        assert [n.split(":")[0] for n in names] == ["Customers", "Vendors"], names

        # a vendor on the list: typed into and picked
        box = page.locator(f"{FIRST_FROM} .cbx-input")
        box.click()
        box.fill("zephyr")
        _choose(page, "Zephyr Holdings")
        assert (
            page.evaluate(
                f"() => document.querySelector('{FIRST_FROM} select.qbd-from').selectedOptions[0].dataset.name"
            )
            == "Zephyr Holdings"
        )

        # a name on neither list: + New Customer, the name typed comes along
        box.click()
        box.fill("Quillfeather Ltd")
        _choose(page, "+ New Customer")
        panel = page.locator(f"{FIRST_FROM} .qbd-new-name")
        panel.wait_for(state="visible", timeout=3000)
        assert page.input_value(f"{FIRST_FROM} .qbd-new-input") == "Quillfeather Ltd"
        page.press(
            f"{FIRST_FROM} .qbd-new-input", "Enter"
        )  # adds the name, not the deposit
        panel.wait_for(state="hidden", timeout=5000)
        settle(page, handled)
        made = [
            c
            for c in client.get("/api/customers").json()
            if c["name"] == "Quillfeather Ltd"
        ]
        assert len(made) == 1
        assert (
            page.evaluate(
                f"() => document.querySelector('{FIRST_FROM} select.qbd-from').value"
            )
            == f"c:{made[0]['id']}"
        )

        # the deposit saves the name as the line's words
        page.evaluate(
            """(acct) => { const tr = document.querySelector('#qbd-page tr.qbd-other');
                const s = tr.querySelector('.qbd-acct'); s.value = String(acct);
                s.dispatchEvent(new Event('change', { bubbles: true }));
                const a = tr.querySelector('.qbd-amt'); a.value = '125.00';
                a.dispatchEvent(new Event('input', { bubbles: true })); }""",
            seed_accounts["4000"].id,
        )
        page.evaluate(
            "() => DepositsPage.qbSave(document.querySelector('#qbd-page form.qb-deposit'), 'close')"
        )
        settle(page, handled)
        dep = max(_deposits(client), key=lambda d: d["id"])
        detail = client.get(f"/api/deposits/{dep['id']}").json()
        # saved as the standard screen saves it: the customer itself
        assert [
            (ln["description"], ln["customer_id"]) for ln in detail["other_lines"]
        ] == [("Quillfeather Ltd", made[0]["id"])], detail["other_lines"]
    finally:
        page.close()


def test_a_saved_name_on_neither_list_stays_as_it_was(
    browser, company, client, seed_accounts
):
    r = client.post(
        "/api/deposits",
        json={
            "deposit_to_account_id": seed_accounts["1000"].id,
            "date": "2031-11-09",
            "other_lines": [
                {
                    "account_id": seed_accounts["4000"].id,
                    "amount": "900.00",
                    "received_from": "Someone Unlisted",
                    "memo": "Return HST",
                }
            ],
        },
    )
    assert r.status_code in (200, 201), r.text
    dep_id = r.json()["transaction_id"]
    page, handled = _open(browser, company)
    try:
        _visit(page, handled, "#/deposits")
        _hide_splash(page)
        page.evaluate(f"async () => {{ await DepositsPage.editDeposit({dep_id}); }}")
        page.wait_for_selector("#modal-body tr.qbd-other .cbx-input", timeout=5000)
        settle(page, handled)
        got = page.evaluate(
            """() => { const s = document.querySelector('#modal-body tr.qbd-other select.qbd-from');
                return [s.value, s.selectedOptions[0].dataset.name,
                        document.querySelector('#modal-body tr.qbd-other .cbx-input').value]; }"""
        )
        assert got == ["__kept__", "Someone Unlisted", "Someone Unlisted"], got
    finally:
        page.close()


def test_a_saved_deposit_moves_to_another_bank_from_deposit_to(
    browser, company, client, seed_accounts
):
    r = client.post(
        "/api/deposits",
        json={
            "deposit_to_account_id": seed_accounts["1000"].id,
            "date": "2031-11-09",
            "other_lines": [
                {"account_id": seed_accounts["4000"].id, "amount": "2300.00"}
            ],
        },
    )
    dep_id = r.json()["transaction_id"]
    savings = seed_accounts["1010"].id
    page, handled = _open(browser, company)
    try:
        _visit(page, handled, "#/deposits")
        _hide_splash(page)
        page.evaluate(f"async () => {{ await DepositsPage.editDeposit({dep_id}); }}")
        page.wait_for_selector("#modal-body tr.qbd-other .cbx-input", timeout=5000)
        assert not page.evaluate(
            "() => document.querySelector('#modal-body form.qb-deposit').bank.disabled"
        )
        page.evaluate(
            """(id) => { const s = document.querySelector('#modal-body form.qb-deposit').bank;
                s.value = String(id); s.dispatchEvent(new Event('change', { bubbles: true })); }""",
            savings,
        )
        page.evaluate(
            "() => DepositsPage.qbSave(document.querySelector('#modal-body form.qb-deposit'), 'close')"
        )
        settle(page, handled)
        assert client.get(f"/api/deposits/{dep_id}").json()["account_id"] == savings
    finally:
        page.close()
