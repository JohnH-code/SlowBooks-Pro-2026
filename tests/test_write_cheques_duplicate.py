"""John's build: Duplicate on a saved cheque (QuickBooks' Edit → Duplicate
Cheque). A new cheque with the saved one's payee, address, class, lines and
memo, dated today with the next number; the original is untouched."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WC = (ROOT / "app/static/js/write_cheques.js").read_text(encoding="utf-8")


def _body(name):
    body = WC[WC.index(f"ExpensesPage.{name} = ") :]
    return body[: body.index("\n    };")]


def test_duplicate_shows_only_on_a_saved_cheque():
    i = WC.index('onclick="ExpensesPage.qbDuplicate()"')
    assert "${ExpensesPage._editId ?" in WC[i - 120 : i]


def test_duplicate_is_a_new_cheque_dated_today_with_the_next_number():
    body = _body("qbDuplicate")
    assert "API.get(`/expenses/${id}`)" in body  # as saved
    assert "showForm({ paid_from_account_id: x.paid_from_account_id })" in body
    assert "edit:" not in body  # never the original
    assert "qbFillFrom(x)" in body
    assert "todayISO()" in body
    assert "reference.value = ''" in body and "dataset.auto = '1'" in body


def test_duplicate_asks_before_leaving_changes_unsaved():
    body = _body("qbDuplicate")
    assert "_qbSnap !== qbState(form)" in body and "confirm(" in body


def test_filling_from_a_cheque_keeps_its_class_and_job():
    body = _body("qbFillFrom")
    assert "Replace.set(form, 'class_id'" in body
    assert "Replace.set(form, 'job_id'" in body
