/**
 * Make Deposits as QuickBooks Desktop 2020 lays it out (John's build).
 *
 * Deposit To, Date and Memo across the top; the payments waiting in
 * Undeposited Funds ticked in Payments to Deposit; one grid below for the
 * payments picked and any other amounts (Received From, From Account, Memo,
 * Chq No., Pmt Meth., Tax, Amount); then Deposit Subtotal, the GST/HST
 * collected on lines coded H, cash back, and the Deposit Total; Save &
 * Close, Save & New and Clear (Revert on a saved one). Save & Close on a blank
 * or unchanged deposit just closes. A saved deposit opens in the same screen to
 * be changed (the register's Edit, the list's Edit) and is saved in place.
 *
 * The same calls as the page it replaces: POST /api/deposits for a new one
 * (line_ids + other_lines), PUT /api/deposits/{id} with other_lines for a
 * change. An other line's Amount is the net; an H line's GST/HST is shown
 * under the grid and sent with it (tax_amount), so what is saved is what
 * was on screen. Cash back is sent as a negative other line.
 *
 * Each form keeps its own state (form._qbd), so the page's new deposit and
 * an edit dialog opened over it don't mix. The page's form keeps the old
 * page's field ids (deposit-bank-acct, deposit-date, deposit-ref,
 * deposit-class) and its picker boxes the class dep-check.
 */
