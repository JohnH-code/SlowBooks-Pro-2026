"""John's build: the Bookkeeper inbox. The agent bookkeeper leaves what it
prepared (names, not ids) in the company's bookkeeper folder; the inbox
lists it with the vendor and accounts found, the screen enters each item
through the ordinary routes, and the statement is attached to it and filed
under Done once the file's items are all done. Nothing is posted by the
inbox itself."""

import json
from datetime import date
from pathlib import Path

import pytest

from app.models.attachments import Attachment
from app.models.settings import Settings

JS = Path(__file__).resolve().parents[1] / "app" / "static" / "js"


@pytest.fixture
def folder(tmp_path, TestSession):
    f = tmp_path / "Bookkeeper"
    (f / "To review").mkdir(parents=True)
    with TestSession() as s:
        s.add(Settings(key="bookkeeper_folder", value=str(f)))
        s.commit()
    return f


def _drop(folder, name, items, source=("statement.pdf",)):
    for s in source:
        (folder / "To review" / s).write_bytes(b"%PDF-1.4 statement")
    (folder / "To review" / name).write_text(
        json.dumps({"title": name, "source": list(source), "items": items})
    )


def _vendor(client, name):
    r = client.post("/api/vendors", json={"name": name})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def test_no_folder_no_inbox(client):
    assert client.get("/api/bookkeeper/inbox").json() == {"folder": None, "files": []}


def test_a_prepared_bill_is_listed_with_its_vendor_and_accounts_found(
    client, seed_accounts, folder
):
    vid = _vendor(client, "Oakville Club")
    _drop(
        folder,
        "club.json",
        [
            {
                "id": "1",
                "kind": "bill",
                "vendor": "oakville club",
                "date": "2026-10-31",
                "number": "S209-2026-10",
                "lines": [
                    {"account": "Advertising & Marketing", "amount": "42.50"},
                    {"account": "Office Supplies", "amount": "361.12"},
                    {"account": "No Such Account", "amount": "1"},
                ],
                "questions": ["Is the guest fee Promotion?"],
            }
        ],
    )
    box = client.get("/api/bookkeeper/inbox").json()
    (f,) = box["files"]
    assert f["source"] == [{"name": "statement.pdf", "n": 0}]
    (it,) = f["items"]
    assert it["vendor_id"] == vid
    assert [ln["account_id"] for ln in it["lines"]] == [
        seed_accounts["6000"].id,
        seed_accounts["6400"].id,
        None,
    ]
    assert it["total"] == 404.62
    assert it["problems"] == ["Account not found: No Such Account"]
    assert it["questions"] == ["Is the guest fee Promotion?"]
    # the statement can be looked at; nothing outside To review can
    assert client.get("/api/bookkeeper/source/statement.pdf").status_code == 200
    assert client.get("/api/bookkeeper/source/club.json").status_code == 404
    assert client.get("/api/bookkeeper/source/..%2F..%2Fetc").status_code == 404


