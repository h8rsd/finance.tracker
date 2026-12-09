from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Kind(str, Enum):
    income = "income"
    expense = "expense"


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    kind: Kind


class CategoryOut(CategoryIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class TransactionIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    category_id: int
    occurred_on: date = Field(default_factory=date.today)
    note: str | None = Field(default=None, max_length=255)


class TransactionPatch(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    category_id: int | None = None
    occurred_on: date | None = None
    note: str | None = Field(default=None, max_length=255)


class TransactionOut(BaseModel):
    id: int
    amount: Decimal
    kind: Kind
    category: CategoryOut
    occurred_on: date
    note: str | None


class CategoryTotal(BaseModel):
    category_id: int
    name: str
    kind: Kind
    total: Decimal


class Summary(BaseModel):
    income: Decimal
    expense: Decimal
    balance: Decimal
    by_category: list[CategoryTotal]
