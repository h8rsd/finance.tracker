import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app

# По умолчанию тесты идут на SQLite в памяти. Для проверки на Postgres задайте
# TEST_DATABASE_URL (ОТДЕЛЬНАЯ пустая база: таблицы в ней пересоздаются).
TEST_URL = os.getenv("TEST_DATABASE_URL", "sqlite://")


@pytest.fixture
def client():
    opts = (
        {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
        if TEST_URL.startswith("sqlite")
        else {}
    )
    engine = create_engine(TEST_URL, **opts)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def make_category(client, name, kind):
    r = client.post("/categories", json={"name": name, "kind": kind})
    assert r.status_code == 201
    return r.json()["id"]


def test_full_flow_and_summary(client):
    salary = make_category(client, "Зарплата", "income")
    food = make_category(client, "Еда", "expense")

    client.post("/transactions", json={"amount": "100000.00", "category_id": salary, "occurred_on": "2026-12-01"})
    client.post("/transactions", json={"amount": "350.50", "category_id": food, "occurred_on": "2026-12-02", "note": "кофе и булочки"})
    client.post("/transactions", json={"amount": "1200", "category_id": food, "occurred_on": "2026-12-03"})

    s = client.get("/summary").json()
    assert s["income"] == "100000.00"
    assert s["expense"] == "1550.50"
    assert s["balance"] == "98449.50"

    only_food = client.get("/transactions", params={"kind": "expense"}).json()
    assert len(only_food) == 2
    assert only_food[0]["occurred_on"] == "2026-12-03"  # сначала новые

    s = client.get("/summary", params={"date_from": "2026-12-03"}).json()
    assert s["expense"] == "1200.00" and s["income"] == "0.00"


def test_update_and_delete(client):
    cat = make_category(client, "Транспорт", "expense")
    tx = client.post("/transactions", json={"amount": "50", "category_id": cat}).json()

    r = client.patch(f"/transactions/{tx['id']}", json={"amount": "75.25", "note": "метро"})
    assert r.status_code == 200
    assert r.json()["amount"] == "75.25" and r.json()["note"] == "метро"

    assert client.delete(f"/transactions/{tx['id']}").status_code == 204
    assert client.get(f"/transactions/{tx['id']}").status_code == 404


def test_validation_and_conflicts(client):
    cat = make_category(client, "Еда", "expense")

    assert client.post("/categories", json={"name": "Еда", "kind": "expense"}).status_code == 409
    assert client.post("/transactions", json={"amount": "-5", "category_id": cat}).status_code == 422
    assert client.post("/transactions", json={"amount": "1.234", "category_id": cat}).status_code == 422
    assert client.post("/transactions", json={"amount": "5", "category_id": 999}).status_code == 404

    client.post("/transactions", json={"amount": "5", "category_id": cat})
    assert client.delete(f"/categories/{cat}").status_code == 409
