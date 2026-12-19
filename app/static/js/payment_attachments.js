/**
 * Attach File on Receive Payments (John's build): the cheque received
 * with a payment is attached to the payment once it is saved, as
 * QuickBooks keeps it. Since SlowBooks 2.33.0 the payment's and the bill
 * payment's views draw their own Attachments box (#1547), so John's own
 * box there is retired.
 */

document.addEventListener('DOMContentLoaded', () => {
    // Receive Payments: Attach File, attached once the payment is saved
    if (typeof PaymentsPage !== 'undefined' && PaymentsPage.qbSave && typeof AttachFile !== 'undefined') {
        const baseShow = PaymentsPage.showForm;
        PaymentsPage.showForm = async function () {
            const r = await baseShow.apply(PaymentsPage, arguments);
            const form = document.getElementById('payment-form');
            const memo = form && form.querySelector('.qbr-memo');
            if (memo && !form.querySelector('.qb-attach')) {
                const holder = document.createElement('div');
                holder.innerHTML = AttachFile.html('payment', null);
                memo.after(...holder.childNodes);
            }
            return r;
        };
        const baseSave = PaymentsPage.qbSave;
        PaymentsPage.qbSave = async function () {
            const basePost = API.post;
            let saved = null;
            API.post = async function (url) {
                const res = await basePost.apply(API, arguments);
                if (typeof url === 'string' && url.startsWith('/payments') && res && res.id) saved = res;
                return res;
            };
            try {
                const r = await baseSave.apply(PaymentsPage, arguments);
                if (saved && AttachFile.pending.length) await AttachFile.flush('payment', saved.id);
                return r;
            } finally {
                API.post = basePost;
            }
        };
    }
});
