from datetime import date as dt_date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel
from app.schemas.common import StrictModel


class PendingDepositResponse(BaseModel):
    transaction_line_id: int
    transaction_id: int
    date: dt_date
    description: str
    reference: str = ""
    source_type: str = ""
    amount: float
    # The payment behind the line, so the list can tell two "Payment from
    # Acme" lines apart: who paid, the check number and reference, the
    # method, and the invoice or sales receipt it paid.
    payment_id: Optional[int] = None
    received_from: str = ""
    check_number: str = ""
    payment_reference: str = ""
    method: str = ""
    document: str = ""


class DepositResponse(BaseModel):
    """A deposit made: its journal entry id, the bank account and amount,
    how many payments it took (None for a deposit that named none — made
    before deposits kept their list, imported, or posted by hand), and whether it is void or
    on a reconciled bank statement."""

    id: int
    date: dt_date
    reference: str = ""
    account_id: Optional[int] = None
    account_name: str = ""
    amount: Decimal
    items: Optional[int] = None
    voided: bool = False
    reconciled: bool = False


class DepositOtherLineOut(BaseModel):
    """A line of a deposit that is not a payment from Undeposited Funds:
    money put straight into the bank from another account (interest, a
    loan, income received without an invoice), as QuickBooks' Make Deposits
    takes it. A negative amount is cash back or a fee taken from it."""

    account_id: int
    account_name: str = ""
    account_number: str = ""
    description: str = ""
    amount: Decimal
    # the customer the line's money came from, when it names one
    customer_id: Optional[int] = None


class DepositDetailResponse(DepositResponse):
    """One deposit with the payments it took, each in the shape Make
    Deposits lists a waiting payment — what the bank register's link to a
    deposit opens. A void deposit has given its payments back to the list,
    so it names none."""

    payments: list[PendingDepositResponse] = []
    # After an edit (#388): the lines that lost their cleared mark and the
    # sentence that says so — the same note the journal entry's edit gives.
    uncleared: list[dict] = []
    note: Optional[str] = None
    other_lines: list[DepositOtherLineOut] = []
    class_id: Optional[int] = None


class DepositOtherLineIn(StrictModel):
    account_id: int
    amount: Decimal
    # who it came from, as the standard Make Deposits saves it (#792): a
    # customer or a vendor on the lists, else a name typed in. A customer's
    # name goes on the ledger line with it, so the money shows on that
    # customer's reports.
    customer_id: Optional[int] = None
    vendor_id: Optional[int] = None
    received_from: Optional[str] = None
    memo: Optional[str] = None
    # John's build, as QuickBooks Canada's Make Deposits: the cheque number
    # on the line, and GST/HST collected on it — tax_code H with the tax the
    # form shows (tax_amount), the line's amount being the net; E or none,
    # no tax
    check_number: Optional[str] = None
    tax_code: Optional[str] = None
    tax_amount: Optional[Decimal] = None


class DepositCreate(StrictModel):
    deposit_to_account_id: int
    date: dt_date
    # With line_ids the deposit is the sum of those payments and this is a
    # cross-check; without them (the API's older form) it is the amount.
    total: Optional[Decimal] = None
    reference: Optional[str] = None
    class_id: Optional[int] = None
    job_id: Optional[int] = None
    line_ids: list[int] = []
    # money deposited straight from another account, beside (or instead of)
    # the payments ticked
    other_lines: list[DepositOtherLineIn] = []


class DepositUpdate(StrictModel):
    """Edit a deposit in place from the register (#388): its date, slip
    reference, class and job, and which undeposited payments it takes
    (`line_ids` — the ones it holds now plus any still waiting). A field
    left out keeps what the deposit has. A deposit on a reconciled bank
    statement keeps its amount and date; only its reference, class and job
    can change then."""

    date: Optional[dt_date] = None
    reference: Optional[str] = None
    class_id: Optional[int] = None
    job_id: Optional[int] = None
    line_ids: Optional[list[int]] = None
    # John's build: the deposit's other lines (and cash back) as a whole —
    # given, the deposit is reposted from its payments and these; left out,
    # they stay as they are
    other_lines: Optional[list[DepositOtherLineIn]] = None
    # John's build, as QuickBooks: the bank it goes into can be changed on a
    # saved deposit (with other_lines, from Make Deposits); not once the
    # deposit is on a reconciled statement
    deposit_to_account_id: Optional[int] = None
