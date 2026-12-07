/**
 * The top bar's buttons (John's build), on 2.32.0's Fast Rack.
 *
 * John's build had its own Settings → Top Bar, chosen per company (the
 * company setting topbar_shortcuts). Since 2.32.0 SlowBooks has its own:
 * the Fast Rack (#912, fast_rack.js), chosen in Settings → My Preferences
 * → Fast Rack or More → Customize Fast Rack…, kept in the company's file
 * (per sign-in once a company has users). John, 6 Dec 2026: "maybe we
 * don't need the customization anymore". So:
 *   - the four buttons only John's build had are added to the rack's list
 *     to choose from (Write Cheques, Pay Bills, Bookkeeper Inbox, Enter
 *     Cheques);
 *   - a company's old Top Bar choice is copied into its Fast Rack once,
 *     the first time it is opened with this build (Home first, then the
 *     choice in its order), and the old setting is cleared, so the bar
 *     looks as it did. A company that had already saved a Fast Rack keeps
 *     that.
 */
const TopbarShortcuts = {
    // the rack's own id where it has the same button
    RACK_ID: {
        make_deposits: 'deposits',
        enter_bills: 'enter_bill',
        enter_cheques: 'enter_cheques',
    },
    ADD: [
        // the Write Cheques screen the Banking menu opens (John, 7 Dec 2026:
        // "I prefer the banking menu one"), not a blank cheque on its own
        { id: 'write_cheques', label: 'Write Cheques', kind: 'nav', target: '#/expenses', page: 'expenses' },
        { id: 'pay_bills', label: 'Pay Bills', kind: 'action', target: 'BillsPage.showPayForm', open: () => BillsPage.showPayForm(), write: true },
        { id: 'bookkeeper', label: 'Bookkeeper Inbox', kind: 'nav', target: '#/bookkeeper', page: 'bookkeeper' },
        { id: 'enter_cheques', label: 'Enter Cheques', kind: 'nav', target: '#/expenses', page: 'expenses' },
    ],

    // The rack's own buttons that open what the menu bar opens instead
    // (John, 7 Dec 2026: Enter Bills as the Vendors menu's, the bills
    // screen, not a blank bill on its own).
    SAME_AS_MENU: {
        enter_bill: { label: 'Enter Bills', kind: 'nav', target: '#/bills', page: 'bills', alt: undefined, open: undefined, write: undefined },
    },

    addToCatalog() {
        if (typeof FastRack === 'undefined') return;
        TopbarShortcuts.ADD.forEach(item => { if (!FastRack.byId(item.id)) FastRack.CATALOG.push(item); });
        Object.entries(TopbarShortcuts.SAME_AS_MENU).forEach(([id, change]) => {
            const item = FastRack.byId(id);
            if (item) Object.assign(item, change);
        });
    },

    // The old choice ("write_cheques,make_deposits,…") as the rack's ids,
    // Home first; null when there was none.
    rackIds(value) {
        if (!value) return null;
        const out = ['home'];
        if (value === 'none') return out;
        String(value).split(',').map(s => s.trim()).forEach(id => {
            const r = TopbarShortcuts.RACK_ID[id] || id;
            if (typeof FastRack !== 'undefined' && FastRack.byId(r) && !out.includes(r)) out.push(r);
        });
        return out.slice(0, typeof FastRack !== 'undefined' ? FastRack.MAX : 8);
    },

    // Once per company: the old Top Bar choice becomes its Fast Rack.
    async carryOver() {
        if (typeof FastRack === 'undefined') return;
        // the rack reads its own list alongside the company's settings:
        // wait for it, so a list already saved is never written over
        if (TopbarShortcuts._rackLoad) await TopbarShortcuts._rackLoad;
        let s;
        try { s = await API.get('/settings'); } catch (e) { return; }
        const ids = TopbarShortcuts.rackIds(s && s.topbar_shortcuts);
        if (!ids) return;
        if (window.App && App.isAdmin && !App.isAdmin()) return;  // settings are the administrator's
        try {
            if (!FastRack.items) {
                await API.put('/preferences/' + FastRack.KEY, { value: { items: FastRack.normalize(ids) } });
                FastRack.items = FastRack.normalize(ids);
                FastRack.render();
            }
            await API.put('/settings', { topbar_shortcuts: '' });
        } catch (e) { /* tried again next time the company opens */ }
    },
};
window.TopbarShortcuts = TopbarShortcuts;

(function () {
    TopbarShortcuts.addToCatalog();
    if (typeof FastRack !== 'undefined' && typeof FastRack.load === 'function') {
        const baseLoad = FastRack.load;
        FastRack.load = function () {
            TopbarShortcuts._rackLoad = baseLoad.apply(this, arguments);
            return TopbarShortcuts._rackLoad;
        };
    }
    // after sign-in and on switching company (loadCompanySettings); the
    // rack has read the sign-in's own list by then (App.init)
    if (typeof App !== 'undefined' && typeof App.loadCompanySettings === 'function') {
        const base = App.loadCompanySettings;
        App.loadCompanySettings = async function () {
            const out = await base.apply(this, arguments);
            TopbarShortcuts.carryOver();
            return out;
        };
    }
})();
