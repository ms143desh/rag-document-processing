from typing import Any

from pydantic import BaseModel, Field, create_model

from app.schemas.api import CustomField


class Party(BaseModel):
    name: str | None = Field(None, description="Legal or display name of the party")
    role: str | None = Field(None, description="Role, e.g. buyer, seller, vendor, customer, client, employer")
    address: str | None = Field(None, description="Postal address as written")
    email: str | None = Field(None, description="Email address as written")


class KeyDate(BaseModel):
    label: str | None = Field(None, description="What the date refers to, e.g. 'effective date', 'deadline'")
    date: str | None = Field(None, description="The date in ISO format YYYY-MM-DD")


class MonetaryAmount(BaseModel):
    label: str | None = Field(None, description="What the amount refers to, e.g. 'total', 'monthly fee'")
    amount: float | None = Field(None, description="Numeric amount without currency symbols or separators")
    currency: str | None = Field(None, description="ISO 4217 currency code, e.g. USD, EUR, INR")


class GenericDocument(BaseModel):
    """Generic key information extracted from any business document."""

    title: str | None = Field(None, description="Document title or best short title")
    document_type: str | None = Field(None, description="e.g. invoice, contract, report, policy, letter")
    summary: str | None = Field(None, description="2-4 sentence factual summary")
    document_date: str | None = Field(None, description="Main date of the document, YYYY-MM-DD")
    parties: list[Party] = Field(default_factory=list, description="People or organisations involved")
    key_dates: list[KeyDate] = Field(default_factory=list, description="Important dates mentioned")
    monetary_amounts: list[MonetaryAmount] = Field(default_factory=list, description="Important amounts mentioned")
    key_points: list[str] = Field(default_factory=list, description="Up to 10 most important facts")
    action_items: list[str] = Field(default_factory=list, description="Obligations or tasks stated in the document")


class LineItem(BaseModel):
    description: str | None = Field(None, description="Line item description")
    quantity: float | None = Field(None, description="Quantity")
    unit_price: float | None = Field(None, description="Price per unit")
    total: float | None = Field(None, description="Line total")


class Invoice(BaseModel):
    """Structured data extracted from an invoice."""

    invoice_number: str | None = Field(None, description="Invoice number / ID exactly as written")
    invoice_date: str | None = Field(None, description="Invoice issue date, YYYY-MM-DD")
    due_date: str | None = Field(None, description="Payment due date, YYYY-MM-DD")
    vendor: Party | None = Field(None, description="The party issuing the invoice (seller)")
    customer: Party | None = Field(None, description="The party being billed (buyer)")
    currency: str | None = Field(None, description="ISO 4217 code, e.g. USD, EUR, INR")
    subtotal: float | None = Field(None, description="Amount before tax")
    tax: float | None = Field(None, description="Total tax amount")
    total: float | None = Field(None, description="Total amount due including tax")
    line_items: list[LineItem] = Field(default_factory=list, description="Invoice line items")
    payment_terms: str | None = Field(None, description="Payment terms, e.g. 'Net 30'")


class Contract(BaseModel):
    """Structured data extracted from a contract or agreement."""

    contract_title: str | None = Field(None, description="Title of the contract")
    parties: list[Party] = Field(default_factory=list, description="Contracting parties")
    effective_date: str | None = Field(None, description="Effective/start date, YYYY-MM-DD")
    expiration_date: str | None = Field(None, description="Expiration/end date, YYYY-MM-DD")
    term_length: str | None = Field(None, description="Duration of the contract as written, e.g. '12 months'")
    renewal_terms: str | None = Field(None, description="Renewal conditions")
    termination_clauses: list[str] = Field(default_factory=list, description="Termination conditions, notice periods")
    payment_terms: str | None = Field(None, description="Fees and payment terms")
    governing_law: str | None = Field(None, description="Governing law / jurisdiction")
    confidentiality: bool | None = Field(None, description="True if the contract contains a confidentiality clause")
    key_obligations: list[str] = Field(default_factory=list, description="Main obligations of each party")


SCHEMA_REGISTRY: dict[str, type[BaseModel]] = {"generic": GenericDocument, "invoice": Invoice, "contract": Contract}

_TYPE_MAP: dict[str, Any] = {
    "string": str,
    "number": float,
    "integer": int,
    "boolean": bool,
    "date": str,
    "list[string]": list[str],
}


def build_custom_schema(fields: list[CustomField]) -> type[BaseModel]:
    definitions: dict[str, Any] = {}
    for f in fields:
        py_type = _TYPE_MAP[f.type]
        description = f.description + (" (ISO format YYYY-MM-DD)" if f.type == "date" else "")
        if f.type == "list[string]":
            definitions[f.name] = (py_type, Field(default_factory=list, description=description))
        else:
            definitions[f.name] = (py_type | None, Field(None, description=description))
    model = create_model("CustomExtraction", **definitions)
    model.__doc__ = "Custom fields extracted from a document."
    return model
