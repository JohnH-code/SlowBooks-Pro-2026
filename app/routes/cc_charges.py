# ============================================================================
# Credit Card Charges — Enter credit card expenses
# DR Expense Account, CR Credit Card Payable (2100)
# ============================================================================

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.accounts import Account
from app.schemas.cc_charges import CCChargeCreate
from app.services.accounting import create_journal_entry, get_cc_account_id
from app.services.bank_posting import void_document
from app.services.bank_register import voided_transaction_ids
from app.services.closing_date import check_closing_date
from app.services import pending_attachments
from app.services.purchase_posting import refuse_control_account
from app.models.transactions import Transaction

router = APIRouter(prefix="/api/cc-charges", tags=["cc-charges"])


@router.get("")
def list_cc_charges(db: Session = Depends(get_db)):
    """List credit card charge transactions."""
    txns = (
        db.query(Transaction)
        .filter(Transaction.source_type == "cc_charge")
        .order_by(Transaction.date.desc())
        .all()
    )
    voided = voided_transaction_ids(db, [t.id for t in txns])
    ids = {ln.account_id for t in txns for ln in t.lines}
    names = (
        {a.id: a.name for a in db.query(Account).filter(Account.id.in_(ids)).all()}
        if ids
        else {}
    )
    results = []
    for txn in txns:
        expense_line = next((ln for ln in txn.lines if ln.debit > 0), None)
        card_line = next((ln for ln in txn.lines if ln.credit > 0), None)
        results.append(
            {
                "id": txn.id,
                "transaction_id": txn.id,
                "date": txn.date.isoformat(),
                "description": txn.description or "",
                "reference": txn.reference or "",
                "amount": float(expense_line.debit) if expense_line else 0,
                "account_name": (
                    names.get(expense_line.account_id, "") if expense_line else ""
                ),
                "card_account_id": card_line.account_id if card_line else None,
                "card_account_name": (
                    names.get(card_line.account_id, "") if card_line else ""
                ),
                "status": "void" if txn.id in voided else "recorded",
                "kind": "cc_charge",
                "replaces_id": txn.replaces_id,
                "replaced_by_id": txn.replaced_by_id,
            }
        )
    results.extend(_card_expenses(db))
    results.sort(key=lambda r: (r["date"], r["id"]), reverse=True)
    return results


def _card_expenses(db: Session) -> list[dict]:
    """Expenses paid from a credit card — the Enter Expense form's card
    charges, with their splits and HST, and every QuickBooks credit card
    charge the import brought over — so the card's charges are all here."""
    from app.routes.expenses import SOURCE_TYPE, _serialize, _void_ids, paid_from_line
    from app.models.contacts import Vendor
    from sqlalchemy.orm import selectinload

    from app.models.transactions import TransactionLine

    cards = {a.id for a in db.query(Account).filter(Account.bank_kind == "credit_card")}
    if not cards:
        return []
    ids = [
        tid
        for (tid,) in db.query(TransactionLine.transaction_id)
        .join(Transaction, Transaction.id == TransactionLine.transaction_id)
        .filter(Transaction.source_type == SOURCE_TYPE)
        .filter(TransactionLine.account_id.in_(cards))
        .filter((TransactionLine.credit > 0) | (TransactionLine.debit > 0))
        .distinct()
    ]
    if not ids:
        return []
    txns = []
    for i in range(0, len(ids), 500):
        txns += (
            db.query(Transaction)
            .options(
                selectinload(Transaction.lines).selectinload(TransactionLine.account)
            )
            .filter(Transaction.id.in_(ids[i : i + 500]))
            .all()
        )
    voided = _void_ids(db, ids)
    from app.services import hst

    tax_account = hst.account_id(db)
    vendors = {v.id: v for v in db.query(Vendor).all()}
    out = []
    for txn in txns:
        card = paid_from_line(txn)
        if card is None or card.account_id not in cards:
            continue
        x = _serialize(txn, db, txn.id in voided, vendors)
        # the GST/HST claimed is not an account the charge was split to
        spent = [ln for ln in x.lines if ln.account_id != tax_account] or x.lines
        out.append(
            {
                "id": txn.id,
                "transaction_id": txn.id,
                "date": txn.date.isoformat(),
                "description": x.payee,
                "reference": x.reference,
                "amount": -x.amount if x.is_credit else x.amount,
                "account_name": (
                    f"Split ({len(spent)} accounts)"
                    if len(spent) > 1
                    else spent[0].account_name if spent else x.expense_account_name
                ),
                "card_account_id": card.account_id,
                "card_account_name": x.paid_from_account_name,
                "status": x.status,
                "kind": "expense",
            }
        )
    return out


