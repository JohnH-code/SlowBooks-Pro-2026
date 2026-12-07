"""John's build: the top bar's buttons are 2.32.0's Fast Rack (#912).

John's own Settings → Top Bar (per company, setting topbar_shortcuts) was
retired on 6 Dec 2026 ("maybe we don't need the customization anymore").
topbar_shortcuts.js now adds the four buttons only his build had to the
rack's list, and copies a company's old choice into its Fast Rack once."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "app/static/js/topbar_shortcuts.js").read_text(encoding="utf-8")


def test_the_old_setting_is_still_read_for_the_carry_over(client):
    assert client.get("/api/settings").json()["topbar_shortcuts"] == ""
    r = client.put(
        "/api/settings", json={"topbar_shortcuts": "write_cheques,bookkeeper"}
    )
    assert r.status_code == 200, r.text
    r = client.put("/api/settings", json={"topbar_shortcuts": ""})
    assert r.status_code == 200, r.text
    assert client.get("/api/settings").json()["topbar_shortcuts"] == ""


def test_the_fast_rack_saves_a_list_with_johns_buttons(client):
    items = ["home", "write_cheques", "deposits", "enter_bill", "bookkeeper"]
    r = client.put("/api/preferences/fast_rack", json={"value": {"items": items}})
    assert r.status_code == 200, r.text
    assert client.get("/api/preferences/fast_rack").json()["value"]["items"] == items


def test_johns_four_buttons_join_the_rack_and_open_what_exists():
    app_js = (ROOT / "app/static/js/app.js").read_text(encoding="utf-8")
    for rid, how in [
        ("write_cheques", "#/expenses"),
        ("pay_bills", "BillsPage.showPayForm"),
        ("bookkeeper", "#/bookkeeper"),
        ("enter_cheques", "#/expenses"),
    ]:
        assert f"id: '{rid}'" in JS and f"target: '{how}'" in JS
        if how.startswith("#/"):
            assert f"'{how[1:]}'" in app_js, how
    assert "FastRack.CATALOG.push(item)" in JS


def test_the_old_choice_is_carried_over_once():
    assert "API.put('/preferences/' + FastRack.KEY" in JS
    assert "if (!FastRack.items)" in JS  # a rack already saved is kept
    assert "await TopbarShortcuts._rackLoad" in JS
    assert "API.put('/settings', { topbar_shortcuts: '' })" in JS
    # no Settings → Top Bar section any more
    assert "settings-topbar" not in JS and "SettingsPage.render" not in JS


def test_the_page_loads_it_after_the_rack_and_the_app():
    index = (ROOT / "index.html").read_text(encoding="utf-8")
    at = index.index("topbar_shortcuts.js")
    assert at > index.index('src="/static/js/app.js"')
    assert at > index.index("fast_rack.js")


def test_write_cheques_opens_what_the_banking_menu_opens():
    menubar = (ROOT / "app/static/js/menubar.js").read_text(encoding="utf-8")
    assert "['Write Cheques', '#/expenses']" in menubar
    assert "id: 'write_cheques', label: 'Write Cheques', kind: 'nav', target: '#/expenses'" in JS


def test_enter_bills_opens_what_the_vendors_menu_opens():
    menubar = (ROOT / "app/static/js/menubar.js").read_text(encoding="utf-8")
    assert "['Enter Bills', '#/bills']" in menubar
    assert "enter_bill: { label: 'Enter Bills', kind: 'nav', target: '#/bills'" in JS
