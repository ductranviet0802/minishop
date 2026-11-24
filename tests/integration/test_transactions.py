from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, func, select, update
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import Cart, Order, OrderItem, Product
from app.services import (
    create_cart,
    create_customer,
    create_order,
    get_order,
    set_cart_item,
)
from tests.support import fixture_row


def customer_id(manifest):
    return UUID(fixture_row(manifest, "customers", "LINH")["id"])


def catalog_id(manifest, key="MUG"):
    return UUID(fixture_row(manifest, "products", key)["id"])


def populated_cart(engine, manifest, quantity=1):
    with Session(engine) as session:
        cart = create_cart(session, customer_id(manifest))
        cart_id = cart["cart_id"]
        set_cart_item(session, cart_id, catalog_id(manifest), quantity)
        return cart_id


def test_checkout_rollback_after_order_insert(engine, manifest):
    cart_id = populated_cart(engine, manifest)
    inserted_ids = []

    class ForcedFailure(RuntimeError):
        pass

    def fail_during_snapshots(session, flush_context, instances):
        if any(isinstance(row, OrderItem) for row in session.new):
            inserted_ids.extend(session.scalars(select(Order.id).where(Order.cart_id == cart_id)))
            raise ForcedFailure("simulated failure while writing snapshots")

    with Session(engine) as session:
        event.listen(session, "before_flush", fail_during_snapshots)
        with pytest.raises(ForcedFailure, match="writing snapshots"):
            create_order(session, cart_id)

    assert len(inserted_ids) == 1, "The failure must occur after the row was inserted"
    with Session(engine) as session:
        assert session.get(Cart, cart_id).status == "OPEN"
        assert session.scalar(select(Order.id).where(Order.cart_id == cart_id)) is None
        assert session.scalar(select(OrderItem.order_id).where(OrderItem.order_id == inserted_ids[0])) is None


def test_cart_price_and_order_snapshot_survive_catalog_changes(engine, manifest):
    product_id = catalog_id(manifest, "PEN")
    original = fixture_row(manifest, "products", "PEN")
    with Session(engine) as session:
        cart_id = create_cart(session, customer_id(manifest))["cart_id"]
        set_cart_item(session, cart_id, product_id, 1)
    try:
        with engine.begin() as connection:
            connection.execute(update(Product).where(Product.id == product_id).values(unit_price=50_000))
        with Session(engine) as session:
            cart = set_cart_item(session, cart_id, product_id, 3)
            assert cart["total_amount"] == 3 * original["unitPrice"]
            order = create_order(session, cart_id)
        with engine.begin() as connection:
            connection.execute(update(Product).where(Product.id == product_id).values(
                name="Updated pen", sku="UPDATED-PEN", unit_price=80_000,
            ))
        with Session(engine) as session:
            snapshot = get_order(session, order["order_id"])
            assert snapshot == order
            assert snapshot["items"][0]["name"] == original["name"]
            assert snapshot["items"][0]["sku"] == original["sku"]
            assert snapshot["items"][0]["unit_price"] == original["unitPrice"]
    finally:
        with engine.begin() as connection:
            connection.execute(update(Product).where(Product.id == product_id).values(
                name=original["name"], sku=original["sku"], unit_price=original["unitPrice"],
            ))


def test_parallel_checkout_uses_separate_sessions_and_persists_one_order(engine, manifest):
    cart_id = populated_cart(engine, manifest, 2)
    barrier = Barrier(2, timeout=10)

    def place():
        with Session(engine) as session:
            barrier.wait()
            try:
                return create_order(session, cart_id)
            except DomainError as error:
                return error.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        attempts = [executor.submit(place) for _ in range(2)]
        outcomes = [attempt.result(timeout=20) for attempt in attempts]
    assert outcomes.count("CART_ALREADY_CHECKED_OUT") == 1
    order, = [result for result in outcomes if isinstance(result, dict)]
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Order).where(Order.cart_id == cart_id)) == 1
        assert session.scalar(select(func.count()).select_from(OrderItem).where(OrderItem.order_id == order["order_id"])) == 1
        assert session.get(Cart, cart_id).status == "CHECKED_OUT"


def test_duplicate_customer_conflict_rolls_back_session(engine):
    email = f"duplicate.{uuid4().hex}@example.com"
    with Session(engine) as session:
        create_customer(session, "First", email)
        with pytest.raises(DomainError) as violation:
            create_customer(session, "Second", email)
        assert violation.value.code == "EMAIL_ALREADY_EXISTS"
        stored = create_customer(session, "Third", f"healthy.{email}")
        assert stored["email"] == f"healthy.{email}"