@router.post("", status_code=201)
def create_cc_charge(data: CCChargeCreate, db: Session = Depends(get_db)):
    check_closing_date(db, data.date)
    # files attached on the form before this save (#796): checked before
    # anything is written, attached with the charge below
    pending = pending_attachments.take(db, data.pending_attachments)

    cc_account_id = data.card_account_id or get_cc_account_id(db)
    if not cc_account_id:
        raise HTTPException(
            status_code=400, detail="Credit Card account (2100) not found"
        )
    card = db.query(Account).filter(Account.id == cc_account_id).first()
    if not card:
        raise HTTPException(status_code=404, detail="Card account not found")
    if card.account_type.value != "liability":
        raise HTTPException(
            status_code=400,
            detail=f"{card.name} is not a credit-card (liability) account",
        )

    expense_account = db.query(Account).filter(Account.id == data.account_id).first()
    if not expense_account:
        raise HTTPException(status_code=404, detail="Expense account not found")
    # never A/R, A/P, Undeposited Funds or Inventory (#785)
    refuse_control_account(expense_account, "The card charge")

    amount = Decimal(str(data.amount))
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")

    journal_lines = [
        {
            "account_id": data.account_id,
            "debit": amount,
            "credit": Decimal("0"),
            "description": data.memo or data.payee or "",
            **(
                {"function": data.function}
                if "function" in data.model_fields_set
                else {}
            ),
        },
        {
            "account_id": cc_account_id,
            "debit": Decimal("0"),
            "credit": amount,
            "description": data.memo or data.payee or "",
        },
    ]

    desc = f"CC Charge: {data.payee}" if data.payee else "Credit Card Charge"
    txn = create_journal_entry(
        db,
        data.date,
        desc,
        journal_lines,
        source_type="cc_charge",
        reference=data.reference or "",
        class_id=data.class_id,
        job_id=data.job_id,
    )
    db.flush()
    pending_attachments.bind(db, pending, "cc_charge", txn.id)

    db.commit()
    return {"status": "ok", "transaction_id": txn.id, "amount": float(amount)}


@router.post("/{charge_id}/void")
def void_cc_charge(charge_id: int, db: Session = Depends(get_db)):
    """Reverse a charge: the original stays, a mirror image cancels it."""
    txn = (
        db.query(Transaction)
        .filter(Transaction.id == charge_id, Transaction.source_type == "cc_charge")
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Charge not found")
    if txn.id in voided_transaction_ids(db, [txn.id]):
        raise HTTPException(status_code=400, detail="Charge is already void")
    reversal = void_document(db, txn, "cc_charge_void")
    db.commit()
    return {
        "status": "void",
        "transaction_id": txn.id,
        "void_transaction_id": reversal.id,
    }


@router.post("/{charge_id}/replace")
def replace_cc_charge(
    charge_id: int, data: CCChargeCreate, db: Session = Depends(get_db)
):
    """Change a card charge (#689): void it and post `data` in its place,
    the two linked, under the void's refusals."""
    from app.services.replace_transaction import replace

    return replace(db, "cc_charge", charge_id, data)
