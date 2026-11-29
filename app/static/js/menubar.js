/**
 * A menu bar across the top, as QuickBooks Desktop has (John's build).
 *
 * File, Company, Customers, Vendors, Employees, Banking, Reports, Lists,
 * View and Help along the top of the window, above the shortcut bar (the
 * QuickBooks icon bar), in place of the sidebar. View → Side Bar puts the
 * sidebar back; the choice is kept per computer. Settings → Sidebar has
 * the same choice.
 *
 * The menus are built from the sidebar each time one opens, so a page the
 * sidebar hides (Settings → Sidebar, the company's kind, the sign-in's
 * role) is left out here too, and a page opens the way its sidebar item
 * does: in the desktop app, in a window of its own. Forms (Write Cheques,
 * Enter Bills, …) open over the page, as from the shortcut bar.
 *
 * The keyboard: Tab reaches the bar; Left and Right move along it, Down,
 * Enter or Space open a menu, Up and Down move in it, Enter chooses,
 * Escape closes. In a browser test (navigator.webdriver) the sidebar stays
 * unless the bar is asked for, so the sidebar's own tests are unchanged.
 */
const MenuBar = {
    KEY: 'slowbooks.menuMode',

    // [label, what it does, the sidebar page it belongs to (hidden with it)]
    //   '#/…'          a page (as its sidebar item opens it)
    //   'Page.method'  a form, as the shortcut bar opens it
    //   'click:#id'    a button in the top bar
    //   'mode:top|side' the View choice
    //   '-'            a separator
    MENUS: [
        ['File', [
            ['Switch Company…', 'CompaniesPage.switchCompany', 'companies'],
            ['Companies', '#/companies'],
            '-',
            ['Migrate Data', '#/migrate'],
            ['Interoperability (IIF)', '#/iif'],
            ['CSV Import/Export', '#/csv'],
            '-',
            ['Sign Out', 'click:#logout-btn'],
        ]],
        ['Company', [
            ['Home', '#/'],
            ['Chart of Accounts', '#/accounts'],
            // one item (John): the journal list, with its new-entry button
            ['Make General Journal Entries', '#/journal'],
            '-',
            ['Bookkeeper Inbox', '#/bookkeeper'],
            '-',
            ['Classes', '#/classes'],
            ['Budgets', '#/budgets'],
            ['Fixed Assets', '#/fixed-assets'],
            ['Opening Balances', '#/opening-balances'],
            ['Releases from Restriction', '#/releases'],
            ['Functional Allocations', '#/functional-allocations'],
            '-',
            ['Settings', '#/settings'],
            ['Audit Log', '#/audit'],
        ]],
        ['Customers', [
            ['Customer Center', '#/customers'],
            '-',
            // one item each (John): the list, with its own "+ New" button
            ['Create Invoices', '#/invoices'],
            ['Quick Entry', '#/quick-entry'],
            ['Enter Sales Receipts', '#/sales-receipts'],
            ['Create Estimates', '#/estimates'],
            '-',
            ['Receive Payments', '#/payments'],
            ['Batch Payments', '#/batch-payments'],
            ['Create Credit Memos/Refunds', '#/credit-memos'],
            '-',
            ['Collections', '#/collections'],
            ['Recurring Invoices', '#/recurring'],
            ['In-Kind Gifts', '#/in-kind-gifts'],
            ['Jobs', '#/jobs'],
        ]],
        ['Vendors', [
            ['Vendor Center', '#/vendors'],
            '-',
            // one item (John): the bill list, with its Enter Bill button;
            // Bill Quick Entry left out of the menus (still in the sidebar)
            ['Enter Bills', '#/bills'],
            ['Pay Bills…', 'BillsPage.showPayForm', 'bills'],
            '-',
            ['Purchase Orders', '#/purchase-orders'],
            ['Vendor Credits', '#/vendor-credits'],
            ['Job Costs', '#/job-costs'],
        ]],
        ['Employees', [
            ['Employee Center', '#/employees'],
            ['Payroll', '#/payroll'],
            '-',
            ['Onboarding', '#/hr/onboarding'],
            ['Time Entries', '#/hr/time-entries'],
            ['Time Off', '#/hr/pto'],
            ['Benefits', '#/hr/benefits'],
            ['Garnishments', '#/hr/deductions'],
            ['Tax Forms', '#/hr/tax-forms'],
        ]],
        ['Banking', [
            // one item (John): the cheque list, with its Write Cheque button
            // and Find box; the form itself is on the shortcut bar
            ['Write Cheques', '#/expenses'],
            ['Make Deposits', '#/deposits'],
            ['Enter Credit Card Charges', '#/cc-charges'],
            '-',
            ['Reconcile…', 'MenuBar.reconcile', 'banking'],
            ['Bank Accounts (Registers)', '#/banking'],
            ['Bank Rules', '#/bank-rules'],
        ]],
        ['Reports', [
            ['Report Center', '#/reports'],
            '-',
            ['Profit & Loss', '#/reports/profit-loss', 'reports'],
            ['Profit & Loss Detail', '#/reports/profit-loss-detail', 'reports'],
            ['Balance Sheet', '#/reports/balance-sheet', 'reports'],
            ['Trial Balance', '#/reports/trial-balance', 'reports'],
            ['General Ledger', '#/reports/general-ledger', 'reports'],
            ['Cash Flow', '#/reports/cash-flow', 'reports'],
            '-',
            ['A/R Aging', '#/reports/ar-aging', 'reports'],
            ['Income by Customer', '#/reports/income-by-customer', 'reports'],
            ['A/P Aging', '#/reports/ap-aging', 'reports'],
            ['Sales by Item', '#/reports/sales-by-item', 'reports'],
            ['Purchases by Item', '#/reports/purchases-by-item', 'reports'],
            '-',
            ['GST/HST Return', '#/reports/gst-hst-return', 'reports'],
            ['Sales Tax', '#/reports/sales-tax', 'reports'],
            ['Tax Reports', '#/tax'],
            ['Closing Date Exceptions', '#/reports/closing-date-exceptions', 'reports'],
            ['Reconciliation Reports', '#/reports/reconciliation-reports', 'reports'],
            '-',
            ['Analytics & AI', '#/analytics'],
        ]],
        ['Lists', [
            ['Chart of Accounts', '#/accounts'],
            ['Items & Services', '#/items'],
            ['Customers', '#/customers'],
            ['Vendors', '#/vendors'],
            ['Employees', '#/employees'],
            ['Classes', '#/classes'],
            ['Memorized Transactions', '#/memorized'],
            ['Reseller Permits', '#/reseller-permits'],
        ]],
        ['View', [
            ['Menu Bar Across the Top', 'mode:top'],
            ['Side Bar', 'mode:side'],
        ]],
        ['Help', [
            ['About Slowbooks Pro', 'click:#about-btn'],
            ['Contact Support…', 'click:#support-btn'],
        ]],
    ],

    mode() {
        let m = null;
        try { m = localStorage.getItem(MenuBar.KEY); } catch (e) { /* default */ }
        if (m === 'top' || m === 'side') return m;
        return (typeof navigator !== 'undefined' && navigator.webdriver) ? 'side' : 'top';
    },

    setMode(m) {
        try { localStorage.setItem(MenuBar.KEY, m); } catch (e) { /* this page load only */ }
        MenuBar.apply(m);
        const pick = document.querySelector(`input[name="menu-mode"][value="${m}"]`);
        if (pick) pick.checked = true;
    },

    apply(m) {
        const top = m === 'top';
        document.body.classList.toggle('menubar-mode', top);
        const bar = document.getElementById('menubar');
        if (bar) bar.hidden = !top;
        if (!top) MenuBar.close();
        if (window.SlowbooksTopbar && SlowbooksTopbar.fit) SlowbooksTopbar.fit();
    },

    // the sidebar's link for a page, and whether the sidebar hides it
    _link(page, route) {
        if (page) return document.querySelector(`#sidebar .nav-link[data-page="${page}"]`);
        return route ? document.querySelector(`#sidebar a.nav-link[href="${route}"]`) : null;
    },

    _shown(item) {
        const [, how, page] = item;
        if (how.startsWith('#/') || page) {
            const link = MenuBar._link(page, how.startsWith('#/') ? how : null);
            if (link) {
                const li = link.closest('li');
                if (li && li.hidden) return false;
            } else if (how.startsWith('#/') && !page) {
                // a page with no sidebar item of its own (a report): shown
            }
        }
        if (!how.startsWith('#/') && !how.startsWith('click:') && !how.startsWith('mode:')) {
            return !!MenuBar._target(how);
        }
        if (how.startsWith('click:')) return !!document.querySelector(how.slice(6));
        return true;
    },

    _PAGES() {
        const p = {};
        const add = (name, obj) => { if (obj) p[name] = obj; };
        add('ExpensesPage', typeof ExpensesPage !== 'undefined' ? ExpensesPage : null);
        add('BillsPage', typeof BillsPage !== 'undefined' ? BillsPage : null);
        add('InvoicesPage', typeof InvoicesPage !== 'undefined' ? InvoicesPage : null);
        add('PaymentsPage', typeof PaymentsPage !== 'undefined' ? PaymentsPage : null);
        add('SalesReceiptsPage', typeof SalesReceiptsPage !== 'undefined' ? SalesReceiptsPage : null);
        add('EstimatesPage', typeof EstimatesPage !== 'undefined' ? EstimatesPage : null);
        add('CreditMemosPage', typeof CreditMemosPage !== 'undefined' ? CreditMemosPage : null);
        add('JournalPage', typeof JournalPage !== 'undefined' ? JournalPage : null);
        add('CompaniesPage', typeof CompaniesPage !== 'undefined' ? CompaniesPage : null);
        add('MenuBar', MenuBar);
        return p;
    },

    _target(how) {
        const [page, method] = how.split('.');
        const obj = MenuBar._PAGES()[page];
        return obj && typeof obj[method] === 'function' ? [obj, method] : null;
    },

    run(item) {
        const [label, how, page] = item;
        MenuBar.close();
        if (how.startsWith('mode:')) { MenuBar.setMode(how.slice(5)); return; }
        if (how.startsWith('click:')) { const b = document.querySelector(how.slice(6)); if (b) b.click(); return; }
        if (how.startsWith('#/')) {
            // as its sidebar item opens it (its own window, in the desktop app)
            const link = page ? null : MenuBar._link(null, how);
            if (link) { link.click(); return; }
            if (how !== '#/' && typeof PageWindows !== 'undefined' && PageWindows.api && PageWindows.api()) {
                PageWindows.open(how, label).then(ok => { if (!ok) App.navigate(how); });
                return;
            }
            App.navigate(how);
            return;
        }
        const t = MenuBar._target(how);
        if (t) t[0][t[1]]();
    },

    render() {
        if (document.getElementById('menubar')) return;
        const app = document.getElementById('app');
        const topbar = document.getElementById('topbar');
        if (!app || !topbar) return;
        const bar = document.createElement('nav');
        bar.id = 'menubar';
        bar.setAttribute('aria-label', 'Menu bar');
        const ul = document.createElement('ul');
        ul.setAttribute('role', 'menubar');
        ul.setAttribute('aria-label', 'Menus');
        MenuBar.MENUS.forEach(([title], i) => {
            const li = document.createElement('li');
            li.setAttribute('role', 'none');
            const b = document.createElement('button');
            b.type = 'button';
            b.className = 'mb-title';
            b.textContent = title;
            b.dataset.menu = String(i);
            b.setAttribute('role', 'menuitem');
            b.setAttribute('aria-haspopup', 'true');
            b.setAttribute('aria-expanded', 'false');
            b.tabIndex = i === 0 ? 0 : -1;
            b.addEventListener('click', () => (MenuBar._open === i ? MenuBar.close() : MenuBar.open(i, false)));
            b.addEventListener('mouseenter', () => { if (MenuBar._open != null && MenuBar._open !== i) MenuBar.open(i, false); });
            b.addEventListener('keydown', e => MenuBar._titleKey(e, i));
            li.appendChild(b);
            ul.appendChild(li);
        });
        bar.appendChild(ul);
        app.insertBefore(bar, topbar);
        document.addEventListener('mousedown', e => {
            if (MenuBar._open != null && !e.target.closest('#menubar')) MenuBar.close();
        }, true);
        window.addEventListener('blur', () => MenuBar.close());
        window.addEventListener('hashchange', () => MenuBar.close());
    },

    _titles() { return [...document.querySelectorAll('#menubar .mb-title')]; },

    open(i, focusFirst = true) {
        MenuBar.close(false);
        const title = MenuBar._titles()[i];
        if (!title) return;
        const [, items] = MenuBar.MENUS[i];
        const list = document.createElement('ul');
        list.className = 'mb-menu';
        list.setAttribute('role', 'menu');
        list.setAttribute('aria-label', MenuBar.MENUS[i][0]);
        const mode = MenuBar.mode();
        let lastSep = true;
        items.forEach(item => {
            if (item === '-') {
                if (lastSep) return;
                const sep = document.createElement('li');
                sep.setAttribute('role', 'separator');
                sep.className = 'mb-sep';
                list.appendChild(sep);
                lastSep = true;
                return;
            }
            if (!MenuBar._shown(item)) return;
            const li = document.createElement('li');
            li.setAttribute('role', 'none');
            const b = document.createElement('button');
            b.type = 'button';
            b.className = 'mb-item';
            b.tabIndex = -1;
            const how = item[1];
            if (how.startsWith('mode:')) {
                b.setAttribute('role', 'menuitemradio');
                b.setAttribute('aria-checked', how.slice(5) === mode ? 'true' : 'false');
                b.textContent = (how.slice(5) === mode ? '✓ ' : ' ') + item[0];
            } else {
                b.setAttribute('role', 'menuitem');
                b.textContent = item[0];
            }
            b.addEventListener('click', () => MenuBar.run(item));
            b.addEventListener('keydown', e => MenuBar._itemKey(e, i));
            li.appendChild(b);
            list.appendChild(li);
            lastSep = false;
        });
        if (list.lastElementChild && list.lastElementChild.classList.contains('mb-sep')) list.lastElementChild.remove();
        title.parentElement.appendChild(list);
        title.setAttribute('aria-expanded', 'true');
        title.classList.add('open');
        MenuBar._open = i;
        if (focusFirst) {
            const first = list.querySelector('.mb-item');
            if (first) first.focus();
        } else {
            title.focus();
        }
    },

    close(refocus) {
        const i = MenuBar._open;
        document.querySelectorAll('#menubar .mb-menu').forEach(m => m.remove());
        MenuBar._titles().forEach(t => { t.setAttribute('aria-expanded', 'false'); t.classList.remove('open'); });
        MenuBar._open = null;
        if (refocus && i != null) { const t = MenuBar._titles()[i]; if (t) t.focus(); }
    },

    _move(i, step, openIt) {
        const titles = MenuBar._titles();
        const n = (i + step + titles.length) % titles.length;
        titles.forEach((t, k) => { t.tabIndex = k === n ? 0 : -1; });
        if (openIt) MenuBar.open(n); else titles[n].focus();
    },

    _titleKey(e, i) {
        if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
            e.preventDefault();
            MenuBar._move(i, e.key === 'ArrowRight' ? 1 : -1, MenuBar._open != null);
        } else if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            MenuBar.open(i);
        } else if (e.key === 'Escape') {
            MenuBar.close(true);
        }
    },

    _itemKey(e, i) {
        const items = [...e.target.closest('.mb-menu').querySelectorAll('.mb-item')];
        const k = items.indexOf(e.target);
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            const n = (k + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
            items[n].focus();
        } else if (e.key === 'Home' || e.key === 'End') {
            e.preventDefault();
            items[e.key === 'Home' ? 0 : items.length - 1].focus();
        } else if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
            e.preventDefault();
            MenuBar._move(i, e.key === 'ArrowRight' ? 1 : -1, true);
        } else if (e.key === 'Escape') {
            e.preventDefault();
            MenuBar.close(true);
        } else if (e.key === 'Tab') {
            MenuBar.close();
        }
    },

    // Banking → Reconcile…, as QuickBooks: choose the bank or card account,
    // then its register opens with Begin Reconciliation over it (the
    // statement date and ending balance), where each account's Reconcile
    // button has always been.
    async reconcile() {
        let accounts;
        try { accounts = await API.get('/banking/overview'); } catch (err) { toast(err.message, 'error'); return; }
        accounts = (accounts || []).filter(a => a.bank_kind === 'bank' || a.bank_kind === 'credit_card');
        if (!accounts.length) { toast('There are no bank or card accounts to reconcile.', 'error'); return; }
        const opts = accounts.map(a => `<option value="${Number(a.account_id)}">${escapeHtml(a.name)}${a.bank_kind === 'credit_card' ? ' (card)' : ''}${a.last_reconciled ? ` · reconciled through ${escapeHtml(formatDate(a.last_reconciled))}` : ' · never reconciled'}</option>`).join('');
        openModal('Reconcile', `
            <form id="menubar-reconcile" onsubmit="event.preventDefault(); MenuBar._reconcileGo(this.account.value)">
                <div class="form-group"><label for="menubar-reconcile-account">Account</label>
                    <select id="menubar-reconcile-account" name="account" autofocus>${opts}</select></div>
                <div class="form-actions">
                    <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
                    <button type="submit" class="btn btn-primary">Continue</button>
                </div>
            </form>`);
    },

    async _reconcileGo(id) {
        id = Number(id);
        closeModal();
        await App.navigate(`#/banking/${id}`);
        // the register sets the account's context (where the last
        // reconciliation ended) as it draws; then Begin Reconciliation
        for (let i = 0; i < 50; i++) {
            if (BankingPage._ctx && BankingPage._ctx.accountId === id) break;
            await new Promise(r => setTimeout(r, 100));
        }
        BankingPage.startReconcile(id);
    },

    // Settings → Sidebar: the same choice, for this computer. Kept out of
    // the Settings form (form= names no form), so it is not a company
    // setting and Save Settings neither sends it nor counts it unsaved.
    settingsHtml() {
        const m = MenuBar.mode();
        return `<div class="form-group" id="menu-mode-choice" role="radiogroup" aria-labelledby="menu-mode-label" style="margin:0 0 12px;">
            <div id="menu-mode-label" style="font-weight:600; margin-bottom:4px;">Menus on this computer</div>
            <label style="font-weight:normal; display:block; text-transform:none; letter-spacing:normal; font-size:12px;"><input type="radio" name="menu-mode" form="menu-mode-not-saved" value="top" style="width:auto; margin-right:6px;" ${m === 'top' ? 'checked' : ''} onchange="MenuBar.setMode('top')">Menu bar across the top (as QuickBooks)</label>
            <label style="font-weight:normal; display:block; text-transform:none; letter-spacing:normal; font-size:12px;"><input type="radio" name="menu-mode" form="menu-mode-not-saved" value="side" style="width:auto; margin-right:6px;" ${m === 'side' ? 'checked' : ''} onchange="MenuBar.setMode('side')">Side bar</label>
            <div style="font-size:10px; color:var(--text-muted); margin-top:4px;">Also under View in the menu bar. The pages hidden below are left out of the menus too.</div>
        </div>`;
    },

    // At the top of the sidebar: the way back to the menu bar, one click
    // (Settings → Sidebar was too far to find).
    sidebarLink() {
        const head = document.querySelector('#sidebar .sidebar-header');
        if (!head || document.getElementById('use-menubar')) return;
        const b = document.createElement('button');
        b.type = 'button';
        b.id = 'use-menubar';
        b.className = 'sidebar-use-menubar';
        b.textContent = 'Use menu bar across the top';
        b.addEventListener('click', () => MenuBar.setMode('top'));
        head.appendChild(b);
    },

    start() {
        // a page window (its own window in the desktop app) has no menus
        if (typeof PageWindows !== 'undefined' && PageWindows.isPage) return;
        MenuBar.sidebarLink();
        MenuBar.render();
        MenuBar.apply(MenuBar.mode());
    },
};
window.MenuBar = MenuBar;

(function () {
    if (typeof SettingsPage !== 'undefined' && typeof SettingsPage.render === 'function') {
        const baseRender = SettingsPage.render;
        SettingsPage.render = async function () {
            const html = await baseRender.apply(this, arguments);
            const h = '<h3 id="settings-h-menu">Sidebar</h3>';
            const at = html.indexOf(h);
            if (at < 0) return html;
            return html.slice(0, at + h.length) + MenuBar.settingsHtml() + html.slice(at + h.length);
        };
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => MenuBar.start());
    else MenuBar.start();
})();
