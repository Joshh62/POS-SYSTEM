import os
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models
from app.routers import inventory


@pytest.fixture(scope="module")
def pg_engine():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL required for inventory read assurance")
    engine = create_engine(url)
    models.Base.metadata.drop_all(engine)
    models.Base.metadata.create_all(engine)
    yield engine
    models.Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def seeded(pg_engine):
    with pg_engine.connect() as connection:
        outer = connection.begin()
        db = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield from seed(db)
        finally:
            db.close()
            outer.rollback()


def seed(db):
    db.add_all([models.Business(business_id=i, name=f"Test {i}") for i in (1, 2, 3)])
    db.flush()
    db.add_all([models.Branch(branch_id=i, business_id=b, name=f"Branch {i}")
                for i, b in ((10, 1), (11, 1), (20, 2))])
    db.add_all([models.Product(product_id=i, business_id=b, product_name=f"Product {i}")
                for i, b in ((100, 1), (200, 2))])
    db.flush()
    for branch, product in ((10, 100), (11, 100), (20, 200), (10, 200)):
        db.add(models.BranchInventory(branch_id=branch, product_id=product, stock_quantity=2))
        db.add(models.InventoryBatch(branch_id=branch, product_id=product, quantity=2,
                                     expiry_date=date.today()-timedelta(days=2)))
    db.commit()
    yield db


def actor(role, business=1, branch=10):
    return SimpleNamespace(role=role, business_id=business, branch_id=branch)


def read(db, user, selected, endpoint):
    if endpoint == "stock":
        return [(r.branch_id, r.product_id) for r in inventory.get_inventory(selected, db, user)]
    if endpoint == "low":
        return [(r.branch_id, r.product_id) for r in inventory.get_low_stock_products(5, selected, db, user)["low_stock_items"]]
    if endpoint == "expiry":
        result = inventory.get_expiring_batches(selected, db, user)
        return [(r["branch_id"], r["product_id"]) for r in result["expired"]+result["expiring_soon"]]
    # Batch response has no branch field; count per product instead.
    return [(p, len(inventory.get_product_batches(p, selected, db, user))) for p in (100, 200)]


@pytest.mark.parametrize("endpoint", ["stock", "low", "expiry", "batch"])
@pytest.mark.parametrize("role,business,branch,selected,expected", [
    ("admin", 1, 10, None, [(10,100),(11,100)]),
    ("admin", 1, 10, 11, [(11,100)]),
    ("admin", 3, 10, None, []),
    ("manager", 1, 10, 20, [(10,100)]),
    ("superadmin", None, None, None, [(10,100),(11,100),(20,200)]),
    ("superadmin", None, None, 20, [(20,200)]),
])
def test_read_scope(seeded, endpoint, role, business, branch, selected, expected):
    result = read(seeded, actor(role,business,branch), selected, endpoint)
    if endpoint == "batch":
        expected = [(p, sum(product == p for _, product in expected)) for p in (100,200)]
    assert sorted(result) == sorted(expected)


@pytest.mark.parametrize("endpoint", ["stock", "low", "expiry", "batch"])
@pytest.mark.parametrize("user,selected", [
    (actor("admin"), 20),
    (actor("admin"), 999),
    (actor("manager", 1, 20), None),
    (actor("manager", 1, None), None),
    (actor("admin", None), None),
    (actor("cashier"), None),
])
def test_invalid_scope_rejected(seeded, endpoint, user, selected):
    with pytest.raises(HTTPException) as exc:
        read(seeded, user, selected, endpoint)
    assert exc.value.status_code == 403
