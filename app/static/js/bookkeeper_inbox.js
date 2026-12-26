/**
 * Bookkeeper Inbox (John's build).
 *
 * What the agent bookkeeper prepared from the month's statements, waiting
 * in the company's bookkeeper folder ("To review"). Nothing here is in the
 * books until it is entered: Review opens an item with its vendor, date,
 * number and lines, every one of them editable; Enter posts it through the
 * ordinary routes (a bill, a cheque or card charge, a bill payment), with
 * their checks, and the statement is attached to it. Dismiss leaves an
 * item out for good. A ready item has its own Enter beside Review, to go
 * in as prepared without opening it. "Enter all ready" enters, one by one, every item with
 * no question and nothing to fix. A scanned receipt for an entry already
 * in the books shows beside that entry; Attach puts it on the entry and
 * changes nothing else. A deposit (money received into the bank, from a
 * vendor or customer) is entered as Make Deposits' other lines would be.
 */
const BookkeeperInbox = {
    _files: [],
    _accounts: [],
    _vendors: [],
    _customers: [],

    KIND: { bill: 'Bill', expense: 'Cheque / card charge', bill_payment: 'Bill payment', deposit: 'Deposit', attachment: 'Receipt' },

    async render() {
        // A reconciliation that balances (every line matched, $0.00, no
        // question) is signed off by Slowbooks as the inbox opens.
        const done = await API.post('/bookkeeper/inbox/finish-balanced', {}).catch(() => ({ finished: [] }));
        const finished = (done && done.finished) || [];
        const [box, accounts, vendors, customers] = await Promise.all([
            API.get('/bookkeeper/inbox'),
            API.get('/accounts?active_only=true').catch(() => []),
            API.get('/vendors?active_only=true').catch(() => []),
            API.get('/customers?active_only=true').catch(() => []),
        ]);
        this._files = box.files || [];
        this._accounts = accounts;
        this._acctById = null;
        this._vendors = vendors;
        this._customers = Array.isArray(customers) ? customers : [];
        let html = `<div class="page-header"><h2>Bookkeeper Inbox</h2>
            ${this._ready().length ? `<button class="btn btn-primary" data-write onclick="BookkeeperInbox.enterReady()">Enter all ready (${this._ready().length})</button>` : ''}</div>`;
        if (finished.length) {
            html += `<div class="card" style="margin-bottom:16px; border-left:4px solid var(--success, #2e7d32);">
                ${finished.map(r => `<div>Reconciled &#10003; <strong>${escapeHtml(r.account || '')}</strong> through ${escapeHtml(formatDate(r.statement_date))},
                    ending balance ${formatCurrency(r.closing_balance)} (${r.cleared_count} cleared)</div>`).join('')}
                <div style="font-size:12px; color:var(--text-muted); margin-top:4px;">Every line on the statement matched and it came to $0.00, so it was signed off. The report is under Banking, Reconcile.</div></div>`;
            toast(`Reconciled: ${finished.map(r => r.account).join(', ')}`);
        }
        if (!box.folder) {
            return html + `<div class="empty-state"><p>No bookkeeper folder is set for this company.</p>
                <p>Set it in <a href="#/settings">Settings</a>, Company: <em>Bookkeeper folder</em>.</p></div>`;
        }
        if (box.exists === false) {
            return html + `<div class="empty-state"><p>The bookkeeper folder <code>${escapeHtml(box.folder)}</code> isn't there.</p><p style="font-size:12px;">In <a href="#/settings">Settings</a>, Company, type the folder, e.g. <code>${escapeHtml(box.example || '~/DATA/Company/Bookkeeper')}</code>.</p></div>`;
        }
        const open = this._files.filter(f => f.error || f.items.length);
        if (!open.length) {
            return html + `<div class="empty-state"><p>Nothing to review.</p>
                <p style="font-size:12px; color:var(--text-muted);">The agent leaves what it prepares in <code>${escapeHtml(box.to_review || (box.folder + '/To review'))}</code>.</p></div>`;
        }
        for (const f of open) {
            html += `<div class="card" style="margin-bottom:16px;">
                <h3 style="margin:0 0 4px;">${escapeHtml(f.title || f.file)}</h3>
                <div style="font-size:12px; color:var(--text-muted); margin-bottom:8px;">
                    ${f.prepared ? `Prepared ${escapeHtml(String(f.prepared))} &middot; ` : ''}
                    ${(f.source || []).map(s => this._link(f.file, s)).join(' &middot; ') || 'no statement'}
                </div>`;
            if (f.error) {
                html += `<p class="error">${escapeHtml(f.error)}</p></div>`;
                continue;
            }
            html += `<div class="table-container"><table><thead><tr>
                <th scope="col">Date</th><th scope="col">Vendor</th><th scope="col">What</th><th scope="col">Account</th>
                <th scope="col" class="amount">Amount</th><th scope="col" class="amount">HST</th><th scope="col">Check</th><th scope="col"></th></tr></thead><tbody>`;
            for (const it of f.items) {
                const flags = [...it.problems.map(p => `<span class="badge badge-rejected" title="${escapeHtml(p)}">Fix</span>`),
                    ...(it.questions.length ? [`<span class="badge badge-pending" title="${escapeHtml(it.questions.join('\n'))}">Question</span>`] : [])];
                html += `<tr>
                    <td>${it.date ? formatDate(it.date) : ''}</td>
                    <td>${escapeHtml(it.vendor || '')}</td>
                    <td>${escapeHtml(this._what(it))}</td>
                    <td>${escapeHtml(this._accountsOf(it))}</td>
                    <td class="amount">${formatCurrency(it.total || 0)}</td>
                    <td class="amount">${this._hstOf(it)}</td>
                    <td>${flags.join(' ') || '<span style="color:var(--success, green);">Ready</span>'}</td>
                    <td style="white-space:nowrap;">${this._isReady(it) ? `<button class="btn btn-sm btn-primary" data-write data-file="${escapeHtml(f.file)}" data-item="${escapeHtml(it.id)}" onclick="BookkeeperInbox.enterOne(this.dataset.file, this.dataset.item)" title="Enter it as prepared, without opening it">Enter</button> ` : ''}<button class="btn btn-sm ${this._isReady(it) ? 'btn-secondary' : 'btn-primary'}" data-write data-file="${escapeHtml(f.file)}" data-item="${escapeHtml(it.id)}" onclick="BookkeeperInbox.review(this.dataset.file, this.dataset.item)">Review</button>
                        <button class="btn btn-sm btn-secondary" data-write data-destructive data-file="${escapeHtml(f.file)}" data-item="${escapeHtml(it.id)}" onclick="BookkeeperInbox.dismiss(this.dataset.file, this.dataset.item)">Dismiss</button></td>
                </tr>`;
            }
            html += '</tbody></table></div></div>';
        }
        return html;
    },

    // The accounts an item posts to, its tax line left out ("Meals",
    // "Meals, Benefits, Promotion"); a payment's is the account it comes from.
    _isTax: ln => /GST|HST|PST|QST|sales tax/i.test(ln.account || ''),
    _accountsOf(it) {
        if (it.kind === 'bill_payment') return `from ${it.paid_from || ''}`;
        if (it.kind === 'deposit') {
            const names = (it.lines || []).map(ln => ln.account).filter((a, i, all) => a && all.indexOf(a) === i);
            return `${names.join(', ')} (to ${it.deposit_to || ''})`;
        }
        if (it.kind === 'reconciliation') return it.account || '';
        if (it.kind === 'hst_return') return 'GST/HST Payable';
        if (it.kind === 'attachment') return `on ${(it.entry && it.entry.paid_from) || it.paid_from || ''}`;
        const names = [];
        for (const ln of it.lines || []) if (!this._isTax(ln) && ln.account && !names.includes(ln.account)) names.push(ln.account);
        return names.join(', ');
    },

    // The HST on an item, or "No HST" (a payment has none to show).
    _hstOf(it) {
        if (['bill_payment', 'deposit', 'reconciliation', 'hst_return', 'attachment'].includes(it.kind)) return '';
        const tax = (it.lines || []).filter(ln => this._isTax(ln)).reduce((s, ln) => s + (Number(ln.amount) || 0), 0);
        return tax ? formatCurrency(Math.round(tax * 100) / 100) : '<span style="color:var(--text-muted);">No HST</span>';
    },

    // "Card charge" for an expense on a credit card account, "Cheque" for
    // one from the bank; a bill or a payment says so.
    _what(it) {
        if (it.kind === 'hst_return') return `GST/HST return ${it.start ? formatDate(it.start) : ''} to ${it.end ? formatDate(it.end) : ''}`;
        if (it.kind === 'reconciliation') return `Reconcile to ${it.statement_date ? formatDate(it.statement_date) : 'statement'}`;
        if (it.kind === 'attachment') return `Attach receipt${it.entry && it.entry.date ? ` to the ${formatDate(it.entry.date)} entry` : ''}`;
        if (it.kind === 'deposit') return `Deposit from ${it.received_from || ''}`;
        if (it.kind === 'bill') return `Bill ${it.number || ''}`.trim();
        if (it.kind === 'bill_payment') return `Payment of ${it.bill_number || 'bill'}`;
        const from = this._accounts.find(a => a.id === it.paid_from_id);
        if (from && from.bank_kind === 'credit_card') return 'Card charge';
        if ((it.lines || []).some(ln => ln.account_id && this._accounts.find(a => a.id === ln.account_id && a.bank_kind === 'credit_card'))) return `Card payment (${it.paid_from || ''})`;
        return `Cheque (${it.paid_from || ''})`;
    },

    // A bank statement: what matched, what's on the statement but not in
    // the books (enter those first), what's in the books but not on the
    // statement (outstanding), and the difference it would start at.
    reviewReconciliation(file, it) {
        this._open = { file, id: it.id, kind: it.kind };
        // A line in the books opens on a double-click (or Enter), as a
        // register line does in QuickBooks: the document behind it, to
        // change or void (openLine). A statement line has nothing to open.
        const row = r => {
            const open = r.link ? ` class="clickable" tabindex="0" data-link="${escapeHtml(r.link)}" title="Double-click to open"
                ondblclick="BookkeeperInbox.openLine(this)" onkeydown="if (event.key === 'Enter') BookkeeperInbox.openLine(this)"` : '';
            return `<tr${open}><td>${r.date ? formatDate(r.date) : ''}</td><td>${escapeHtml(r.description || '')}</td><td class="amount">${formatCurrency(r.amount || 0)}</td></tr>`;
        };
        const table = (title, rows, note) => rows.length ? `<h4 style="margin:14px 0 4px;">${title} (${rows.length})</h4>
            ${note ? `<p style="font-size:12px; margin:0 0 4px; color:var(--text-muted);">${note}</p>` : ''}
            <div class="table-container" style="max-height:220px; overflow:auto;"><table><thead><tr><th scope="col">Date</th><th scope="col">Description</th><th scope="col" class="amount">Amount</th></tr></thead>
            <tbody>${rows.map(row).join('')}</tbody></table></div>` : '';
        const source = (this._files.find(f => f.file === file) || {}).source || [];
        const ok = !it.problems.length;
        openModal(`Reconcile ${escapeHtml(it.account || '')}`, `<div id="bk-recon-review"></div>
            ${source.length ? `<p style="font-size:12px;">Statement: ${source.map(s => this._link(file, s)).join(' &middot; ')}</p>` : ''}
            <div class="form-grid">
              <div class="form-group"><label>Statement date</label><div>${it.statement_date ? formatDate(it.statement_date) : ''}</div></div>
              <div class="form-group"><label>Opening balance</label><div>${formatCurrency(it.opening_balance ?? it.beginning ?? 0)}</div></div>
              <div class="form-group"><label>Closing balance</label><div>${formatCurrency(it.closing_balance || 0)}</div></div>
              <div class="form-group"><label>Difference after matching</label><div><strong style="color:${Math.abs(it.difference || 0) < 0.005 ? 'var(--success, green)' : 'var(--danger, #b00)'};">${formatCurrency(it.difference || 0)}</strong></div></div>
            </div>
            ${it.problems.length ? `<ul style="margin:8px 0; padding-left:18px;">${it.problems.map(p => `<li class="error">${escapeHtml(p)}</li>`).join('')}</ul>` : ''}
            ${it.questions.length ? `<ul style="margin:8px 0; padding-left:18px;">${it.questions.map(q => `<li>${escapeHtml(q)}</li>`).join('')}</ul>` : ''}
            ${table('On the statement, not in the books', it.missing || [], 'Enter these first (the agent may have prepared them above in this inbox); they match as soon as they are in the books.')}
            ${(it.matched || []).length || (it.outstanding || []).length ? '<p style="font-size:12px; margin:10px 0 0; color:var(--text-muted);">Double-click a matched or outstanding line to open it; when you close it, this comes back up to date.</p>' : ''}
            ${table('Matched', it.matched || [])}
            ${table('In the books, not on the statement (outstanding)', it.outstanding || [])}
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" onclick="closeModal()">Close</button>
              <button type="button" class="btn btn-primary" data-write ${ok ? '' : 'disabled title="Fix the items above first"'} onclick="BookkeeperInbox.startReconciliation()">Start reconciliation</button>
            </div>`, { wide: true });
        document.getElementById('modal')?.classList.add('modal--wide');
    },

    // A matched or outstanding line, opened over the inbox as a register
    // line opens (App.openOver). Once that document and anything opened
    // from it (Edit, Void) is closed, the inbox is drawn again and this
    // statement's review reopens, matched afresh against the books.
    openLine(tr) {
        const link = tr && tr.dataset.link;
        const back = this._open;
        if (!link || !back) return;
        if (App.openOver(null, link) !== false) { location.hash = link; return; }
        this._watchBack(back.file, back.id, link);
    },

    _watchBack(file, id, link) {
        clearInterval(this._backTimer);
        const started = Date.now();
        let opened = false, hiddenSince = null, seq = App._navSeq;
        const stop = () => { clearInterval(this._backTimer); this._backTimer = null; };
        const path = h => String(h || '').replace(/\?.*$/, '');
        // a void moves on to the document's own list (#/expenses after an
        // expense's Void): that is the way back here too
        const list = path(App.pageUnder('#' + String(link).replace(/^#/, '')));
        this._backTimer = setInterval(async () => {
            const overlay = $('#modal-overlay');
            const shown = overlay && !overlay.classList.contains('hidden');
            const review = document.getElementById('bk-recon-review');
            // the review gone from the dialog: the document took its place
            // (shown or, a quick Void, closed already)
            if (!review) opened = true;
            if (shown) {
                hiddenSince = null;
                if (review && opened) return stop();   // the review is back already
                if (review && Date.now() - started > 15000) return stop();  // it never opened
                return;
            }
            // closed: wait out a moment's gap (the review giving way to the
            // document, or a save's redraw: App.refresh closes the document,
            // redraws the page, then opens it again)
            if (seq !== App._navSeq) { seq = App._navSeq; hiddenSince = null; }
            hiddenSince = hiddenSince || Date.now();
            if (Date.now() - hiddenSince < 800) return;
            stop();
            if (!opened) return;                       // the review itself was closed
            const here = path(location.hash);
            if (here !== '#/bookkeeper' && here !== list) return;
            await App.navigate('#/bookkeeper');
            this.review(file, id);
        }, 200);
    },

    async startReconciliation() {
        const { file, id } = this._open || {};
        try {
            const r = await API.post(`/bookkeeper/inbox/${encodeURIComponent(file)}/${encodeURIComponent(id)}/reconcile`, {});
            closeModal();
            toast('Reconciliation started with the statement\'s items ticked. Check the difference is $0.00 and finish it.');
            await App.navigate('#/banking');
            BankingPage.showReconcileView(r.reconciliation_id);
        } catch (err) { toast(err.message, 'error'); }
    },

    // The quarter's return, line by line as NETFILE asks for it, with the
    // late ITCs and the carry-forward (held back / claimed, both editable),
    // then the payment once it's filed and paid.
    reviewHst(file, it) {
        this._open = { file, id: it.id, kind: it.kind, hst: it };
        const money = v => formatCurrency(v || 0);
        const row = (line, label, value, extra = '') => `<tr><td>${line}</td><td>${label}</td><td class="amount" ${extra}>${value}</td></tr>`;
        openModal(`GST/HST return — ${formatDate(it.start)} to ${formatDate(it.end)}`, `
            ${it.problems.length ? `<ul style="margin:0 0 8px; padding-left:18px;">${it.problems.map(p => `<li class="error">${escapeHtml(p)}</li>`).join('')}</ul>` : ''}
            ${it.questions.length ? `<ul style="margin:0 0 8px; padding-left:18px;">${it.questions.map(q => `<li>${escapeHtml(q)}</li>`).join('')}</ul>` : ''}
            <div class="table-container"><table><thead><tr><th scope="col">Line</th><th scope="col">For NETFILE</th><th scope="col" class="amount">Amount</th></tr></thead><tbody>
              ${row('101', 'Sales and other revenue', money(it.line_101))}
              ${row('103', 'GST/HST collected or collectible', money(it.line_103))}
              ${row('105', 'Total GST/HST and adjustments', money(it.line_105))}
              ${row('106', 'ITCs (see below)', `<strong id="hst-106">${money(it.line_106)}</strong>`)}
              ${row('108', 'Total ITCs and adjustments', `<span id="hst-108">${money(it.line_108)}</span>`)}
              ${row('109', 'Net tax', `<strong id="hst-109">${money(it.line_109)}</strong>`)}
              ${row('115', 'Amount owing', `<strong id="hst-115">${money(it.line_115)}</strong>`)}
            </tbody></table></div>
            <h4 style="margin:14px 0 4px;">Line 106, ITCs</h4>
            <div class="table-container"><table><tbody>
              ${row('', 'ITCs in the books for the quarter', money(it.itc_period))}
              ${row('', 'ITCs entered after the last return was filed', money(it.late_itc))}
              <tr><td></td><td><label for="hst-claimed">Carried forward ITCs claimed</label> <span style="font-size:11px; color:var(--text-muted);">(${money(it.carry_before)} available)</span></td>
                  <td class="amount"><input id="hst-claimed" type="number" step="0.01" min="0" value="${Number(it.claimed || 0).toFixed(2)}" oninput="BookkeeperInbox.hstRecalc()" style="width:120px; text-align:right;"></td></tr>
              <tr><td></td><td><label for="hst-held">ITCs held back to carry forward</label></td>
                  <td class="amount"><input id="hst-held" type="number" step="0.01" min="0" value="${Number(it.held || 0).toFixed(2)}" oninput="BookkeeperInbox.hstRecalc()" style="width:120px; text-align:right;"></td></tr>
              ${row('', 'Carried forward after this return', `<span id="hst-carry">${money(it.carry_after)}</span>`)}
            </tbody></table></div>
            <p style="font-size:11px; color:var(--text-muted); margin:6px 0 0;">Suggested: hold back the smallest multiple of $5,000 that keeps the return payable; claim the largest multiple of $5,000 carried forward that keeps it payable. ITCs can be claimed within four years.</p>
            <h4 style="margin:14px 0 4px;">Once it's filed and paid</h4>
            <div class="form-grid">
              <div class="form-group"><label for="hst-date">Date paid</label><input id="hst-date" type="date" value="${todayISO()}"></div>
              <div class="form-group"><label for="hst-amount">Amount paid</label><input id="hst-amount" type="number" step="0.01" value="${Number(it.line_115 || 0).toFixed(2)}"></div>
              <div class="form-group"><label for="hst-from">Paid from</label><select id="hst-from">${this._accounts.filter(a => a.bank_kind === 'bank').map(a => `<option ${a.name === 'RBC - Can $' ? 'selected' : ''}>${escapeHtml(a.name)}</option>`).join('')}</select></div>
              <div class="form-group"><label for="hst-ref">Confirmation no.</label><input id="hst-ref" placeholder="RBC's confirmation number"></div>
            </div>
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" onclick="closeModal()">Close</button>
              <button type="button" class="btn btn-primary" data-write ${it.problems.length ? 'disabled' : ''} onclick="BookkeeperInbox.hstPaid()">Record payment</button>
            </div>`, { wide: true });
        document.getElementById('modal')?.classList.add('modal--wide');
    },

    hstRecalc() {
        const it = (this._open || {}).hst;
        if (!it) return;
        const n = id => parseFloat(document.getElementById(id)?.value) || 0;
        const r2 = x => Math.round(x * 100) / 100;
        const l106 = r2(it.itc_period + it.late_itc + n('hst-claimed') - n('hst-held'));
        const l109 = r2(it.line_103 - l106);
        const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = formatCurrency(v); };
        set('hst-106', l106); set('hst-108', l106); set('hst-109', l109); set('hst-115', Math.max(l109, 0));
        set('hst-carry', r2(it.carry_before + n('hst-held') - n('hst-claimed')));
        const amt = document.getElementById('hst-amount');
        if (amt) amt.value = Math.max(l109, 0).toFixed(2);
    },

    async hstPaid() {
        const { file, id } = this._open || {};
        const v = x => document.getElementById(x)?.value;
        try {
            const r = await API.post(`/bookkeeper/inbox/${encodeURIComponent(file)}/${encodeURIComponent(id)}/hst-paid`, {
                date: v('hst-date'), amount: parseFloat(v('hst-amount')) || 0, paid_from: v('hst-from'),
                reference: (v('hst-ref') || '').trim() || null,
                held: parseFloat(v('hst-held')) || 0, claimed: parseFloat(v('hst-claimed')) || 0,
            });
            closeModal();
            toast(`GST/HST payment recorded. ITCs carried forward: ${formatCurrency(r.carry_forward)}.${r.report ? ` The return is saved as ${r.report.split('/').slice(-3).join('/')}.` : ''}`);
            App.navigate('#/bookkeeper');
        } catch (err) { toast(err.message, 'error'); }
    },

    // A scanned receipt and the entry it was matched to, side by side;
    // Attach puts the receipt on that entry (nothing on it changes).
    reviewAttachment(file, it) {
        this._open = { file, id: it.id, kind: it.kind };
        const e = it.entry || {};
        const source = ((this._files.find(f => f.file === file) || {}).source || []).filter(s => s.name === it.file);
        const notes = [...it.problems.map(p => `<li class="error">${escapeHtml(p)}</li>`),
            ...it.questions.map(q => `<li>${escapeHtml(q)}</li>`)].join('');
        const row = (label, a, b) => `<tr><td>${label}</td><td>${a}</td><td>${b}</td></tr>`;
        openModal('Review — Receipt', `
            ${notes ? `<ul style="margin:0 0 10px; padding-left:18px;">${notes}</ul>` : ''}
            <p style="font-size:12px;">Receipt: ${source.length ? source.map(s => this._link(file, s)).join(' &middot; ') : escapeHtml(it.file || '')}</p>
            <div class="table-container"><table><thead><tr><th scope="col"></th><th scope="col">Receipt</th><th scope="col">Entry in the books</th></tr></thead><tbody>
              ${row('Date', it.date ? formatDate(it.date) : '', e.date ? formatDate(e.date) : '')}
              ${row('Vendor', escapeHtml(it.vendor || ''), escapeHtml(e.payee || ''))}
              ${row('Amount', it.total != null ? formatCurrency(it.total) : '', e.amount != null ? formatCurrency(e.amount) : '')}
              ${row('Paid with', escapeHtml(it.paid_from || ''), escapeHtml(e.paid_from || ''))}
              ${row('Attached now', '', escapeHtml((e.attachments || []).join(', ') || 'nothing'))}
            </tbody></table></div>
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" onclick="closeModal()">Close</button>
              ${e.link ? `<button type="button" class="btn btn-secondary" data-link="${escapeHtml(e.link)}" onclick="closeModal(); location.hash = this.dataset.link">Open the entry</button>` : ''}
              <button type="button" class="btn btn-primary" data-write ${it.problems.length ? 'disabled title="Fix the items above first"' : ''} onclick="BookkeeperInbox.attach()">Attach</button>
            </div>`, { wide: true });
        document.getElementById('modal')?.classList.add('modal--wide');
    },

    async attach() {
        const { file, id } = this._open || {};
        const it = this._find(file, id);
        if (!it) return;
        try {
            await this._post(file, it, false);
            closeModal();
            toast(`Attached ${it.file || 'the receipt'} to the ${it.entry && it.entry.date ? formatDate(it.entry.date) : ''} ${it.vendor || ''} entry`);
            App.navigate('#/bookkeeper');
        } catch (err) { toast(err.message, 'error'); }
    },

    _link(file, s) {
        return `<a href="/api/bookkeeper/statement/${encodeURIComponent(file)}/${Number(s.n)}" target="_blank" rel="noopener">${escapeHtml(s.name)}</a>`;
    },

    // In each file's own order (a statement's deposits and charges come
    // before its reconciliation, which then matches them as it reloads).
    _ready() {
        const out = [];
        for (const f of this._files) for (const it of f.items || []) {
            if (this._isReady(it)) out.push([f.file, it]);
        }
        return out;
    },
    // No question and nothing to fix: it can go in as prepared, from its
    // own row (John, 26 Dec 2026) or with Enter all ready.
    _isReady(it) {
        return !['reconciliation', 'hst_return'].includes(it.kind) && !it.problems.length && !it.questions.length;
    },

    _find(file, id) {
        const f = this._files.find(x => x.file === file);
        return f ? f.items.find(i => String(i.id) === String(id)) : null;
    },

    // A sub-account reads as in the Chart of Accounts, under its parent:
    // "Office & general: Cleaning", and the list is in that order, so a
    // sub-account sits with its parent rather than alone under its own
    // letter. (accountLabel escapes already: escaping it again showed
    // "Office &amp; general".)
    _acctPath(a) {
        const byId = this._acctById || (this._acctById = new Map(this._accounts.map(x => [x.id, x])));
        const parts = [], seen = new Set();
        for (let c = a; c && !seen.has(c.id); c = byId.get(c.parent_id)) {
            seen.add(c.id);
            parts.unshift(c.name);
        }
        return parts.join(': ');
    },

    _acctOptions(selected) {
        const shown = this._accounts.map(a => [a, this._acctPath(a)]).sort(([a, x], [b, y]) =>
            (a.account_number || '\uffff').localeCompare(b.account_number || '\uffff', undefined, { numeric: true })
            || x.localeCompare(y, undefined, { sensitivity: 'base' }));
        return '<option value="">— pick an account —</option>' + shown.map(([a, path]) =>
            `<option value="${a.id}" ${a.id === selected ? 'selected' : ''}>${accountLabel(a, path)}</option>`).join('');
    },

    _lineRow(ln = {}) {
        return `<tr class="bk-line">
            <td>${AccountQuickAdd.picker(`<select class="bk-acct" aria-label="Account" data-named="${escapeHtml(!ln.account_id && ln.account ? ln.account : '')}">${this._acctOptions(ln.account_id)}</select>`, 'bookkeeper')}</td>
            <td><input class="bk-amt" type="number" step="0.01" aria-label="Amount" value="${ln.amount == null ? '' : Number(ln.amount).toFixed(2)}" oninput="BookkeeperInbox.total()" style="width:110px; text-align:right;"></td>
            <td><input class="bk-memo" aria-label="Memo" value="${escapeHtml(ln.memo || '')}"></td>
            <td><button type="button" class="btn btn-sm btn-secondary" aria-label="Remove line" onclick="this.closest('tr').remove(); BookkeeperInbox.total()">&times;</button></td>
        </tr>`;
    },

    total() {
        let t = 0;
        document.querySelectorAll('#bk-lines .bk-amt').forEach(i => { t += parseFloat(i.value) || 0; });
        const el = document.getElementById('bk-total');
        if (el) el.textContent = formatCurrency(Math.round(t * 100) / 100);
    },

    review(file, id) {
        const it = this._find(file, id);
        if (!it) return;
        if (it.kind === 'reconciliation') return this.reviewReconciliation(file, it);
        if (it.kind === 'hst_return') return this.reviewHst(file, it);
        if (it.kind === 'attachment') return this.reviewAttachment(file, it);
        if (it.kind === 'deposit') return this.reviewDeposit(file, it);
        this._open = { file, id, kind: it.kind, bill_id: it.bill_id };
        const notes = [...it.problems.map(p => `<li class="error">${escapeHtml(p)}</li>`),
            ...it.questions.map(q => `<li>${escapeHtml(q)}</li>`)].join('');
        const source = (this._files.find(f => f.file === file) || {}).source || [];
        const paidFrom = it.kind !== 'bill' ? `<div class="form-group"><label for="bk-from">${it.kind === 'bill_payment' ? 'Pay from' : 'Paid from'}</label>
            <select id="bk-from">${this._acctOptions(it.paid_from_id)}</select></div>` : '';
        const body = it.kind === 'bill_payment'
            ? `<div class="form-group"><label for="bk-amount">Amount</label><input id="bk-amount" type="number" step="0.01" value="${it.total == null ? '' : Number(it.total).toFixed(2)}"></div>
               <div class="form-group"><label>Bill</label><div>${escapeHtml(it.bill_number || '')}${it.bill_balance != null ? ` (open ${formatCurrency(it.bill_balance)})` : ''}</div></div>
               <div class="form-group"><label for="bk-ref">Cheque no. / reference</label><input id="bk-ref" value="${escapeHtml(it.reference || '')}"></div>`
            : `<table style="width:100%; margin-top:8px;"><thead><tr><th scope="col">Account</th><th scope="col" class="amount">Amount</th><th scope="col">Memo</th><th scope="col"><span class="visually-hidden">Remove</span></th></tr></thead>
                <tbody id="bk-lines">${it.lines.map(l => this._lineRow(l)).join('')}</tbody></table>
               <div style="display:flex; justify-content:space-between; margin-top:6px;">
                 <button type="button" class="btn btn-sm btn-secondary" onclick="document.getElementById('bk-lines').insertAdjacentHTML('beforeend', BookkeeperInbox._lineRow())">+ Line</button>
                 <strong>Total <span id="bk-total"></span></strong></div>`;
        openModal(`Review — ${this.KIND[it.kind] || it.kind}`, `
            ${notes ? `<ul style="margin:0 0 10px; padding-left:18px;">${notes}</ul>` : ''}
            ${source.length ? `<p style="font-size:12px;">Statement: ${source.map(s => this._link(file, s)).join(' &middot; ')}</p>` : ''}
            <form onsubmit="event.preventDefault(); BookkeeperInbox.enter()">
              <div class="form-grid">
                ${it.payee ? `<div class="form-group"><label>Payee</label><div id="bk-payee" data-customer="${Number(it.customer_id)}">${escapeHtml(it.payee)} <span style="font-size:11px; color:var(--text-muted);">(customer)</span></div></div>`
                    : `<div class="form-group"><label for="bk-vendor">Vendor</label>${VendorQuickAdd.html(this._vendors, { id: 'bk-vendor', required: false })}</div>`}
                <div class="form-group"><label for="bk-date">Date</label><input id="bk-date" type="date" value="${escapeHtml(it.date || '')}"></div>
                ${it.kind !== 'bill_payment' ? `<div class="form-group"><label for="bk-number">${it.kind === 'bill' ? 'Bill no.' : 'Reference'}</label><input id="bk-number" value="${escapeHtml(it.number || '')}"></div>` : ''}
                ${paidFrom}
                <div class="form-group full-width"><label for="bk-memo">Memo</label><input id="bk-memo" value="${escapeHtml(it.memo || '')}"></div>
              </div>
              ${body}
              <div class="form-actions">
                <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
                <button type="submit" class="btn btn-primary" data-write>Enter</button>
              </div>
            </form>`, { wide: true });
        document.getElementById('modal')?.classList.add('modal--wide');
        this._pickVendor(it);
        this.total();
    },

    // A deposit, as Make Deposits takes money received straight from
    // another account: the bank it goes into, who it came from (a vendor or
    // a customer, typed into, or "+ New Vendor" / "+ New Customer"), and
    // its lines. Enter saves it through /deposits.
    reviewDeposit(file, it) {
        this._open = { file, id: it.id, kind: it.kind };
        const notes = [...it.problems.map(p => `<li class="error">${escapeHtml(p)}</li>`),
            ...it.questions.map(q => `<li>${escapeHtml(q)}</li>`)].join('');
        const source = (this._files.find(f => f.file === file) || {}).source || [];
        const banks = this._accounts.filter(a => a.bank_kind === 'bank' || a.id === it.deposit_to_id);
        // a name, a bank or an account not found is fixed here; one already
        // in the books is not entered again
        const twin = it.problems.some(p => /already in the books/.test(p));
        openModal(`Review — Deposit from ${escapeHtml(it.received_from || '')}`, `
            ${notes ? `<ul style="margin:0 0 10px; padding-left:18px;">${notes}</ul>` : ''}
            ${source.length ? `<p style="font-size:12px;">Statement: ${source.map(s => this._link(file, s)).join(' &middot; ')}</p>` : ''}
            <form onsubmit="event.preventDefault(); BookkeeperInbox.enter()">
              <div class="form-grid">
                <div class="form-group"><label for="bk-to">Deposit to</label>
                  <select id="bk-to"><option value="">— pick the bank —</option>${banks.map(a => `<option value="${a.id}" ${a.id === it.deposit_to_id ? 'selected' : ''}>${accountLabel(a, this._acctPath(a))}</option>`).join('')}</select></div>
                <div class="form-group"><label for="bk-date">Date</label><input id="bk-date" type="date" value="${escapeHtml(it.date || '')}"></div>
                <div class="form-group"><label for="bk-received">Received from</label>
                  <select id="bk-received" data-search onchange="BookkeeperInbox.receivedChanged()">${this._receivedOptions(it)}</select>
                  <div id="bk-received-new" style="display:none; margin-top:8px; padding:8px; border:1px solid var(--gray-300); border-radius:4px; background:var(--primary-light);">
                    <div id="bk-received-new-title" style="font-weight:700; font-size:11px; margin-bottom:6px;"></div>
                    <input id="bk-received-new-name" placeholder="Name *" aria-label="New name" aria-required="true" maxlength="200" style="width:100%;">
                    <div style="font-size:11px; color:var(--text-muted); margin-top:4px;">Added when you click Enter.</div>
                  </div></div>
                <div class="form-group"><label for="bk-number">Reference</label><input id="bk-number" value="${escapeHtml(it.reference || '')}"></div>
                <div class="form-group full-width"><label for="bk-memo">Memo</label><input id="bk-memo" value="${escapeHtml(it.memo || '')}"></div>
              </div>
              <table style="width:100%; margin-top:8px;"><thead><tr><th scope="col">From account</th><th scope="col" class="amount">Amount</th><th scope="col">Memo</th><th scope="col"><span class="visually-hidden">Remove</span></th></tr></thead>
                <tbody id="bk-lines">${it.lines.map(l => this._lineRow(l)).join('')}</tbody></table>
              <div style="display:flex; justify-content:space-between; margin-top:6px;">
                <button type="button" class="btn btn-sm btn-secondary" onclick="document.getElementById('bk-lines').insertAdjacentHTML('beforeend', BookkeeperInbox._lineRow())">+ Line</button>
                <strong>Total <span id="bk-total"></span></strong></div>
              <div class="form-actions">
                <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
                <button type="submit" class="btn btn-primary" data-write ${twin ? 'disabled title="This deposit is already in the books: Dismiss it, or Cancel"' : ''}>Enter</button>
              </div>
            </form>`, { wide: true });
        document.getElementById('modal')?.classList.add('modal--wide');
        if (!it.vendor_id && !it.customer_id && it.received_from) {
            // not on either list: "+ New Vendor" with the statement's name
            const sel = document.getElementById('bk-received');
            if (sel) { sel.value = '__newv__'; sel.dispatchEvent(new Event('change', { bubbles: true })); }
            const n = document.getElementById('bk-received-new-name');
            if (n) n.value = it.received_from;
        }
        this.total();
    },

    // Received From's list, as Make Deposits': customers, then vendors
    // (c:<id>, v:<id>), and "+ New Customer" / "+ New Vendor".
    _receivedOptions(it) {
        const opt = (kind, x, hit) => `<option value="${kind}:${x.id}" ${hit ? 'selected' : ''}>${escapeHtml(x.name || '')}</option>`;
        const add = VendorQuickAdd.canAdd() ? '<option value="__newc__">+ New Customer</option><option value="__newv__">+ New Vendor</option>' : '';
        return '<option value=""></option>' + add
            + (this._customers.length ? `<optgroup label="Customers">${this._customers.map(c => opt('c', c, !it.vendor_id && c.id === it.customer_id)).join('')}</optgroup>` : '')
            + (this._vendors.length ? `<optgroup label="Vendors">${this._vendors.map(v => opt('v', v, v.id === it.vendor_id)).join('')}</optgroup>` : '');
    },

    receivedChanged() {
        const sel = document.getElementById('bk-received');
        const box = document.getElementById('bk-received-new');
        if (!sel || !box) return;
        const kind = sel.value === '__newc__' ? 'Customer' : sel.value === '__newv__' ? 'Vendor' : null;
        box.style.display = kind ? 'block' : 'none';
        if (kind) document.getElementById('bk-received-new-title').textContent = `Quick Add ${kind}`;
    },

    // The deposit's Received From as an id: a new customer or vendor typed
    // under "+ New" is set up now (or the one already on the list by that
    // name is taken).
    async _ensureReceived() {
        const sel = document.getElementById('bk-received');
        const value = sel ? sel.value : '';
        if (value !== '__newc__' && value !== '__newv__') return;
        const customer = value === '__newc__';
        const name = (document.getElementById('bk-received-new-name')?.value || '').trim();
        if (!name) throw new Error(`Enter a name for the new ${customer ? 'customer' : 'vendor'}.`);
        const list = customer ? this._customers : this._vendors;
        const made = list.find(x => String(x.name || '').trim().toLowerCase() === name.toLowerCase())
            || await API.post(customer ? '/customers' : '/vendors', { name });
        if (!list.some(x => x.id === made.id)) list.push(made);
        const v = `${customer ? 'c' : 'v'}:${made.id}`;
        if (!sel.querySelector(`option[value="${v}"]`)) sel.insertAdjacentHTML('beforeend', `<option value="${v}">${escapeHtml(made.name)}</option>`);
        sel.value = v;
        sel.dispatchEvent(new Event('change', { bubbles: true }));
    },

    _depositPayload(it, fromForm, { newName = false } = {}) {
        const v = id => document.getElementById(id)?.value;
        const num = x => Math.round((parseFloat(x) || 0) * 100) / 100;
        let who = { vendor_id: it.vendor_id || null, customer_id: it.vendor_id ? null : (it.customer_id || null) };
        if (fromForm) {
            const got = v('bk-received') || '';
            const m = /^([cv]):(\d+)$/.exec(got);
            if (m) who = m[1] === 'c' ? { customer_id: Number(m[2]), vendor_id: null } : { vendor_id: Number(m[2]), customer_id: null };
            else if (newName && (got === '__newc__' || got === '__newv__')) {
                if (!(v('bk-received-new-name') || '').trim()) throw new Error('Enter a name for the new ' + (got === '__newc__' ? 'customer.' : 'vendor.'));
                who = { vendor_id: -1, customer_id: null };   // set up on Enter
            } else who = { vendor_id: null, customer_id: null };
        }
        const toId = fromForm ? parseInt(v('bk-to'), 10) || null : it.deposit_to_id;
        const date = fromForm ? v('bk-date') : it.date;
        const memo = fromForm ? v('bk-memo') : it.memo;
        const reference = fromForm ? (v('bk-number') || '').trim() : it.reference;
        const lines = fromForm
            ? Array.from(document.querySelectorAll('#bk-lines .bk-line')).map(tr => ({
                account_id: parseInt(tr.querySelector('.bk-acct').value, 10) || null,
                amount: num(tr.querySelector('.bk-amt').value),
                description: tr.querySelector('.bk-memo').value || null,
            })).filter(l => l.account_id || l.amount)
            : it.lines.map(l => ({ account_id: l.account_id, amount: num(l.amount), description: l.memo || null }));
        if (!toId) throw new Error('Pick the bank it goes into.');
        if (!who.vendor_id && !who.customer_id) throw new Error('Pick who it was received from.');
        if (!date) throw new Error('Enter the date.');
        if (!lines.length || lines.some(l => !l.account_id)) throw new Error('Every line needs an account.');
        if (lines.some(l => !l.amount)) throw new Error('Every line needs an amount.');
        const total = Math.round(lines.reduce((s, l) => s + l.amount, 0) * 100) / 100;
        if (total <= 0) throw new Error('The deposit comes to $0.00 or less.');
        const name = who.customer_id ? { customer_id: who.customer_id } : { vendor_id: who.vendor_id };
        return ['/deposits', {
            deposit_to_account_id: toId, date, reference: reference || null,
            total, line_ids: [],
            other_lines: lines.map(l => ({ account_id: l.account_id, amount: l.amount, ...name, memo: l.description || memo || null })),
        }];
    },

    // The vendor the agent named: picked when the books have it; when they
    // don't, "+ New Vendor" opens with the statement's name filled in, so a
    // new vendor is added here (Save, or simply Enter) without leaving the
    // review.
    _pickVendor(it) {
        const sel = document.getElementById('bk-vendor');
        if (!sel || it.payee) return;
        if (it.vendor_id) { sel.value = String(it.vendor_id); return; }
        if (it.vendor) VendorQuickAdd.prefill('bk-vendor', it.vendor, this._vendors);
    },

    // The item as the form now has it (or, for Enter all ready, as prepared).
    _payload(it, fromForm, { newVendor = false } = {}) {
        if (it.kind === 'deposit') return this._depositPayload(it, fromForm, { newName: newVendor });
        const v = id => document.getElementById(id)?.value;
        const num = x => Math.round((parseFloat(x) || 0) * 100) / 100;
        // newVendor: the check before Enter, when "+ New Vendor" with a name
        // counts as chosen (it is created only once the rest is in order)
        const pendingNew = newVendor && v('bk-vendor') === VendorQuickAdd.NEW;
        if (pendingNew && !(document.getElementById('bk-vendor-new-name')?.value || '').trim()) {
            throw new Error('Enter a name for the new vendor.');
        }
        // an expense paid to a customer: its name is the payee, no vendor
        const payee = it.kind === 'expense' && it.payee && it.customer_id ? it.payee : null;
        const vendorId = payee ? null : pendingNew ? -1 : (fromForm ? parseInt(v('bk-vendor'), 10) || null : it.vendor_id);
        const date = fromForm ? v('bk-date') : it.date;
        const memo = fromForm ? v('bk-memo') : it.memo;
        const number = fromForm ? (v('bk-number') || '').trim() : it.number;
        const fromId = fromForm ? parseInt(v('bk-from'), 10) || null : it.paid_from_id;
        const lines = fromForm
            ? Array.from(document.querySelectorAll('#bk-lines .bk-line')).map(tr => ({
                account_id: parseInt(tr.querySelector('.bk-acct').value, 10) || null,
                amount: num(tr.querySelector('.bk-amt').value),
                description: tr.querySelector('.bk-memo').value || null,
            })).filter(l => l.account_id || l.amount)
            : it.lines.map(l => ({ account_id: l.account_id, amount: num(l.amount), description: l.memo || null }));
        if (!vendorId && !payee) throw new Error('Pick the vendor.');
        if (!date) throw new Error('Enter the date.');
        if (it.kind === 'bill_payment') {
            const amount = num(fromForm ? v('bk-amount') : it.total);
            if (!it.bill_id) throw new Error('The bill this pays isn\'t entered yet.');
            if (!fromId) throw new Error('Pick the account it was paid from.');
            return ['/bill-payments', {
                vendor_id: vendorId, date, amount, method: it.method || 'ach',
                check_number: (fromForm ? v('bk-ref') : it.reference) || null,
                pay_from_account_id: fromId, notes: memo || null,
                allocations: [{ bill_id: it.bill_id, amount }],
            }];
        }
        if (!lines.length || lines.some(l => !l.account_id)) throw new Error('Every line needs an account.');
        if (it.kind === 'bill') {
            return ['/bills', {
                vendor_id: vendorId, date, bill_number: number || null, notes: memo || null,
                terms: 'Due on receipt', tax_rate: 0,
                lines: lines.map(l => ({ account_id: l.account_id, amount: l.amount, description: l.description })),
            }];
        }
        if (!fromId) throw new Error('Pick the account it was paid from.');
        return ['/expenses', {
            date, vendor_id: vendorId, ...(payee ? { payee } : {}), paid_from_account_id: fromId,
            amount: Math.round(lines.reduce((s, l) => s + l.amount, 0) * 100) / 100,
            lines, reference: number || null, memo: memo || null,
        }];
    },

    async _post(file, it, fromForm) {
        if (it.kind === 'attachment') {
            return API.post(`/bookkeeper/inbox/${encodeURIComponent(file)}/${encodeURIComponent(it.id)}/attach`, {});
        }
        const [url, body] = this._payload(it, fromForm);
        const saved = await API.post(url, body);
        // a deposit is its transaction: /deposits answers {transaction_id}
        if (it.kind === 'deposit') {
            return API.post(`/bookkeeper/inbox/${encodeURIComponent(file)}/${encodeURIComponent(it.id)}/entered`,
                { entity_type: 'deposit', entity_id: saved.transaction_id });
        }
        const type = it.kind === 'bill' ? 'bill' : (it.kind === 'expense' ? 'expense' : 'bill_payment');
        return API.post(`/bookkeeper/inbox/${encodeURIComponent(file)}/${encodeURIComponent(it.id)}/entered`,
            { entity_type: type, entity_id: saved.id });
    },

    async enter() {
        const { file, id } = this._open || {};
        const it = this._find(file, id);
        if (!it) return;
        try {
            if ((it.missing_statement || []).length) {
                // the statement is to go on this one and isn't there
                throw new Error(`The statement isn't in To review or Drop (${it.missing_statement.join(', ')}), so it can't be attached. Put it there and open the inbox again.`);
            }
            this._payload(it, true, { newVendor: true });  // the form's own checks first
            if (it.kind === 'deposit') {
                await this._ensureReceived();
            } else {
                const vid = await VendorQuickAdd.ensure('bk-vendor', { required: false });
                if (vid && !this._vendors.some(v => v.id === vid)) {
                    this._vendors.push({ id: vid, name: document.getElementById('bk-vendor')?.selectedOptions[0]?.textContent || '' });
                }
            }
            const res = await this._post(file, it, true);
            closeModal();
            if (res && (res.missing || []).length) toast(`Entered, but the statement wasn't found, so it isn't attached: ${res.missing.join(', ')}`, 'error');
            else toast(`Entered: ${it.vendor || ''} ${formatCurrency(it.total || 0)}`);
            App.navigate('#/bookkeeper');
        } catch (err) { toast(err.message, 'error'); }
    },

    // One ready item entered from its row, as prepared, without opening it
    // (John, 26 Dec 2026: "a lot of them don't need to be opened").
    async enterOne(file, id) {
        const it = this._find(file, id);
        if (!it || !this._isReady(it)) return;
        try {
            if ((it.missing_statement || []).length) {
                throw new Error(`The statement isn't in To review or Drop (${it.missing_statement.join(', ')}), so it can't be attached. Put it there and open the inbox again.`);
            }
            const res = await this._post(file, it, false);
            if (res && (res.missing || []).length) toast(`Entered, but the statement wasn't found, so it isn't attached: ${res.missing.join(', ')}`, 'error');
            else toast(`Entered: ${it.vendor || ''} ${formatCurrency(it.total || 0)}`);
        } catch (err) { toast(err.message, 'error'); }
        App.navigate('#/bookkeeper');
    },

    async enterReady() {
        const ready = this._ready();
        let done = 0;
        const failed = [];
        for (const [file, it] of ready) {
            try { await this._post(file, it, false); done += 1; } catch (err) { failed.push(`${it.vendor} ${it.date}: ${err.message}`); }
        }
        toast(`Entered ${done} of ${ready.length}${failed.length ? `; not entered: ${failed.join('; ')}` : ''}`, failed.length ? 'error' : 'success');
        App.navigate('#/bookkeeper');
    },

    async dismiss(file, id) {
        const it = this._find(file, id);
        if (!it || !confirm(`Leave out ${it.vendor || 'this item'} ${formatCurrency(it.total || 0)}? It won't be entered.`)) return;
        try {
            await API.post(`/bookkeeper/inbox/${encodeURIComponent(file)}/${encodeURIComponent(id)}/dismiss`, {});
            App.navigate('#/bookkeeper');
        } catch (err) { toast(err.message, 'error'); }
    },
};

// A line's account can be a new one (as QuickBooks' "<Add New>"): the Add
// button beside it opens the chart's quick add under the line, filled in
// with the account the agent named when the chart has no such account
// ("Office & general: Cleaning" offers Cleaning under Office & general).
// The new account goes on every account list in the window and is picked
// on its line.
if (typeof AccountQuickAdd !== 'undefined') {
    AccountQuickAdd.register('bookkeeper', {
        types: ['expense', 'cogs', 'asset', 'liability', 'equity', 'income'],
        compact: true,
        chart: () => BookkeeperInbox._accounts,
        added: () => {
            BookkeeperInbox._acctById = null;
            document.querySelectorAll('#bk-lines select.bk-acct, #bk-from').forEach(sel => {
                const value = sel.value;
                sel.innerHTML = BookkeeperInbox._acctOptions(null);
                sel.value = value;
            });
        },
        suggest: (select, panel) => {
            const named = (select.dataset.named || '').trim();
            if (!named) return;
            const parts = named.split(':').map(x => x.trim()).filter(Boolean);
            const name = parts.pop();
            panel.querySelector('.aqa-name').value = name;
            if (!parts.length) return;
            const parentName = parts.join(': ').toLowerCase();
            const parent = BookkeeperInbox._accounts.find(a =>
                BookkeeperInbox._acctPath(a).toLowerCase() === parentName && !a.bank_kind);
            if (!parent) return;
            const type = panel.querySelector('.aqa-type');
            if ([...type.options].some(o => o.value === parent.account_type)) {
                type.value = parent.account_type;
                AccountQuickAdd._parents(panel);
            }
            panel.querySelector('.aqa-parent').value = String(parent.id);
        },
    });
}
