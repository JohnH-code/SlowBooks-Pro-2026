"""John's build: Make Deposits saves who an other line came from as the
standard Make Deposits does (#792): a customer or a vendor from the lists
(customer_id / vendor_id), else a name typed in. A customer's id goes on the
ledger line with the money, so it shows on that customer's reports; the
line's words are the record's own name."""

from app.models.transactions import TransactionLine


def _name(client, path, name):
    r = client.post(path, json={"name": name})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _deposit(client, accts, line, **extra):
    body = {
        "deposit_to_account_id": accts["1000"].id,
        "date": "2031-11-09",
        "other_lines": [{"account_id": accts["4000"].id, "amount": "250.00", **line}],
        **extra,
    }
    return client.post("/api/deposits", json=body)


def _credit_lines(db, txn_id, account_id):
    return (
        db.query(TransactionLine)
        .filter_by(transaction_id=txn_id, account_id=account_id)
        .all()
    )


def test_a_customer_named_goes_on_the_ledger_line(client, seed_accounts, db_session):
    cid = _name(client, "/api/customers", "Lakeview Group Ltd.")
    r = _deposit(client, seed_accounts, {"customer_id": cid, "memo": "Retainer"})
    assert r.status_code in (200, 201), r.text
    txn = r.json()["transaction_id"]
    (line,) = _credit_lines(db_session, txn, seed_accounts["4000"].id)
    assert line.customer_id == cid
    assert line.description == "Lakeview Group Ltd. — Retainer"
    detail = client.get(f"/api/deposits/{txn}").json()
    assert [(o["customer_id"], o["description"]) for o in detail["other_lines"]] == [
        (cid, "Lakeview Group Ltd. — Retainer")
    ]


def test_a_vendor_named_is_its_name_and_no_customer(client, seed_accounts, db_session):
    vid = _name(client, "/api/vendors", "Corporate Industrial Construction Ltd.")
    r = _deposit(client, seed_accounts, {"vendor_id": vid, "memo": "US"})
    assert r.status_code in (200, 201), r.text
    (line,) = _credit_lines(
        db_session, r.json()["transaction_id"], seed_accounts["4000"].id
    )
    assert line.customer_id is None
    assert line.description == "Corporate Industrial Construction Ltd. — US"


def test_a_name_typed_is_kept_as_typed(client, seed_accounts, db_session):
    r = _deposit(client, seed_accounts, {"received_from": "ASH Real Estate"})
    assert r.status_code in (200, 201), r.text
    (line,) = _credit_lines(
        db_session, r.json()["transaction_id"], seed_accounts["4000"].id
    )
    assert (line.customer_id, line.description) == (None, "ASH Real Estate")


def test_both_or_an_unknown_name_is_refused(client, seed_accounts):
    cid = _name(client, "/api/customers", "Both Ways Inc.")
    vid = _name(client, "/api/vendors", "Both Ways Inc.")
    r = _deposit(client, seed_accounts, {"customer_id": cid, "vendor_id": vid})
    assert r.status_code == 400
    assert _deposit(client, seed_accounts, {"customer_id": 999999}).status_code == 404
    assert _deposit(client, seed_accounts, {"vendor_id": 999999}).status_code == 404


def test_an_edit_changes_the_customer_and_can_take_it_off(
    client, seed_accounts, db_session
):
    first = _name(client, "/api/customers", "First Customer")
    second = _name(client, "/api/customers", "Second Customer")
    txn = _deposit(client, seed_accounts, {"customer_id": first}).json()[
        "transaction_id"
    ]
    acct = seed_accounts["4000"].id

    def put(line):
        r = client.put(
            f"/api/deposits/{txn}",
            json={"other_lines": [{"account_id": acct, "amount": "250.00", **line}]},
        )
        assert r.status_code == 200, r.text
        db_session.expire_all()
        (ln,) = _credit_lines(db_session, txn, acct)
        return ln.customer_id, ln.description

    assert put({"customer_id": second}) == (second, "Second Customer")
    assert put({"received_from": "Someone Else"}) == (None, "Someone Else")