def test_entering_attaches_the_statement_and_files_it_under_done(
    client, seed_accounts, folder, TestSession
):
    vid = _vendor(client, "American Express")
    _drop(
        folder,
        "amex.json",
        [
            {
                "id": "1",
                "kind": "expense",
                "vendor": "American Express",
                "date": "2026-10-12",
                "paid_from": "Credit Card",
                "lines": [{"account": "Auto & Truck Expense", "amount": "20.00"}],
            },
            {
                "id": "2",
                "kind": "expense",
                "vendor": "American Express",
                "date": "2026-10-13",
                "paid_from": "Credit Card",
                "lines": [{"account": "Office Supplies", "amount": "5.00"}],
            },
        ],
        source=("Amex Oct.pdf",),
    )
    it, second = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    # the screen posts it through the ordinary route ...
    r = client.post(
        "/api/expenses",
        json={
            "date": it["date"],
            "vendor_id": vid,
            "paid_from_account_id": it["paid_from_id"],
            "amount": 20.0,
            "lines": [{"account_id": it["lines"][0]["account_id"], "amount": 20.0}],
        },
    )
    assert r.status_code == 201, r.text
    eid = r.json()["id"]
    # ... and tells the inbox
    r = client.post(
        "/api/bookkeeper/inbox/amex.json/1/entered",
        json={"entity_type": "expense", "entity_id": eid},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"attached": ["Amex Oct.pdf"], "missing": [], "filed": False}
    with TestSession() as s:
        (a,) = s.query(Attachment).filter_by(entity_type="expense", entity_id=eid).all()
        assert a.filename == "Amex Oct.pdf"
    # entered once only; the rest still waits
    again = client.post(
        "/api/bookkeeper/inbox/amex.json/1/entered",
        json={"entity_type": "expense", "entity_id": eid},
    )
    assert again.status_code == 409
    (left,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert left["id"] == "2"
    # the last one dismissed: the file and its statement go to Done
    r = client.post("/api/bookkeeper/inbox/amex.json/2/dismiss")
    assert r.json() == {"filed": True}
    month = folder / "Done" / date.today().strftime("%Y-%m")
    assert sorted(p.name for p in month.iterdir()) == ["Amex Oct.pdf", "amex.json"]
    assert not list((folder / "To review").iterdir())
    kept = json.loads((month / "amex.json").read_text())
    assert kept["items"][0]["entered"]["id"] == eid
    assert kept["items"][1]["dismissed"]


def test_a_payment_names_the_bill_it_pays(client, seed_accounts, folder):
    vid = _vendor(client, "Oakville Golf Club")
    _drop(
        folder,
        "pay.json",
        [
            {
                "id": "p",
                "kind": "bill_payment",
                "vendor": "Oakville Golf Club",
                "date": "2026-11-08",
                "bill_number": "H242-2026-10",
                "amount": "338.02",
                "paid_from": "Checking",
                "reference": "EFT",
            }
        ],
    )
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["problems"] == ["Bill H242-2026-10 isn't entered yet"]
    r = client.post(
        "/api/bills",
        json={
            "vendor_id": vid,
            "bill_number": "H242-2026-10",
            "date": "2026-10-31",
            "lines": [{"account_id": seed_accounts["6400"].id, "amount": 338.02}],
        },
    )
    assert r.status_code == 201, r.text
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["problems"] == [] and it["bill_id"] == r.json()["id"]
    assert it["paid_from_id"] == seed_accounts["1000"].id


def test_the_screen_is_there():
    js = (JS / "bookkeeper_inbox.js").read_text(encoding="utf-8")
    for url in (
        "'/bills'",
        "'/expenses'",
        "'/bill-payments'",
        "/entered`",
        "/dismiss`",
    ):
        assert url in js, url
    index = (Path(__file__).resolve().parents[1] / "index.html").read_text()
    assert "/static/js/bookkeeper_inbox.js" in index
    assert 'href="#/bookkeeper"' in index


def test_a_reviewed_line_opens_on_a_double_click():
    js = (JS / "bookkeeper_inbox.js").read_text(encoding="utf-8")
    assert 'ondblclick="BookkeeperInbox.openLine(this)"' in js
    assert "App.openOver(null, link)" in js
    assert "this.review(file, id)" in js


def test_a_folder_typed_from_the_top_of_the_disk_is_found_in_home(
    tmp_path, monkeypatch
):
    from app.routes.bookkeeper import find_folder

    monkeypatch.setenv("HOME", str(tmp_path))
    real = tmp_path / "DATA" / "Alderella" / "Bookkeeper"
    real.mkdir(parents=True)
    assert find_folder("~/DATA/Alderella/Bookkeeper") == real
    assert find_folder("/DATA/Alderella/Bookkeeper") == real
    assert find_folder("DATA/Alderella/Bookkeeper") == real
    assert find_folder("/nowhere/at/all") == Path("/nowhere/at/all")


def test_each_row_shows_its_accounts_and_hst():
    js = (JS / "bookkeeper_inbox.js").read_text(encoding="utf-8")
    assert '<th scope="col">Account</th>' in js
    assert '<th scope="col" class="amount">HST</th>' in js
    assert "this._accountsOf(it)" in js and "this._hstOf(it)" in js
    assert "No HST" in js


def _spend(client, accts, vid, day, amount, ref=None):
    r = client.post(
        "/api/expenses",
        json={
            "date": day,
            "vendor_id": vid,
            "paid_from_account_id": accts["1000"].id,
            "amount": amount,
            "reference": ref,
            "lines": [{"account_id": accts["6400"].id, "amount": amount}],
        },
    )
    assert r.status_code == 201, r.text


def test_a_statement_is_matched_and_starts_a_reconciliation(
    client, seed_accounts, folder, TestSession
):
    from app.models.banking import Reconciliation
    from app.models.transactions import TransactionLine

    vid = _vendor(client, "Staples")
    _spend(client, seed_accounts, vid, "2026-11-03", 40.00, "1043")
    _spend(client, seed_accounts, vid, "2026-11-05", 12.50)
    _spend(client, seed_accounts, vid, "2026-11-28", 99.00)  # not cleared yet
    item = {
        "id": "1",
        "kind": "reconciliation",
        "account": "Checking",
        "statement_date": "2026-11-30",
        "opening_balance": "0.00",
        "closing_balance": "-64.50",
        "lines": [
            {
                "date": "2026-11-06",
                "description": "Cheque 1043",
                "amount": "-40.00",
                "cheque": "1043",
            },
            {"date": "2026-11-05", "description": "Staples", "amount": "-12.50"},
            {"date": "2026-11-30", "description": "Service charge", "amount": "-12.00"},
        ],
    }
    _drop(folder, "rbc.json", [item])
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert len(it["matched"]) == 2 and len(it["outstanding"]) == 1
    # each line in the books says where it opens (a double-click on the
    # review): the expense behind it
    for line in it["matched"] + it["outstanding"]:
        assert line["link"].startswith("#/expenses/"), line
    assert it["problems"] == ["Not in the books: 2026-11-30 Service charge -12.00"]
    # refused until the service charge is in the books
    r = client.post("/api/bookkeeper/inbox/rbc.json/1/reconcile")
    assert r.status_code == 400
    _spend(client, seed_accounts, vid, "2026-11-30", 12.00)
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["problems"] == [] and it["difference"] == 0
    r = client.post("/api/bookkeeper/inbox/rbc.json/1/reconcile")
    assert r.status_code == 200, r.text
    rid = r.json()["reconciliation_id"]
    s = client.get(f"/api/banking/reconciliations/{rid}/transactions").json()
    assert abs(s["difference"]) < 0.005
    assert sum(1 for t in s["transactions"] if t["reconciled"]) == 3
    with TestSession() as db:
        assert db.get(Reconciliation, rid).status.value == "in_progress"
        assert (
            db.query(TransactionLine)
            .filter(TransactionLine.reconciliation_id == rid)
            .count()
            == 0
        )


def test_a_statement_kept_in_the_company_folder_is_shown_and_never_moved(
    client, seed_accounts, folder, tmp_path
):
    kept = tmp_path / "RBC bank statements"
    kept.mkdir()
    (kept / "ALD - CAN $ Statement-4696 2026-11-30.pdf").write_bytes(b"%PDF rbc")
    (tmp_path / "secret.pdf").write_bytes(b"%PDF no")
    vid = _vendor(client, "Royal Bank")
    (folder / "To review" / "rbc.json").write_text(
        json.dumps(
            {
                "source": [
                    "RBC bank statements/ALD - CAN $ Statement-4696 2026-11-30.pdf",
                    "../../etc/passwd",
                    "../secret.pdf",
                ],
                "items": [
                    {
                        "id": "1",
                        "kind": "expense",
                        "vendor": "Royal Bank",
                        "date": "2026-11-30",
                        "paid_from": "Checking",
                        "lines": [{"account": "Office Supplies", "amount": "33.00"}],
                    }
                ],
            }
        )
    )
    (f,) = client.get("/api/bookkeeper/inbox").json()["files"]
    assert f["source"] == [
        {"name": "ALD - CAN $ Statement-4696 2026-11-30.pdf", "n": 0}
    ]
    r = client.get("/api/bookkeeper/statement/rbc.json/0")
    assert r.status_code == 200 and r.content == b"%PDF rbc"
    assert client.get("/api/bookkeeper/statement/rbc.json/2").status_code == 404
    e = client.post(
        "/api/expenses",
        json={
            "date": "2026-11-30",
            "vendor_id": vid,
            "paid_from_account_id": seed_accounts["1000"].id,
            "amount": 33.0,
            "lines": [{"account_id": seed_accounts["6400"].id, "amount": 33.0}],
        },
    )
    assert e.status_code == 201, e.text
    r = client.post(
        "/api/bookkeeper/inbox/rbc.json/1/entered",
        json={"entity_type": "expense", "entity_id": e.json()["id"]},
    )
    assert r.json()["filed"] is True
    # the statement stays where John keeps it; only the inbox file is filed
    assert (kept / "ALD - CAN $ Statement-4696 2026-11-30.pdf").is_file()
    month = folder / "Done" / date.today().strftime("%Y-%m")
    assert [p.name for p in month.iterdir()] == ["rbc.json"]


def _hst(monkeypatch, by_period):
    import app.services.hst as hst

    def fake(db, start, end):
        r = by_period[(start.isoformat(), end.isoformat())]
        return {
            "enabled": True,
            "line_101": r[0],
            "line_103": r[1],
            "line_106": r[2],
            "ties": True,
            "registration_number": "",
        }

    monkeypatch.setattr(hst, "gst_hst_return", fake)


def test_the_hst_return_claims_late_itcs_and_carries_forward_in_5000s(
    monkeypatch, TestSession
):
    from app.routes.bookkeeper import _resolve_hst

    _hst(
        monkeypatch,
        {
            ("2026-07-01", "2026-09-30"): (87750.0, 11407.50, 3049.04),
            ("2026-04-01", "2026-06-30"): (87750.0, 11407.50, 19989.46),
        },
    )
    with TestSession() as db:
        # Alderella's September 2026 return, as filed
        r = _resolve_hst(
            db,
            {
                "id": "1",
                "kind": "hst_return",
                "start": "2026-07-01",
                "end": "2026-09-30",
                "previous": {
                    "start": "2026-04-01",
                    "end": "2026-06-30",
                    "itc_at_filing": "19541.61",
                },
                "carry_forward_opening": [
                    {"period_end": "2026-06-30", "held": "10000"}
                ],
            },
        )
        assert (r["late_itc"], r["claimed"], r["held"]) == (447.85, 5000.0, 0.0)
        assert (r["line_106"], r["line_109"], r["line_115"]) == (
            8496.89,
            2910.61,
            2910.61,
        )
        assert r["carry_after"] == 5000.0 and not r["problems"]
        # June's ITCs over the tax: hold back the smallest $5,000 step, never a refund
        r = _resolve_hst(
            db,
            {
                "id": "2",
                "kind": "hst_return",
                "start": "2026-04-01",
                "end": "2026-06-30",
            },
        )
        assert r["held"] == 10000.0 and r["line_109"] > 0
        # a claim over the balance is refused
        r = _resolve_hst(
            db,
            {
                "id": "3",
                "kind": "hst_return",
                "start": "2026-07-01",
                "end": "2026-09-30",
            },
            held=0,
            claimed=6000,
        )
        assert r["problems"] == ["Claiming 6,000.00 carried forward, but only 0.00 is"]


def test_the_hst_screen_is_there():
    js = (JS / "bookkeeper_inbox.js").read_text(encoding="utf-8")
    assert "reviewHst(file, it)" in js and "/hst-paid`" in js
    assert "Record payment" in js


def test_one_bank_line_matches_several_entries_in_the_books(
    client, seed_accounts, folder
):
    """Nov 2026: RBC's one "BR TO BR" transfer of $200,019.90, kept in the
    books as two cheques, $100,000.00 and $100,019.90."""
    vid = _vendor(client, "Vaughan Mills")
    _spend(client, seed_accounts, vid, "2026-11-03", 100000.00)
    _spend(client, seed_accounts, vid, "2026-11-03", 100019.90)
    _spend(client, seed_accounts, vid, "2026-11-30", 38.00)
    item = {
        "id": "1",
        "kind": "reconciliation",
        "account": "Checking",
        "statement_date": "2026-11-30",
        "opening_balance": "0.00",
        "closing_balance": "-200057.90",
        "lines": [
            {"date": "2026-11-02", "description": "PAY-FILE FEES", "amount": "-2.00"},
            {"date": "2026-11-02", "description": "Monthly fee", "amount": "-6.00"},
            {
                "date": "2026-11-04",
                "description": "BR TO BR - 5633",
                "amount": "-200019.90",
            },
            {"date": "2026-11-05", "description": "Activity fee", "amount": "-30.00"},
        ],
    }
    _drop(folder, "rbc.json", [item])
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["problems"] == [] and it["difference"] == 0
    assert it["outstanding"] == []
    transfer = [m for m in it["matched"] if m["description"] == "BR TO BR - 5633"]
    assert sorted(m["amount"] for m in transfer) == [-100019.90, -100000.00]
    r = client.post("/api/bookkeeper/inbox/rbc.json/1/reconcile")
    assert r.status_code == 200, r.text


def test_a_reconciliation_that_balances_is_signed_off_when_the_inbox_opens(
    client, seed_accounts, folder, TestSession
):
    """John, 6 Dec 2026: sign off the reconciliation automatically if it
    reconciles. Only every line matched, $0.00, and no question."""
    from app.models.banking import Reconciliation

    vid = _vendor(client, "Royal Bank")
    _spend(client, seed_accounts, vid, "2026-11-30", 38.00)
    lines = [
        {"date": "2026-11-02", "description": "PAY-FILE FEES", "amount": "-2.00"},
        {"date": "2026-11-02", "description": "Monthly fee", "amount": "-6.00"},
        {"date": "2026-11-05", "description": "Activity fee", "amount": "-30.00"},
    ]
    base = {
        "kind": "reconciliation",
        "account": "Checking",
        "statement_date": "2026-11-30",
        "opening_balance": "0.00",
        "closing_balance": "-38.00",
        "lines": lines,
    }
    # a question holds it back, and so does not balancing
    _drop(folder, "asked.json", [dict(base, id="1", questions=["Is this right?"])])
    _drop(
        folder,
        "short.json",
        [
            dict(
                base,
                id="1",
                closing_balance="-40.00",
                lines=lines
                + [
                    {"date": "2026-11-20", "description": "Wire fee", "amount": "-2.00"}
                ],
            )
        ],
    )
    got = client.post("/api/bookkeeper/inbox/finish-balanced").json()
    assert got["finished"] == []
    (folder / "To review" / "asked.json").unlink()
    (folder / "To review" / "short.json").unlink()
    _drop(folder, "rbc.json", [dict(base, id="1")])
    got = client.post("/api/bookkeeper/inbox/finish-balanced").json()
    (r,) = got["finished"]
    assert r["account"] == "Checking" and r["cleared_count"] == 1
    with TestSession() as db:
        assert (
            db.get(Reconciliation, r["reconciliation_id"]).status.value == "completed"
        )
    # filed, and not done twice
    assert not (folder / "To review" / "rbc.json").exists()
    assert client.post("/api/bookkeeper/inbox/finish-balanced").json()["finished"] == []
    js = (JS / "bookkeeper_inbox.js").read_text(encoding="utf-8")
    assert "/bookkeeper/inbox/finish-balanced" in js and "Reconciled &#10003;" in js


def _sub_account(client):
    """Office & general, with Cleaning under it (John's chart)."""
    r = client.post(
        "/api/accounts",
        json={"name": "Office & general", "account_type": "expense"},
    )
    assert r.status_code in (200, 201), r.text
    parent = r.json()["id"]
    r = client.post(
        "/api/accounts",
        json={"name": "Cleaning", "account_type": "expense", "parent_id": parent},
    )
    assert r.status_code in (200, 201), r.text
    return parent, r.json()["id"]


@pytest.mark.parametrize(
    "named",
    ["Office & general: Cleaning", "Office & general:Cleaning", "office & general : cleaning", "Cleaning"],
)
def test_a_sub_account_is_found_under_its_parent_and_shown_so(
    client, seed_accounts, folder, named
):
    _vendor(client, "Merry Maids")
    _, cleaning = _sub_account(client)
    _drop(
        folder,
        "visa.json",
        [
            {
                "id": "1",
                "kind": "expense",
                "vendor": "Merry Maids",
                "date": "2026-11-13",
                "paid_from": "Credit Card",
                "lines": [{"account": named, "amount": "182.65"}],
            }
        ],
    )
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["problems"] == []
    assert it["lines"][0]["account_id"] == cleaning
    assert it["lines"][0]["account"] == "Office & general: Cleaning"


def test_a_sub_account_under_another_parent_is_not_found(client, seed_accounts, folder):
    _vendor(client, "Merry Maids")
    _sub_account(client)
    _drop(
        folder,
        "visa.json",
        [
            {
                "id": "1",
                "kind": "expense",
                "vendor": "Merry Maids",
                "date": "2026-11-13",
                "paid_from": "Credit Card",
                "lines": [{"account": "Office Supplies: Cleaning", "amount": "1.00"}],
            }
        ],
    )
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["problems"] == ["Account not found: Office Supplies: Cleaning"]


def _visa(folder, attach=True):
    item = {
        "id": "10",
        "kind": "expense",
        "vendor": "Royal Bank Visa",
        "date": "2026-12-05",
        "paid_from": "Checking",
        "number": "EFT",
        "lines": [{"account": "Office Supplies", "amount": "100.00"}],
    }
    if not attach:
        item["attach"] = False
    (folder / "To review" / "visa.json").write_text(
        json.dumps({"title": "Visa", "source": ["Visa Statement.pdf"], "items": [item]})
    )


def _pay(client, it):
    r = client.post(
        "/api/expenses",
        json={
            "date": it["date"],
            "vendor_id": it["vendor_id"],
            "paid_from_account_id": it["paid_from_id"],
            "amount": 100.0,
            "lines": [{"account_id": it["lines"][0]["account_id"], "amount": 100.0}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_a_statement_left_in_drop_is_attached_and_filed_from_there(
    client, seed_accounts, folder, TestSession
):
    _vendor(client, "Royal Bank Visa")
    (folder / "Drop").mkdir()
    (folder / "Drop" / "Visa Statement.pdf").write_bytes(b"%PDF-1.4 visa")
    _visa(folder)
    box = client.get("/api/bookkeeper/inbox").json()
    (f,) = box["files"]
    assert f["source"] == [{"name": "Visa Statement.pdf", "n": 0}]
    (it,) = f["items"]
    assert it["problems"] == [] and "missing_statement" not in it
    eid = _pay(client, it)
    r = client.post(
        "/api/bookkeeper/inbox/visa.json/10/entered",
        json={"entity_type": "expense", "entity_id": eid},
    )
    assert r.json() == {"attached": ["Visa Statement.pdf"], "missing": [], "filed": True}
    with TestSession() as s:
        (a,) = s.query(Attachment).filter_by(entity_type="expense", entity_id=eid).all()
        assert a.filename == "Visa Statement.pdf"
    month = folder / "Done" / date.today().strftime("%Y-%m")
    assert sorted(p.name for p in month.iterdir()) == ["Visa Statement.pdf", "visa.json"]
    assert not list((folder / "Drop").iterdir())


def test_an_item_to_carry_a_missing_statement_says_so_and_is_not_ready(
    client, seed_accounts, folder
):
    _vendor(client, "Royal Bank Visa")
    _visa(folder)
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["missing_statement"] == ["Visa Statement.pdf"]
    assert it["problems"] == ["Statement not found in To review or Drop: Visa Statement.pdf"]
    # if entered anyway (an older screen), the answer says what wasn't attached
    eid = _pay(client, it)
    r = client.post(
        "/api/bookkeeper/inbox/visa.json/10/entered",
        json={"entity_type": "expense", "entity_id": eid},
    )
    assert r.json()["attached"] == [] and r.json()["missing"] == ["Visa Statement.pdf"]


def test_an_item_not_carrying_the_statement_is_not_held_up_by_it(
    client, seed_accounts, folder
):
    _vendor(client, "Royal Bank Visa")
    _visa(folder, attach=False)
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["problems"] == [] and "missing_statement" not in it


def test_the_review_window_refuses_to_enter_without_its_statement():
    js = (JS / "bookkeeper_inbox.js").read_text(encoding="utf-8")
    assert "it.missing_statement" in js


# --- A scanned receipt for an entry already in the books ("attachment") ---


def _expense(client, seed_accounts, vid, amount=170.19, when="2026-09-18"):
    r = client.post(
        "/api/expenses",
        json={
            "date": when,
            "vendor_id": vid,
            "paid_from_account_id": seed_accounts["2100"].id
            if "2100" in seed_accounts
            else seed_accounts["1000"].id,
            "amount": amount,
            "lines": [{"account_id": seed_accounts["6400"].id, "amount": amount}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _receipt_item(eid, amount="170.19", file="Shoppers Drug Mart 2026-09-18.pdf"):
    return {
        "id": "1",
        "kind": "attachment",
        "attach_to": {"type": "expense", "transaction_id": eid},
        "vendor": "Shoppers Drug Mart",
        "date": "2026-09-18",
        "amount": amount,
        "paid_from": "American Express",
        "file": file,
        "questions": [],
    }


def test_a_receipt_is_shown_beside_its_entry_and_attached_to_it(
    client, seed_accounts, folder, TestSession
):
    vid = _vendor(client, "Shoppers Drug Mart")
    eid = _expense(client, seed_accounts, vid)
    name = "Shoppers Drug Mart 2026-09-18.pdf"
    _drop(folder, "Receipts 2026-12-16.json", [_receipt_item(eid)], source=(name,))
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["kind"] == "attachment" and it["problems"] == []
    assert it["entry"]["id"] == eid
    assert it["entry"]["amount"] == 170.19
    assert it["entry"]["payee"] == "Shoppers Drug Mart"
    assert it["entry"]["attachments"] == []
    assert it["entry"]["link"]
    r = client.post("/api/bookkeeper/inbox/Receipts 2026-12-16.json/1/attach")
    assert r.status_code == 200, r.text
    assert r.json() == {"attached": [name], "entry_id": eid, "filed": True}
    with TestSession() as s:
        (a,) = s.query(Attachment).filter_by(entity_type="expense", entity_id=eid).all()
        assert a.filename == name
    # nothing on the entry changed
    e = client.get(f"/api/expenses/{eid}").json()
    assert e["amount"] == 170.19 and e["date"] == "2026-09-18"
    month = folder / "Done" / date.today().strftime("%Y-%m")
    assert sorted(p.name for p in month.iterdir()) == sorted([name, "Receipts 2026-12-16.json"])
    kept = json.loads((month / "Receipts 2026-12-16.json").read_text())
    assert kept["items"][0]["entered"]["type"] == "attachment"


def test_a_receipt_that_does_not_match_its_entry_is_not_attached(
    client, seed_accounts, folder, TestSession
):
    vid = _vendor(client, "Shoppers Drug Mart")
    eid = _expense(client, seed_accounts, vid)
    _drop(
        folder,
        "r.json",
        [
            _receipt_item(eid, amount="180.30"),
            dict(_receipt_item(999999), id="2"),
            dict(_receipt_item(eid, file="Not there.pdf"), id="3"),
        ],
        source=("Shoppers Drug Mart 2026-09-18.pdf",),
    )
    a, b, c = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert a["problems"] == ["The receipt is 180.30 but the entry is 170.19"]
    assert b["problems"] == ["Entry 999999 isn't in the books"]
    assert c["problems"] == ["Receipt not found in To review or Drop: Not there.pdf"]
    for n in ("1", "2", "3"):
        r = client.post(f"/api/bookkeeper/inbox/r.json/{n}/attach")
        assert r.status_code == 400, r.text
    with TestSession() as s:
        assert s.query(Attachment).filter_by(entity_type="expense", entity_id=eid).count() == 0


def test_a_receipt_already_on_its_entry_says_so(client, seed_accounts, folder):
    vid = _vendor(client, "Shoppers Drug Mart")
    eid = _expense(client, seed_accounts, vid)
    name = "Shoppers Drug Mart 2026-09-18.pdf"
    up = client.post(
        f"/api/attachments/expense/{eid}",
        files={"file": (name, b"%PDF-1.4 receipt", "application/pdf")},
    )
    assert up.status_code == 201, up.text
    _drop(folder, "r.json", [_receipt_item(eid)], source=(name,))
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["problems"] == [f"{name} is already attached to it"]


def test_the_receipt_screen_is_there():
    js = (JS / "bookkeeper_inbox.js").read_text(encoding="utf-8")
    assert "/attach`" in js
    assert "reviewAttachment(file, it)" in js
    assert "attachment: 'Receipt'" in js


# ----------------------------------------------------------------------------
# Deposits (18 Dec 2026): money received into the bank, as ASH's transfers in
# from Alison St Hill, prepared by the agent and entered through /deposits.
# ----------------------------------------------------------------------------


def _deposit(**over):
    item = {
        "id": "6",
        "kind": "deposit",
        "deposit_to": "Checking",
        "received_from": "Alison St Hill",
        "date": "2026-10-26",
        "reference": "Online transfer 3143",
        "memo": "Online transfer received",
        "lines": [{"account": "Loan Payable", "amount": "200.00", "memo": ""}],
        "attach": True,
        "questions": [],
    }
    item.update(over)
    return item


def _enter_deposit(client, it, name="rbc.json"):
    who = {"customer_id": it["customer_id"]} if it["customer_id"] else {"vendor_id": it["vendor_id"]}
    r = client.post(
        "/api/deposits",
        json={
            "deposit_to_account_id": it["deposit_to_id"],
            "date": it["date"],
            "reference": it["reference"] or None,
            "total": it["total"],
            "line_ids": [],
            "other_lines": [
                {"account_id": ln["account_id"], "amount": ln["amount"], **who,
                 "memo": ln["memo"] or it["memo"] or None}
                for ln in it["lines"]
            ],
        },
    )
    assert r.status_code == 200, r.text
    tid = r.json()["transaction_id"]
    r = client.post(
        f"/api/bookkeeper/inbox/{name}/{it['id']}/entered",
        json={"entity_type": "deposit", "entity_id": tid},
    )
    assert r.status_code == 200, r.text
    return tid, r.json()


def test_a_deposit_item_resolves_its_bank_name_and_accounts(client, seed_accounts, folder):
    vid = _vendor(client, "Alison St Hill")
    _drop(folder, "rbc.json", [_deposit()])
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["kind"] == "deposit" and it["problems"] == []
    assert it["deposit_to_id"] == seed_accounts["1000"].id
    assert it["vendor_id"] == vid and it["customer_id"] is None
    assert it["lines"][0]["account_id"] == seed_accounts["2400"].id
    assert it["total"] == 200.0 and it["reference"] == "Online transfer 3143"


@pytest.mark.parametrize(
    "over, problem",
    [
        ({"received_from": "Nobody Ltd"}, "Not on the vendor or customer list: Nobody Ltd"),
        ({"deposit_to": "Loan Payable"}, "Loan Payable isn't a bank account"),
        ({"deposit_to": "No Such Bank"}, "Account not found: No Such Bank"),
        ({"lines": [{"account": "Checking", "amount": "200.00"}]},
         "A line can't go to Checking, the bank it goes into"),
        ({"lines": [{"account": "Undeposited Funds", "amount": "200.00"}]},
         "A line can't come from Undeposited Funds"),
        ({"lines": []}, "No lines"),
        ({"lines": [{"account": "Loan Payable", "amount": "-5.00"}]},
         "The deposit comes to $0.00 or less"),
    ],
)
def test_a_deposit_item_says_what_is_wrong(client, seed_accounts, folder, over, problem):
    _vendor(client, "Alison St Hill")
    _drop(folder, "rbc.json", [_deposit(**over)])
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert problem in it["problems"], it["problems"]


def test_a_deposit_from_a_customer_carries_the_customer(client, seed_accounts, folder, TestSession):
    from app.models.transactions import TransactionLine

    r = client.post("/api/customers", json={"name": "Alison St Hill"})
    assert r.status_code in (200, 201), r.text
    cid = r.json()["id"]
    _drop(folder, "rbc.json", [_deposit()])
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["customer_id"] == cid and it["vendor_id"] is None and it["problems"] == []
    tid, _ = _enter_deposit(client, it)
    with TestSession() as s:
        credit = (
            s.query(TransactionLine)
            .filter_by(transaction_id=tid, account_id=seed_accounts["2400"].id)
            .one()
        )
        assert credit.customer_id == cid


def test_entering_a_deposit_posts_it_attaches_the_statement_and_files_it(
    client, seed_accounts, folder, db_session
):
    from app.models.transactions import TransactionLine

    _vendor(client, "Alison St Hill")
    _drop(folder, "rbc.json", [_deposit()], source=("RBC Oct.pdf",))
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    tid, got = _enter_deposit(client, it)
    assert got == {"attached": ["RBC Oct.pdf"], "missing": [], "filed": True}
    lines = {
        ln.account_id: (float(ln.debit), float(ln.credit))
        for ln in db_session.query(TransactionLine).filter_by(transaction_id=tid).all()
    }
    assert lines == {
        seed_accounts["1000"].id: (200.0, 0.0),
        seed_accounts["2400"].id: (0.0, 200.0),
    }
    (a,) = db_session.query(Attachment).filter_by(entity_type="deposit", entity_id=tid).all()
    assert a.filename == "RBC Oct.pdf"
    month = folder / "Done" / date.today().strftime("%Y-%m")
    kept = json.loads((month / "rbc.json").read_text())
    assert kept["items"][0]["entered"] == {
        "type": "deposit", "id": tid, "on": date.today().isoformat()
    }


def test_an_entered_deposit_matches_its_statement_line(client, seed_accounts, folder):
    _vendor(client, "Alison St Hill")
    recon = {
        "id": "9",
        "kind": "reconciliation",
        "account": "Checking",
        "statement_date": "2026-11-02",
        "opening_balance": "0.00",
        "closing_balance": "200.00",
        "lines": [{"date": "2026-10-26",
                   "description": "Online transfer received - 3143 ALISON ST.HILL",
                   "amount": "200.00"}],
    }
    _drop(folder, "rbc.json", [_deposit(), recon])
    dep, rec = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert any(p.startswith("Not in the books: 2026-10-26") for p in rec["problems"])
    _enter_deposit(client, dep)
    (rec,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert rec["problems"] == [] and rec["difference"] == 0
    (m,) = rec["matched"]
    assert m["amount"] == 200.0 and m["link"].startswith("#/deposits")


def test_a_deposit_already_in_the_books_is_not_entered_twice(client, seed_accounts, folder):
    _vendor(client, "Alison St Hill")
    _drop(folder, "one.json", [_deposit()])
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    _enter_deposit(client, it, "one.json")
    _drop(folder, "two.json", [_deposit(date="2026-10-28")])
    (again,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert again["problems"] == ["A deposit of $200.00 on 2026-10-26 is already in the books"]
    # four days off, or another amount, is another deposit
    (folder / "To review" / "two.json").unlink()
    _drop(folder, "two.json", [_deposit(date="2026-10-31")])
    (later,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert later["problems"] == []


def test_the_deposit_screen_is_there():
    js = (JS / "bookkeeper_inbox.js").read_text()
    assert "deposit: 'Deposit'" in js and "reviewDeposit" in js
    assert "'/deposits'" in js and "saved.transaction_id" in js
    assert "entity_type: 'deposit'" in js
    assert "+ New Customer" in js and "+ New Vendor" in js


def test_an_expense_can_be_paid_to_a_customer(client, seed_accounts, folder, db_session):
    """John, 18 Dec 2026: Alderella Holdings Inc. is a customer in ASH's
    books; money out to it uses the same name as money in, with no vendor
    made for it."""
    from app.models.transactions import Transaction

    r = client.post("/api/customers", json={"name": "Alderella Holdings Inc."})
    assert r.status_code in (200, 201), r.text
    cid = r.json()["id"]
    _drop(folder, "rbc.json", [{
        "id": "1", "kind": "expense", "vendor": "Alderella Holdings Inc.",
        "date": "2026-10-20", "paid_from": "Checking", "memo": "Online transfer",
        "lines": [{"account": "Loan Payable", "amount": "500.00"}],
    }])
    (it,) = client.get("/api/bookkeeper/inbox").json()["files"][0]["items"]
    assert it["problems"] == []
    assert it["vendor_id"] is None and it["customer_id"] == cid
    assert it["payee"] == "Alderella Holdings Inc."
    # the screen saves it with the name as payee
    r = client.post("/api/expenses", json={
        "date": it["date"], "vendor_id": None, "payee": it["payee"],
        "paid_from_account_id": it["paid_from_id"], "amount": 500.0,
        "lines": [{"account_id": it["lines"][0]["account_id"], "amount": 500.0}],
    })
    assert r.status_code == 201, r.text
    txn = db_session.query(Transaction).filter_by(description="Expense: Alderella Holdings Inc.").one()
    assert txn.vendor_id is None
    # a bill still needs a vendor
    _drop(folder, "bill.json", [{
        "id": "1", "kind": "bill", "vendor": "Alderella Holdings Inc.", "date": "2026-10-20",
        "lines": [{"account": "Loan Payable", "amount": "5.00"}],
    }])
    files = {f["file"]: f for f in client.get("/api/bookkeeper/inbox").json()["files"]}
    assert files["bill.json"]["items"][0]["problems"] == ["Vendor not found: Alderella Holdings Inc."]


def test_the_customer_payee_screen_is_there():
    js = (JS / "bookkeeper_inbox.js").read_text()
    assert "bk-payee" in js and "...(payee ? { payee } : {})" in js
