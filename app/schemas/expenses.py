from datetime import date as dt_date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, field_validator
from app.schemas.common import StrictModel, WholeCents, clean_line_cost_type
from app.schemas.attachments import PendingAttachmentIds


class ExpenseLineIn(StrictModel):
    """One line of an expense (#599): the account it is recorded to, its
    share of the amount paid, its own memo, and the class, job, cost code
    and cost type it carries. Left out, class and job are the expense's."""

    account_id: int
    amount: WholeCents("The amount")
    description: Optional[str] = Field(None, max_length=300)
    class_id: Optional[int] = None
    job_id: Optional[int] = None
    cost_code_id: Optional[int] = None
    cost_type: Optional[str] = None
    function: Optional[str] = None  # nonprofit: program | management | fundraising
    is_billable: bool = False
    # Canadian GST/HST: "H" = taxable, the tax is an input tax credit posted
    # to the GST/HST account; "E" or none = no tax on the line.
    tax_code: Optional[str] = Field(None, pattern="^(H|E)?$")
    # the GST/HST on an H line as the form shows it (Write Cheques: the
    # line's amount is then the net); left out, it is figured from the rate
    tax_amount: Optional[Decimal] = Field(None, ge=0)

    _cost_type = field_validator("cost_type")(clean_line_cost_type)


class ExpenseCreate(StrictModel):
    """One paid receipt: money already left a bank or credit-card account.
    DR the expense account (or, with `lines`, each line's account for its
    share), CR the account it was paid from. Send `lines` or the older
    single `expense_account_id`, not both; the lines add up to `amount`
    (left out, `amount` is their sum)."""

    date: dt_date
    vendor_id: Optional[int] = None
    payee: Optional[str] = Field(None, max_length=200)
    expense_account_id: Optional[int] = None
    paid_from_account_id: int
    amount: Optional[WholeCents("The amount paid")] = None
    lines: Optional[list[ExpenseLineIn]] = None
    reference: Optional[str] = Field(None, max_length=100)
    memo: Optional[str] = None
    # Write Cheques' Address box as it stands (John's build): the payee and
    # address the cheque prints, kept with this cheque. Left out, a new
    # cheque prints the vendor's address as it is then, and an edited one
    # keeps what it had.
    payee_address: Optional[str] = Field(None, max_length=600)
    class_id: Optional[int] = None
    job_id: Optional[int] = None
    cost_code_id: Optional[int] = None
    cost_type: Optional[str] = None
    function: Optional[str] = None  # nonprofit: program | management | fundraising
    is_billable: bool = False
    # the one-account form's GST/HST code (see ExpenseLineIn.tax_code)
    tax_code: Optional[str] = Field(None, pattern="^(H|E)?$")
    # the taxable amounts already include the GST/HST (a receipt's total)
    amounts_include_tax: bool = False
    # a credit to a card (a refund): the lines come off their accounts and
    # the card's balance goes down (John's build)
    is_credit: bool = False
    # Files attached on the form before this first save (#796)
    pending_attachments: PendingAttachmentIds = []

    _cost_type = field_validator("cost_type")(clean_line_cost_type)


class ExpenseLineOut(BaseModel):
    account_id: int
    account_name: str = ""
    account_number: str = ""
    amount: float
    description: str = ""
    class_id: Optional[int] = None
    job_id: Optional[int] = None
    cost_code_id: Optional[int] = None
    cost_type: Optional[str] = None
    function: Optional[str] = None
    is_billable: bool = False
    line_order: int = 0


class ExpenseResponse(BaseModel):
    id: int
    date: dt_date
    payee: str = ""
    vendor_id: Optional[int] = None
    # the first line's account, kept for older callers; see `lines`
    expense_account_id: Optional[int] = None
    expense_account_name: str = ""
    lines: list[ExpenseLineOut] = []
    paid_from_account_name: str = ""
    # the paid-from account and the header's class and job, which the form
    # fills in when it opens to change the expense (#689)
    paid_from_account_id: Optional[int] = None
    class_id: Optional[int] = None
    job_id: Optional[int] = None
    # bank | credit_card: a cheque prints only from a bank account
    paid_from_kind: str = ""
    amount: float
    reference: str = ""
    memo: str = ""
    payee_address: Optional[str] = None
    status: str = "recorded"  # "recorded" | "void"
    is_credit: bool = False
    printable: bool = False  # paid from a bank account and not void: Print Check
    # Void-and-replace (#689): the expense this one replaced, and the one that
    # replaced it (this one is then void).
    replaces_id: Optional[int] = None
    replaced_by_id: Optional[int] = None
