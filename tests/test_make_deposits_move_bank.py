"""John's build: a saved deposit's Deposit To can be changed, as in
QuickBooks, without voiding it and entering it again. The deposit keeps its
id, lines and names; only the bank line moves. Not once the deposit is on a
reconciled statement, and only to a bank account."""

from datetime import date
from decimal import Decimal

from app.models.banking import Reconciliation, ReconciliationStatus
from app.models.transactions import TransactionLine

LINE = {"amount": "2300.00", "memo": "US"}


def _deposit(client, accts, bank="1000"):
    r = client.post(
        "/api/deposits",
        json={
            "deposit_to_account_id": accts[bank].id,
            "date": "2031-11-09",
            "other_lines": [{"account_id": accts["4000"].id, **LINE}],
        },
    )
    assert r.status_code in (200, 201), r.text
    return r.json()["transaction_id"]


def _move(client, accts, txn, to):
    return client.put(
        f"/api/deposits/{txn}",
        json={
            "deposit_to_account_id": to,
            "other_lines": [{"account_id": accts["4000"].id, **LINE}],
        },
    )


def _bank_lines(db, txn):
    db.expire_all()
    return [
        (ln.account_id, Decimal(str(ln.debit)))
        for ln in db.query(TransactionLine).filter_by(transaction_id=txn)
        if ln.debit > 0
    ]


def test_a_saved_deposit_moves_to_another_bank(client, seed_accounts, db_session):
    txn = _deposit(client, seed_accounts)
    savings = seed_accounts["1010"].id
    r = _move(client, seed_accounts, txn, savings)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == txn and r.json()["account_id"] == savings
    assert _bank_lines(db_session, txn) == [(savings, Decimal("2300.00"))]
    detail = client.get(f"/api/deposits/{txn}").json()
    assert detail["account_id"] == savings
    assert float(detail["amount"]) == 2300.0
    assert [o["description"] for o in detail["other_lines"]] == ["US"]


def test_only_to_a_bank_account(client, seed_accounts):
    txn = _deposit(client, seed_accounts)
    r = _move(client, seed_accounts, txn, seed_accounts["4000"].id)
    assert r.status_code == 400
    assert "bank account" in r.json()["detail"]


def test_a_reconciled_deposit_stays_where_it_is(client, seed_accounts, db_session):
    txn = _deposit(client, seed_accounts)
    checking = seed_accounts["1000"].id
    recon = Reconciliation(
        account_id=checking,
        statement_date=date(2031, 11, 30),
        statement_balance=Decimal("2300.00"),
        beginning_balance=Decimal("0"),
        status=ReconciliationStatus.COMPLETED,
    )
    db_session.add(recon)
    db_session.flush()
    line = (
        db_session.query(TransactionLine)
        .filter_by(transaction_id=txn, account_id=checking)
        .one()
    )
    line.cleared = True
    line.reconciliation_id = recon.id
    db_session.commit()
    r = _move(client, seed_accounts, txn, seed_accounts["1010"].id)
    assert r.status_code == 400
    assert "reconciled" in r.json()["detail"]
    assert _bank_lines(db_session, txn) == [(checking, Decimal("2300.00"))]