(function () {
    if (typeof DepositsPage === 'undefined') return;

    const r2 = x => Math.round((Number(x) || 0) * 100) / 100;
    const ctx = el => {
        const form = el && el.closest ? el.closest('form.qb-deposit') : null;
        return form ? form._qbd : null;
    };
    const q = (c, sel) => c.form.querySelector(sel);
    const qa = (c, sel) => Array.from(c.form.querySelectorAll(sel));

    async function load(editId) {
        const [pending, accounts, classes, settings, deposit, customers, vendors] = await Promise.all([
            API.get('/deposits/pending'),
            API.get('/accounts'),
            API.get('/classes').catch(() => []),
            API.get('/settings').catch(() => ({})),
            editId ? API.get(`/deposits/${editId}`) : Promise.resolve(null),
            API.get('/customers?active_only=true').catch(() => []),
            API.get('/vendors?active_only=true').catch(() => []),
        ]);
        const byName = (a, b) => String(a.name || '').localeCompare(String(b.name || ''), undefined, { sensitivity: 'base' });
        const c = {
            accounts, classes, deposit,
            customers: customers.slice().sort(byName),
            vendors: vendors.slice().sort(byName),
            canada: settings.sales_tax_system === 'canada' && !!settings.hst_account_id,
            rate: (parseFloat(settings.hst_rate || '13') || 0) / 100,
            rateText: settings.hst_rate || '13',
            hstAccount: parseInt(settings.hst_account_id, 10) || null,
            id: deposit ? 'deposit-edit' : 'deposit',
        };
        // a deposit being changed lists the payments it holds, then those
        // still waiting
        const held = deposit ? (deposit.payments || []) : [];
        const heldIds = new Set(held.map(p => p.transaction_line_id));
        c.payments = held.concat(pending.filter(p => !heldIds.has(p.transaction_line_id)));
        c.picked = new Set(heldIds);
        return c;
    }

    function acctOptions(c, selected, skip) {
        return c.accounts
            .filter(a => (a.is_active !== false || a.id === selected) && a.id !== skip && a.account_number !== '1200')
            .map(a => `<option value="${a.id}"${a.id === selected ? ' selected' : ''}>${accountLabel(a)}</option>`).join('');
    }

    // Received From, as QuickBooks has it: a name from the lists (customers
    // and vendors), typed into and picked, or "+ New Customer" / "+ New
    // Vendor" to set one up there and then (the name typed comes along,
    // Combobox._handOn). Saved as the standard Make Deposits saves it: the
    // customer or vendor itself (customer_id / vendor_id), its name the
    // line's words. A saved line comes back on its customer; else on the
    // name (a customer first, as QuickBooks' name list does); a name on
    // neither list stays as it was.
    function fromOptions(c, current, customerId) {
        const cur = String(current || '').trim();
        const low = cur.toLowerCase();
        const byId = customerId && c.customers.some(x => x.id === customerId);
        const on = list => list.some(x => String(x.name || '').trim().toLowerCase() === low);
        let chosen = false;  // the first name that matches, should two
        const opt = (kind, x) => {
            const name = String(x.name || '').trim();
            const hit = !chosen && (byId ? kind === 'c' && x.id === customerId : !!cur && name.toLowerCase() === low);
            if (hit) chosen = true;
            const sel = hit ? ' selected' : '';
            return `<option value="${kind}:${x.id}" data-name="${escapeHtml(name)}"${sel}>${escapeHtml(name)}</option>`;
        };
        const kept = !byId && cur && !on(c.customers) && !on(c.vendors)
            ? `<option value="__kept__" data-name="${escapeHtml(cur)}" selected>${escapeHtml(cur)}</option>` : '';
        return `<option value=""></option>`
            + `<option value="__newc__">+ ${T('New Customer')}</option><option value="__newv__">+ ${T('New Vendor')}</option>`
            + kept
            + (c.customers.length ? `<optgroup label="${T('Customers')}">${c.customers.map(x => opt('c', x)).join('')}</optgroup>` : '')
            + (c.vendors.length ? `<optgroup label="${T('Vendors')}">${c.vendors.map(x => opt('v', x)).join('')}</optgroup>` : '');
    }

    // the name a line's Received From holds ('' for none or a "+ New")
    const fromName = tr => {
        const sel = tr.querySelector('.qbd-from');
        const o = sel && sel.selectedOptions[0];
        return o && o.dataset.name ? o.dataset.name : '';
    };
    // { customer_id } or { vendor_id } for a name from the lists, else the
    // name as typed ({ received_from }), as the standard screen sends it
    const fromPayload = tr => {
        const sel = tr.querySelector('.qbd-from');
        const m = /^([cv]):(\d+)$/.exec(sel ? sel.value : '');
        if (m) return m[1] === 'c' ? { customer_id: Number(m[2]) } : { vendor_id: Number(m[2]) };
        const name = fromName(tr);
        return { received_from: name || null };
    };

    let newSeq = 0;
    function fromCell(c, l) {
        const n = ++newSeq;
        return `<td class="qbd-from-cell"><select class="qbd-from" data-search aria-label="Received from" onchange="DepositsPage.qbFromChanged(this)">${fromOptions(c, l.received_from, l.customer_id)}</select>
            <div class="qbd-new-name" style="display:none; margin-top:4px; padding:6px; border:1px solid var(--gray-300); border-radius:4px; background:var(--primary-light);"
                onkeydown="DepositsPage.qbNewNameKey(event)">
                <div class="qbd-new-title" style="font-weight:700; font-size:11px; margin-bottom:4px;"></div>
                <input id="qbd-from-${n}-new-name" class="qbd-new-input" placeholder="Name *" aria-required="true" aria-label="New name" maxlength="200" style="width:100%; margin-bottom:4px;">
                <div style="display:flex; gap:6px;">
                    <button type="button" class="btn btn-sm btn-primary" onclick="DepositsPage.qbSaveNewName(this)">Save</button>
                    <button type="button" class="btn btn-sm btn-secondary" onclick="DepositsPage.qbCancelNewName(this)">Cancel</button>
                </div>
            </div></td>`;
    }

    const refOf = p => (DepositsPage._ref ? DepositsPage._ref(p) : (p.check_number || p.reference || ''));

    // ── the form ──────────────────────────────────────────────────────────
    function formHtml(c) {
        const d = c.deposit;
        const id = c.id;
        const banks = c.accounts.filter(a => a.bank_kind === 'bank' && (a.is_active !== false || (d && a.id === d.account_id)));
        // a new deposit goes where the last one went, as QuickBooks remembers
        c.bankId = d ? d.account_id
            : ((banks.find(a => a.id === c.lastBank) || banks.find(a => a.account_number === '1000') || banks[0] || {}).id);
        // the Class picker starts blank with Settings' "Warn when a
        // transaction is saved without a class" on, as the old page did
        const blank = !d && c.classes.length && typeof ClassWarn !== 'undefined' && ClassWarn.enabled();
        const classOpts = c.classes.length
            ? `<label for="${id}-class">${T('Class')}</label><select id="${id}-class" name="class_id">${blank
                ? `<option value="" selected>— choose a ${T('class').toLowerCase()} —</option>` : '<option value=""></option>'}${c.classes.map(k =>
                `<option value="${k.id}"${(d ? d.class_id === k.id : (k.is_system_default && !blank)) ? ' selected' : ''}>${escapeHtml(k.name)}</option>`).join('')}</select>` : '';
        const waiting = c.payments.filter(p => !c.picked.has(p.transaction_line_id)).length;
        return `
        <form class="qb-deposit" data-mode="${d ? 'edit' : 'new'}" onsubmit="event.preventDefault(); DepositsPage.qbSave(this, 'close')">
            <div class="qb-toolbar">
                <button type="button" class="btn btn-sm btn-secondary" onclick="DepositsPage.qbTogglePayments(this)">Payments… <span class="qbd-badge"${waiting ? '' : ' style="display:none"'}>${waiting}</span></button>
                ${d ? `<button type="button" class="btn btn-sm btn-secondary" onclick="window.open('/api/deposits/${d.id}/print-preview','_blank')">Print</button>` : ''}
                ${typeof AttachFile !== 'undefined' ? AttachFile.html('deposit', d ? d.id : null) : ''}
            </div>
            <div class="qbd-top">
                <label for="${id}-bank-acct">Deposit To</label>
                <select id="${id}-bank-acct" name="bank" onchange="DepositsPage.qbBankChanged(this)" ${d && d.reconciled ? 'disabled title="This deposit is on a reconciled statement, so it stays in this account"' : ''}>${banks.length ? banks.map(a =>
                    `<option value="${a.id}"${a.id === c.bankId ? ' selected' : ''}>${escapeHtml(a.name)}</option>`).join('') : '<option value="">No bank accounts</option>'}</select>
                <label for="${id}-date">Date</label>
                <input id="${id}-date" name="date" type="date" required value="${escapeHtml(d ? d.date : todayISO())}" ${d && d.reconciled ? 'disabled' : ''}>
                <label for="${id}-ref">Memo</label>
                <input id="${id}-ref" name="memo" value="${escapeHtml(d ? (d.reference || '') : 'Deposit')}" maxlength="120">
                ${classOpts}
            </div>
            <div class="qbd-hint">Click Payments to select customer payments that you have received. List any other amounts to deposit below.</div>
            <div class="qbd-payments" style="display:none;"></div>
            <div class="table-container table-container--scroll"><table class="line-items-table qbd-grid">
                <thead><tr>
                    <th scope="col">Received From</th><th scope="col">From Account</th><th scope="col">Memo</th>
                    <th scope="col">Chq No.</th><th scope="col">Pmt Meth.</th>
                    ${c.canada ? `<th scope="col" title="H: GST/HST at ${escapeHtml(c.rateText)}% is collected on the amount · E: exempt">Tax</th>` : ''}
                    <th scope="col" class="col-amount">Amount</th><th scope="col"><span class="sr-only">Remove</span></th>
                </tr></thead>
                <tbody class="qbd-lines"></tbody>
            </table></div>
            <button type="button" class="btn btn-sm btn-secondary qbd-add" onclick="DepositsPage.qbAddLine(this)">+ Add Line</button>
            <div class="qbd-sub"><span>Deposit Subtotal</span><strong class="qbd-subtotal">$0.00</strong></div>
            ${c.canada ? `<div class="qbd-sub"><span>GST/HST (${escapeHtml(c.rateText)}%)</span><strong class="qbd-tax-total">$0.00</strong></div>` : ''}
            <div class="qbd-cashback">
                <div class="qbd-hint">To get cash back from this deposit, enter the amount below. Indicate the account where you want this money to go, such as your Petty Cash account.</div>
                <div class="qbd-cashback-row">
                    <div><label for="${id}-cb-acct">Cash back goes to</label>
                        <select id="${id}-cb-acct" class="qbd-cb-acct"><option value=""></option>${acctOptions(c, null, c.bankId)}</select></div>
                    <div><label for="${id}-cb-memo">Cash back memo</label><input id="${id}-cb-memo" class="qbd-cb-memo" maxlength="120"></div>
                    <div><label for="${id}-cb-amt">Cash back amount</label><input id="${id}-cb-amt" class="qbd-cb-amt money" type="number" step="0.01" min="0" oninput="DepositsPage.qbRecalc(this)"></div>
                </div>
            </div>
            <div class="qbd-sub qbd-total"><span>Deposit Total</span><strong class="qbd-total-amt">$0.00</strong></div>
            ${d && d.reconciled ? `<div class="qbd-hint" role="status">This deposit was reconciled with a bank statement, so its amount and date stay as they are; its memo and accounts can still be corrected.</div>` : ''}
            <div class="form-actions qb-actions">
                <button type="button" class="btn btn-secondary" onclick="DepositsPage.qbSave(this, 'close')">Save &amp; Close</button>
                <button type="button" class="btn btn-primary" onclick="DepositsPage.qbSave(this, 'new')">Save &amp; New</button>
                <button type="button" class="btn btn-secondary" onclick="DepositsPage.qbClear(this)" title="${d ? 'Put the deposit back as it was saved' : 'Start this deposit over'}">${d ? 'Revert' : 'Clear'}</button>
            </div>
        </form>`;
    }

    function paymentsPanel(c) {
        const rows = c.payments.map(p => `<tr>
                <td><input type="checkbox" class="dep-check qbd-pick" data-lineid="${p.transaction_line_id}" data-amount="${p.amount}"${c.picked.has(p.transaction_line_id) ? ' checked' : ''} aria-label="Deposit ${escapeHtml(p.description || '')}" onchange="DepositsPage.qbPick(this)"></td>
                <td>${formatDate(p.date)}</td>
                <td>${escapeHtml(p.received_from || '')}</td>
                <td>${escapeHtml(p.description || '')}</td>
                <td>${escapeHtml(refOf(p))}</td>
                <td>${escapeHtml(p.method || '')}</td>
                <td class="amount">${formatCurrency(p.amount)}</td>
            </tr>`).join('');
        return `<div class="qbd-payments-head">Payments to Deposit</div>
            ${rows ? `<div class="table-container"><table class="line-items-table">
                <thead><tr><th scope="col"><input type="checkbox" aria-label="Select all payments" onchange="DepositsPage.qbPickAll(this)"></th>
                <th scope="col">Date</th><th scope="col">Name</th><th scope="col">Description</th><th scope="col">Chq / Ref</th><th scope="col">Pmt Meth.</th><th scope="col" class="amount">Amount</th></tr></thead>
                <tbody>${rows}</tbody></table></div>` : '<div class="qbd-hint">No payments are waiting in Undeposited Funds.</div>'}
            <div class="qbd-payments-ok">
                <button type="button" class="btn btn-sm btn-primary" onclick="DepositsPage.qbTogglePayments(this, false)">OK</button>
            </div>`;
    }

    function paymentRow(c, p) {
        return `<tr class="qbd-payment" data-lineid="${p.transaction_line_id}" data-amount="${p.amount}">
            <td>${escapeHtml(p.received_from || '')}</td>
            <td>Undeposited Funds</td>
            <td>${escapeHtml(p.description || '')}</td>
            <td>${escapeHtml(refOf(p))}</td>
            <td>${escapeHtml(p.method || '')}</td>
            ${c.canada ? '<td></td>' : ''}
            <td class="amount">${formatCurrency(p.amount)}</td>
            <td><button type="button" class="btn btn-sm btn-secondary" aria-label="Take this payment off the deposit" title="Take this payment off the deposit" onclick="DepositsPage.qbUnpick(this, ${p.transaction_line_id})">&times;</button></td>
        </tr>`;
    }

    function otherRow(c, l = {}) {
        const exempt = l.tax_code !== 'H';
        return `<tr class="qbd-other" data-tax="${escapeHtml(String(l.tax_amount || 0))}">
            ${fromCell(c, l)}
            <td><select class="qbd-acct" aria-label="From account"><option value="">Choose...</option>${acctOptions(c, l.account_id || null, c.bankId)}</select></td>
            <td><input class="qbd-memo" value="${escapeHtml(l.memo || '')}" maxlength="160" aria-label="Memo"></td>
            <td><input class="qbd-chq" value="${escapeHtml(l.check_number || '')}" maxlength="20" aria-label="Cheque number"></td>
            <td></td>
            ${c.canada ? `<td><select class="qbd-tax" aria-label="GST/HST" title="H: GST/HST applies · E: exempt" onchange="DepositsPage.qbLineChanged(this)"><option value="H"${exempt ? '' : ' selected'}>H</option><option value="E"${exempt ? ' selected' : ''}>E</option></select></td>` : ''}
            <td class="col-amount"><input class="qbd-amt money" type="number" step="0.01" value="${l.amount ? r2(l.amount).toFixed(2) : ''}" oninput="DepositsPage.qbLineChanged(this)" aria-label="Amount"></td>
            <td><button type="button" class="btn btn-sm btn-secondary" aria-label="Remove line" onclick="DepositsPage.qbRemoveLine(this)">&times;</button></td>
        </tr>`;
    }

    function drawPayments(c) {
        const body = q(c, '.qbd-lines');
        body.querySelectorAll('tr.qbd-payment').forEach(tr => tr.remove());
        const first = body.querySelector('tr.qbd-other');
        const html = c.payments.filter(p => c.picked.has(p.transaction_line_id)).map(p => paymentRow(c, p)).join('');
        if (first) first.insertAdjacentHTML('beforebegin', html); else body.insertAdjacentHTML('beforeend', html);
        const waiting = c.payments.filter(p => !c.picked.has(p.transaction_line_id)).length;
        const badge = q(c, '.qbd-badge');
        if (badge) { badge.textContent = waiting; badge.style.display = waiting ? '' : 'none'; }
        recalc(c);
    }

    function addLine(c, l) {
        q(c, '.qbd-lines').insertAdjacentHTML('beforeend', otherRow(c, l || {}));
    }

    const taxed = (c, tr) => c.canada && tr.querySelector('.qbd-tax') && tr.querySelector('.qbd-tax').value === 'H';
    const netOf = tr => parseFloat(tr.querySelector('.qbd-amt').value) || 0;
    const taxOf = (c, tr) => (taxed(c, tr) ? (parseFloat(tr.dataset.tax || '0') || 0) : 0);

    function recalc(c) {
        const payments = qa(c, '.qbd-lines tr.qbd-payment').reduce((t, tr) => t + (parseFloat(tr.dataset.amount) || 0), 0);
        const others = qa(c, '.qbd-lines tr.qbd-other');
        const net = others.reduce((t, tr) => t + netOf(tr), 0);
        const tax = others.reduce((t, tr) => t + taxOf(c, tr), 0);
        const cash = parseFloat(q(c, '.qbd-cb-amt').value) || 0;
        const set = (sel, v) => { const el = q(c, sel); if (el) el.textContent = formatCurrency(v); };
        set('.qbd-subtotal', r2(payments + net));
        set('.qbd-tax-total', r2(tax));
        set('.qbd-total-amt', r2(payments + net + tax - cash));
    }

    // ── handlers (each finds its own form) ───────────────────────────────
    DepositsPage.qbTogglePayments = function (el, show) {
        const c = ctx(el);
        if (!c) return;
        const panel = q(c, '.qbd-payments');
        const open = show === undefined ? panel.style.display === 'none' : show;
        panel.innerHTML = open ? paymentsPanel(c) : '';
        panel.style.display = open ? '' : 'none';
    };

    DepositsPage.qbPick = function (box) {
        const c = ctx(box);
        const id = parseInt(box.dataset.lineid, 10);
        if (box.checked) c.picked.add(id); else c.picked.delete(id);
        drawPayments(c);
    };

    DepositsPage.qbPickAll = function (box) {
        const c = ctx(box);
        qa(c, '.qbd-pick').forEach(b => {
            b.checked = box.checked;
            const id = parseInt(b.dataset.lineid, 10);
            if (box.checked) c.picked.add(id); else c.picked.delete(id);
        });
        drawPayments(c);
    };

    DepositsPage.qbUnpick = function (el, lineId) {
        const c = ctx(el);
        c.picked.delete(lineId);
        const box = q(c, `.qbd-pick[data-lineid="${lineId}"]`);
        if (box) box.checked = false;
        drawPayments(c);
    };

    DepositsPage.qbAddLine = function (el) {
        const c = ctx(el);
        addLine(c);
        recalc(c);
    };

    DepositsPage.qbRemoveLine = function (el) {
        const c = ctx(el);
        el.closest('tr').remove();
        recalc(c);
    };

    DepositsPage.qbLineChanged = function (el) {
        const c = ctx(el);
        const tr = el.closest('tr');
        tr.dataset.tax = taxed(c, tr) ? r2(netOf(tr) * c.rate).toFixed(2) : '0';
        recalc(c);
    };

    // "+ New Customer" / "+ New Vendor": the quick add under the line's
    // Received From; any other choice puts it away
    DepositsPage.qbFromChanged = function (sel) {
        const panel = sel.closest('td').querySelector('.qbd-new-name');
        const kind = sel.value === '__newc__' ? 'customer' : sel.value === '__newv__' ? 'vendor' : null;
        if (!kind) { panel.style.display = 'none'; return; }
        panel.dataset.kind = kind;
        panel.querySelector('.qbd-new-title').textContent = `Quick Add ${T(kind === 'customer' ? 'Customer' : 'Vendor')}`;
        const input = panel.querySelector('.qbd-new-input');
        input.setAttribute('aria-label', `${T(kind === 'customer' ? 'Customer' : 'Vendor')} name`);
        panel.style.display = '';
        setTimeout(() => input.focus(), 0);
    };

    DepositsPage.qbNewNameKey = function (e) {
        // Enter adds the name (not the deposit's Save & Close); Escape
        // leaves the quick add, not the window
        if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); DepositsPage.qbSaveNewName(e.target); }
        else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); DepositsPage.qbCancelNewName(e.target); }
    };

    DepositsPage.qbCancelNewName = function (el) {
        const td = el.closest('td');
        td.querySelector('.qbd-new-name').style.display = 'none';
        td.querySelector('.qbd-new-input').value = '';
        const sel = td.querySelector('.qbd-from');
        sel.value = '';
        sel.dispatchEvent(new Event('change', { bubbles: true }));
    };

    DepositsPage.qbSaveNewName = async function (el) {
        const c = ctx(el);
        const td = el.closest('td');
        const panel = td.querySelector('.qbd-new-name');
        const input = td.querySelector('.qbd-new-input');
        const name = input.value.trim();
        const kind = panel.dataset.kind;
        if (!name) { toast('Type the name first', 'error'); input.focus(); return; }
        const list = kind === 'customer' ? c.customers : c.vendors;
        const same = list.find(x => String(x.name || '').trim().toLowerCase() === name.toLowerCase());
        try {
            const made = same || await API.post(kind === 'customer' ? '/customers' : '/vendors', { name });
            if (!same) list.push(made);
            const value = `${kind === 'customer' ? 'c' : 'v'}:${made.id}`;
            const label = T(kind === 'customer' ? 'Customers' : 'Vendors');
            // every line's list gains the name; this line takes it
            qa(c, 'select.qbd-from').forEach(sel => {
                if (sel.querySelector(`option[value="${value}"]`)) return;
                let group = Array.from(sel.querySelectorAll('optgroup')).find(g => g.label === label);
                if (!group) { group = document.createElement('optgroup'); group.label = label; sel.appendChild(group); }
                const o = document.createElement('option');
                o.value = value; o.dataset.name = made.name; o.textContent = made.name;
                group.appendChild(o);
            });
            const sel = td.querySelector('.qbd-from');
            sel.value = value;
            sel.dispatchEvent(new Event('change', { bubbles: true }));
            input.value = '';
            panel.style.display = 'none';
            if (!same) toast(`${T(kind === 'customer' ? 'Customer' : 'Vendor')} "${made.name}" set up`);
            const acct = td.closest('tr').querySelector('.qbd-acct');
            const box = acct && acct._cbx ? acct._cbx.box : acct;
            if (box) box.focus();
        } catch (err) { toast(err.message, 'error'); }
    };

    DepositsPage.qbRecalc = function (el) { const c = ctx(el); if (c) recalc(c); };

    // another bank: its own account comes off the From Account lists
    DepositsPage.qbBankChanged = function (el) {
        const c = ctx(el);
        c.bankId = parseInt(el.value, 10) || null;
        qa(c, 'select.qbd-acct, select.qbd-cb-acct').forEach(s => {
            const keep = parseInt(s.value, 10) || null;
            s.innerHTML = `<option value="">${s.classList.contains('qbd-acct') ? 'Choose...' : ''}</option>${acctOptions(c, keep === c.bankId ? null : keep, c.bankId)}`;
        });
    };

    function otherLinesPayload(c) {
        const out = [];
        let bad = null;
        qa(c, '.qbd-lines tr.qbd-other').forEach((tr, i) => {
            const account = parseInt(tr.querySelector('.qbd-acct').value, 10) || null;
            const amount = r2(netOf(tr));
            const from = fromName(tr);
            const memo = tr.querySelector('.qbd-memo').value.trim();
            const chq = tr.querySelector('.qbd-chq').value.trim();
            if (!account && !amount && !from && !memo && !chq) return;  // a blank line
            if (!account || !amount) { bad = bad || `Line ${i + 1} needs a From Account and an amount`; return; }
            out.push({
                account_id: account, amount, ...fromPayload(tr),
                memo: memo || null, check_number: chq || null,
                ...(taxed(c, tr) ? { tax_code: 'H', tax_amount: r2(taxOf(c, tr)) } : {}),
            });
        });
        const cash = r2(parseFloat(q(c, '.qbd-cb-amt').value) || 0);
        if (cash) {
            const acct = parseInt(q(c, '.qbd-cb-acct').value, 10) || null;
            if (!acct) bad = bad || 'Choose the account the cash back goes to';
            out.push({ account_id: acct, amount: -cash, memo: q(c, '.qbd-cb-memo').value.trim() || 'Cash back' });
        }
        return { lines: out, error: bad };
    }

    // What the form holds, to tell whether a saved deposit was changed.
    const state = c => JSON.stringify([
        Array.from(c.picked).sort(),
        Array.from(c.form.elements).filter(e => e.type !== 'checkbox' && e.type !== 'button' && !(e.classList && e.classList.contains('cbx-input')) && !/-new-name$/.test(e.id || '')).map(e => e.value),
    ]);

    DepositsPage.qbSave = async function (el, mode) {
        const c = ctx(el);
        if (!c) return;
        const form = c.form;
        // Save & Close is also the way out, as in QuickBooks: a blank new
        // deposit or an unchanged saved one just closes
        const files = typeof AttachFile !== 'undefined' && AttachFile.pending.length;
        if (mode === 'close' && !files && (c.deposit ? c.snap === state(c) : !started(c))) {
            if (c.deposit) closeModal(); else leave();
            return;
        }
        const { lines, error } = otherLinesPayload(c);
        if (error) { toast(error, 'error'); return; }
        const payRows = qa(c, '.qbd-lines tr.qbd-payment');
        const lineIds = payRows.map(tr => parseInt(tr.dataset.lineid, 10));
        if (!lineIds.length && !lines.some(l => l.amount > 0)) { toast('Select payments to deposit, or list an amount', 'error'); return; }
        const classSel = form.class_id;
        const classId = classSel && classSel.value ? parseInt(classSel.value, 10) : null;
        const d = c.deposit;
        const dateField = form.date;
        if (!(await TxnWarn.ok(null, { date: dateField.disabled ? '' : dateField.value, editing: !!d }))) return;
        if (classSel && !d && typeof ClassWarn !== 'undefined' && !ClassWarn.okValue(classSel.value)) return;
        try {
            if (d) {
                const body = { reference: form.memo.value || null, line_ids: lineIds, other_lines: lines };
                // Deposit To changed on a saved deposit moves it, as QuickBooks does
                if (!form.bank.disabled && form.bank.value) body.deposit_to_account_id = parseInt(form.bank.value, 10);
                if (!dateField.disabled) body.date = dateField.value;
                if (classSel) body.class_id = classId;
                const saved = await API.put(`/deposits/${d.id}`, body);
                toastPosted(saved && saved.note ? `Deposit saved. ${saved.note}` : 'Deposit saved');
                if (typeof AttachFile !== 'undefined') await AttachFile.flush('deposit', d.id);
                closeModal();
                if (mode === 'new') { App.navigate('#/deposits'); return; }
                App.navigate(location.hash.startsWith('#/banking') ? location.hash : '#/deposits');
            } else {
                if (!form.bank.value) { toast('Select a bank account', 'error'); return; }
                const ticked = r2(payRows.reduce((t, tr) => t + (parseFloat(tr.dataset.amount) || 0), 0));
                const result = await API.post('/deposits', {
                    deposit_to_account_id: parseInt(form.bank.value, 10),
                    date: dateField.value,
                    total: lineIds.length ? ticked : null,
                    reference: form.memo.value || null,
                    class_id: classId,
                    line_ids: lineIds,
                    other_lines: lines,
                });
                toastPosted(`Deposited ${formatCurrency(result.amount)}`);
                if (typeof AttachFile !== 'undefined') await AttachFile.flush('deposit', result.transaction_id);
                if (mode === 'close') leave(); else App.navigate('#/deposits');
            }
        } catch (err) { toast(err.message, 'error'); }
    };

    // Save & Close leaves the screen, as QuickBooks closes its window:
    // back to the page it was opened from, or Home
    function leave() {
        App.navigate(DepositsPage._cameFrom || '#/');
    }

    function started(c) {
        return c.picked.size > 0 || qa(c, '.qbd-lines tr.qbd-other').some(tr =>
            netOf(tr) || tr.querySelector('.qbd-acct').value || fromName(tr))
            || !!(parseFloat(q(c, '.qbd-cb-amt').value) || 0);
    }

    DepositsPage.qbClear = function (el) {
        const c = ctx(el);
        if (c && c.deposit) { DepositsPage.editDeposit(c.deposit.id); return; }
        App.navigate('#/deposits');
    };

    // A saved deposit's other lines back on the form: its GST/HST lines
    // folded into the lines they were collected on, a negative line as the
    // cash back.
    function fillFrom(c) {
        const other = (c.deposit.other_lines || []).slice();
        const taxLines = other.filter(l => c.canada && l.account_id === c.hstAccount && Number(l.amount) > 0 && /^GST\/HST — /.test(l.description || ''));
        const rest = other.filter(l => !taxLines.includes(l));
        const parse = text => {
            const parts = String(text || '').split(' — ');
            let chq = '';
            if (parts.length > 1 && /^Chq /.test(parts[parts.length - 1])) chq = parts.pop().slice(4);
            if (parts.length >= 2) return { received_from: parts[0], memo: parts.slice(1).join(' — '), check_number: chq };
            return { received_from: '', memo: parts[0] || '', check_number: chq };
        };
        let cashBack = null;
        for (const l of rest) {
            if (Number(l.amount) < 0 && !cashBack) { cashBack = l; continue; }
            const tax = taxLines.find(t => t.description === `GST/HST — ${l.description || ''}`);
            if (tax) taxLines.splice(taxLines.indexOf(tax), 1);
            addLine(c, { ...parse(l.description), customer_id: l.customer_id || null, account_id: l.account_id, amount: Number(l.amount), tax_code: tax ? 'H' : 'E', tax_amount: tax ? Number(tax.amount) : 0 });
        }
        // a GST/HST line not matched to one stays a line of its own
        for (const t of taxLines) addLine(c, { ...parse(t.description), account_id: t.account_id, amount: Number(t.amount), tax_code: 'E' });
        if (cashBack) {
            q(c, '.qbd-cb-acct').value = String(cashBack.account_id);
            const w = parse(cashBack.description);
            q(c, '.qbd-cb-memo').value = [w.received_from, w.memo].filter(Boolean).join(' — ');
            q(c, '.qbd-cb-amt').value = r2(-Number(cashBack.amount)).toFixed(2);
        }
    }

    function attach(root, c) {
        c.form = root.querySelector('form.qb-deposit');
        c.form._qbd = c;
    }

    // ── the page and the edit ─────────────────────────────────────────────
    const baseRecent = DepositsPage._recentHtml;
    DepositsPage.render = async function () {
        // the page Make Deposits was opened from (not itself, after a
        // Save & New), for Save & Close to go back to
        const from = history.state && history.state.from;
        if (from && !String(from).startsWith('#/deposits')) DepositsPage._cameFrom = from;
        else if (!from) DepositsPage._cameFrom = null;
        const c = await load(null);
        const recent = await API.get('/deposits?limit=20').catch(() => []);
        c.lastBank = (recent.find(r => !r.voided) || {}).account_id;
        DepositsPage._accounts = c.accounts;
        // drawn once the page is in place
        setTimeout(() => {
            const root = document.getElementById('qbd-page');
            if (!root) return;
            attach(root, c);
            addLine(c);
            drawPayments(c);
            if (c.payments.length) DepositsPage.qbTogglePayments(c.form, true);
        }, 0);
        return `<div class="page-header"><h2>Make Deposits</h2></div>
            <div class="qbd-window" id="qbd-page" data-write>${formHtml(c)}</div>
            ${baseRecent.call(DepositsPage, recent)}`;
    };

    DepositsPage.editDeposit = async function (id) {
        let c;
        try { c = await load(id); } catch (err) { toast(err.message, 'error'); return; }
        if (c.deposit.voided) { toast('A void deposit is not edited.', 'error'); return; }
        openModal(`Make Deposits — ${formatDate(c.deposit.date)}`, `<div class="qbd-window">${formHtml(c)}</div>`, { wide: true });
        attach($('#modal-body'), c);
        fillFrom(c);
        if (!q(c, '.qbd-lines tr.qbd-other')) addLine(c);
        drawPayments(c);
        c.snap = state(c);
    };
})();
