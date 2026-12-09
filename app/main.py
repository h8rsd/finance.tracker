from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models, schemas
from .database import Base, engine, get_db

CENT = Decimal("0.01")
INDEX_HTML = Path(__file__).parent / "static" / "index.html"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Finance Tracker", lifespan=lifespan)


# ---------- web ----------
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(INDEX_HTML)


# ---------- helpers ----------
def to_minor(amount: Decimal) -> int:
    return int(amount * 100)


def from_minor(value: int) -> Decimal:
    return (Decimal(value) / 100).quantize(CENT)


def to_out(tx: models.Transaction) -> schemas.TransactionOut:
    return schemas.TransactionOut(
        id=tx.id,
        amount=from_minor(tx.amount_minor),
        kind=tx.category.kind,
        category=tx.category,
        occurred_on=tx.occurred_on,
        note=tx.note,
    )


def get_category_or_404(db: Session, category_id: int) -> models.Category:
    cat = db.get(models.Category, category_id)
    if not cat:
        raise HTTPException(404, "Категория не найдена")
    return cat


def get_tx_or_404(db: Session, tx_id: int) -> models.Transaction:
    tx = db.get(models.Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "Операция не найдена")
    return tx


# ---------- categories ----------
@app.post("/categories", response_model=schemas.CategoryOut, status_code=201)
def create_category(data: schemas.CategoryIn, db: Session = Depends(get_db)):
    cat = models.Category(name=data.name.strip(), kind=data.kind.value)
    db.add(cat)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Такая категория уже существует")
    return cat


@app.get("/categories", response_model=list[schemas.CategoryOut])
def list_categories(kind: schemas.Kind | None = None, db: Session = Depends(get_db)):
    q = select(models.Category).order_by(models.Category.name)
    if kind:
        q = q.where(models.Category.kind == kind.value)
    return db.scalars(q).all()


@app.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    cat = get_category_or_404(db, category_id)
    used = db.scalar(
        select(func.count())
        .select_from(models.Transaction)
        .where(models.Transaction.category_id == category_id)
    )
    if used:
        raise HTTPException(409, "В категории есть операции, сначала удалите или перенесите их")
    db.delete(cat)
    db.commit()


# ---------- transactions ----------
@app.post("/transactions", response_model=schemas.TransactionOut, status_code=201)
def create_transaction(data: schemas.TransactionIn, db: Session = Depends(get_db)):
    get_category_or_404(db, data.category_id)
    tx = models.Transaction(
        amount_minor=to_minor(data.amount),
        category_id=data.category_id,
        occurred_on=data.occurred_on,
        note=data.note,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return to_out(tx)


@app.get("/transactions", response_model=list[schemas.TransactionOut])
def list_transactions(
    kind: schemas.Kind | None = None,
    category_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    q = (
        select(models.Transaction)
        .join(models.Category)
        .order_by(models.Transaction.occurred_on.desc(), models.Transaction.id.desc())
    )
    if kind:
        q = q.where(models.Category.kind == kind.value)
    if category_id:
        q = q.where(models.Transaction.category_id == category_id)
    if date_from:
        q = q.where(models.Transaction.occurred_on >= date_from)
    if date_to:
        q = q.where(models.Transaction.occurred_on <= date_to)
    return [to_out(t) for t in db.scalars(q.limit(limit).offset(offset)).unique()]


@app.get("/transactions/{tx_id}", response_model=schemas.TransactionOut)
def get_transaction(tx_id: int, db: Session = Depends(get_db)):
    return to_out(get_tx_or_404(db, tx_id))


@app.patch("/transactions/{tx_id}", response_model=schemas.TransactionOut)
def update_transaction(
    tx_id: int, data: schemas.TransactionPatch, db: Session = Depends(get_db)
):
    tx = get_tx_or_404(db, tx_id)
    changes = data.model_dump(exclude_unset=True)
    if "category_id" in changes:
        if changes["category_id"] is None:
            raise HTTPException(422, "category_id не может быть null")
        get_category_or_404(db, changes["category_id"])
        tx.category_id = changes["category_id"]
    if changes.get("amount") is not None:
        tx.amount_minor = to_minor(changes["amount"])
    if changes.get("occurred_on") is not None:
        tx.occurred_on = changes["occurred_on"]
    if "note" in changes:
        tx.note = changes["note"]
    db.commit()
    db.refresh(tx)
    return to_out(tx)


@app.delete("/transactions/{tx_id}", status_code=204)
def delete_transaction(tx_id: int, db: Session = Depends(get_db)):
    db.delete(get_tx_or_404(db, tx_id))
    db.commit()


# ---------- summary ----------
@app.get("/summary", response_model=schemas.Summary)
def summary(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
):
    q = (
        select(
            models.Category.id,
            models.Category.name,
            models.Category.kind,
            func.sum(models.Transaction.amount_minor),
        )
        .join(models.Transaction, models.Transaction.category_id == models.Category.id)
        .group_by(models.Category.id)
        .order_by(func.sum(models.Transaction.amount_minor).desc())
    )
    if date_from:
        q = q.where(models.Transaction.occurred_on >= date_from)
    if date_to:
        q = q.where(models.Transaction.occurred_on <= date_to)

    by_category = [
        schemas.CategoryTotal(category_id=cid, name=name, kind=kind, total=from_minor(total))
        for cid, name, kind, total in db.execute(q).all()
    ]
    zero = Decimal("0.00")
    income = sum((c.total for c in by_category if c.kind == schemas.Kind.income), zero)
    expense = sum((c.total for c in by_category if c.kind == schemas.Kind.expense), zero)
    return schemas.Summary(
        income=income, expense=expense, balance=income - expense, by_category=by_category
    )
