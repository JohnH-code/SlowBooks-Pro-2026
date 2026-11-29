"""John's build: a QuickBooks-style menu bar across the top.

File, Company, Customers, Vendors, Employees, Banking, Reports, Lists, View
and Help above the shortcut bar, in place of the sidebar; View → Side Bar
(or Settings → Sidebar) puts the sidebar back, kept per computer. A page
the sidebar hides is left out of the menus, and a page opens the way its
sidebar item does."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "app/static/js/menubar.js").read_text(encoding="utf-8")


def test_the_page_loads_the_menu_bar():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert '<script src="/static/js/menubar.js"></script>' in html


def test_the_quickbooks_menus_in_order():
    order = ["'File'", "'Company'", "'Customers'", "'Vendors'", "'Employees'",
             "'Banking'", "'Reports'", "'Lists'", "'View'", "'Help'"]
    at = [JS.index(f"[{m}, [") for m in order]
    assert at == sorted(at)


def test_every_sidebar_page_is_in_a_menu():
    import re

    html = (ROOT / "index.html").read_text(encoding="utf-8")
    side = html[html.index('id="sidebar"'): html.index("</nav>", html.index('id="sidebar"'))]
    routes = set(re.findall(r'href="(#/[^"]*)"', side))
    # left out at John's choice: Bill Quick Entry
    missing = [r for r in routes if f"'{r}'" not in JS and r not in ("#/bill-entry",)]
    assert missing == []


def test_the_choice_is_per_computer_and_not_a_company_setting():
    assert "localStorage.setItem(MenuBar.KEY" in JS
    assert 'form="menu-mode-not-saved"' in JS
    assert "navigator.webdriver" in JS  # browser tests keep the sidebar


def test_hidden_pages_are_left_out():
    body = JS[JS.index("_shown(item)"): JS.index("_PAGES()")]
    assert "li.hidden" in body


sync_api = pytest.importorskip("playwright.sync_api")

from tests.test_browser_register_date import _Ledger, _ledger_page  # noqa: E402
from tests.test_theme_contrast import browser_fixture  # noqa: E402,F401  (the fixture)


def test_the_menu_bar_in_the_page(browser):
    page = _ledger_page(browser, _Ledger(), "#/banking/1")
    try:
        page.wait_for_selector("#menubar", state="attached")
        assert page.evaluate("MenuBar.mode()") == "side"  # a browser test
        assert page.is_visible("#sidebar") and not page.is_visible("#menubar")
        page.evaluate("MenuBar.setMode('top')")
        assert page.is_visible("#menubar") and not page.is_visible("#sidebar")
        page.click("#menubar .mb-title:text-is('Banking')")
        items = page.eval_on_selector_all("#menubar .mb-menu .mb-item", "b => b.map(x => x.textContent)")
        assert items[:4] == ["Write Cheques", "Make Deposits", "Enter Credit Card Charges", "Reconcile…"]
        # the keyboard: Right moves to Reports, opened; Escape closes, back on its title
        page.keyboard.press("ArrowRight")
        assert page.evaluate("MenuBar._open") == 6
        page.keyboard.press("Escape")
        assert page.evaluate("MenuBar._open") is None
        assert page.evaluate("document.activeElement.textContent") == "Reports"
        # a page hidden in the sidebar is left out of the menu
        page.evaluate("document.querySelector('#sidebar .nav-link[data-page=\"bank-rules\"]').closest('li').hidden = true")
        page.click("#menubar .mb-title:text-is('Banking')")
        items = page.eval_on_selector_all("#menubar .mb-menu .mb-item", "b => b.map(x => x.textContent)")
        assert "Bank Rules" not in items
        page.click("#menubar .mb-item:has-text('Write Cheques')")
        page.wait_for_function("() => location.hash.startsWith('#/expenses')")
        # View → Side Bar, kept
        page.click("#menubar .mb-title:text-is('View')")
        page.click("#menubar .mb-item:has-text('Side Bar')")
        assert page.is_visible("#sidebar") and not page.is_visible("#menubar")
        assert page.evaluate("localStorage.getItem('slowbooks.menuMode')") == "side"
        # the way back, at the top of the sidebar
        page.click("#use-menubar")
        assert page.is_visible("#menubar") and not page.is_visible("#sidebar")
    finally:
        page.close()


def test_reconcile_asks_which_account_then_begins():
    body = JS[JS.index("async reconcile()"): JS.index("// Settings → Sidebar")]
    assert "/banking/overview" in body and "menubar-reconcile-account" in body
    assert "BankingPage.startReconcile(id)" in body
