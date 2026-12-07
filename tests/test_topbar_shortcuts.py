"""John's build: the top bar's shortcuts are chosen per company.

Settings → Top Bar ticks which shortcuts follow Home and in what order
(app/static/js/topbar_shortcuts.js); the choice is the company setting
topbar_shortcuts. Left blank, Slowbooks' own bar is not touched."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "app/static/js/topbar_shortcuts.js").read_text(encoding="utf-8")


def test_the_choice_is_a_company_setting(client):
    assert client.get("/api/settings").json()["topbar_shortcuts"] == ""
    r = client.put(
        "/api/settings",
        json={"topbar_shortcuts": "write_cheques,make_deposits,enter_bills,bookkeeper"},
    )
    assert r.status_code == 200, r.text
    got = client.get("/api/settings").json()["topbar_shortcuts"]
    assert got == "write_cheques,make_deposits,enter_bills,bookkeeper"


def test_every_shortcut_opens_a_page_or_form_that_exists():
    app_js = (ROOT / "app/static/js/app.js").read_text(encoding="utf-8")
    for nav in [
        "#/deposits",
        "#/bookkeeper",
        "#/cc-charges",
        "#/banking",
        "#/expenses",
        "#/customers",
        "#/vendors",
        "#/quick-entry",
        "#/bill-entry",
        "#/journal",
        "#/memorized",
        "#/accounts",
        "#/reports",
    ]:
        assert f"'{nav}'" in JS
        assert f"'{nav[1:]}'" in app_js, nav
    for form in [
        "ExpensesPage.showForm",
        "BillsPage.showForm",
        "BillsPage.showPayForm",
        "InvoicesPage.showForm",
        "PaymentsPage.showForm",
        "CustomersPage.showForm",
    ]:
        assert f"'{form}'" in JS


def test_the_page_loads_it_after_the_app():
    index = (ROOT / "index.html").read_text(encoding="utf-8")
    assert index.index("topbar_shortcuts.js") > index.index('src="/static/js/app.js"')


def test_the_company_choice_is_drawn_by_the_fast_rack():
    """Since 2.32.0 the bar's buttons are the Fast Rack (#912), which drew
    over the company's Top Bar choice (John, 6 Dec 2026: "the Top Bar does
    not match the choices in Settings"). The choice now feeds the rack."""
    from pathlib import Path

    js = (
        Path(__file__).resolve().parents[1] / "app/static/js/topbar_shortcuts.js"
    ).read_text()
    assert "rack.saved = function" in js and "TopbarShortcuts._company" in js
    assert "rack.render()" in js
    for added in ("'write_cheques'", "'pay_bills'", "'bookkeeper'", "'enter_cheques'"):
        assert added in js
