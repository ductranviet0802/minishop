from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError

from app.models import Cart, CartItem, Customer, Order, OrderItem, Product
from app.seed import reset, seed
from tests.support import fixture_row


def fixture_counts(engine):
    tables = {
        "products": Product,
        "customers": Customer,
        "carts": Cart,
        "cartItems": CartItem,
        "orders": Order,
        "orderItems": OrderItem,
    }
    with engine.connect() as connection:
        return {
            name: connection.scalar(select(func.count()).select_from(table))
            for name, table in tables.items()
        }


def test_migrated_schema_enforces_integrity(engine, manifest):
    cart_id = fixture_row(manifest, "carts", "CHAIN_C_CART")["id"]
    order_id = fixture_row(manifest, "orders", "SINGLE_READ_ORDER")["id"]
    product_id = fixture_row(manifest, "products", "MUG")["id"]
    cases = [
        ("UPDATE products SET unit_price=0 WHERE id=:id", product_id, "ck_products_unit_price"),
        ("UPDATE products SET currency='USD' WHERE id=:id", product_id, "ck_products_currency"),
        ("UPDATE carts SET status='UNKNOWN' WHERE id=:id", cart_id, "ck_carts_status"),
        ("UPDATE cart_items SET quantity=100 WHERE cart_id=:id", cart_id, "ck_cart_items_quantity"),
        ("UPDATE orders SET status='CANCELLED' WHERE id=:id", order_id, "ck_orders_cancellation"),
        ("UPDATE order_items SET quantity=0 WHERE order_id=:id", order_id, "ck_order_items_quantity"),
    ]
    for statement, resource_id, constraint in cases:
        with pytest.raises(IntegrityError) as violation, engine.begin() as connection:
            connection.execute(text(statement), {"id": UUID(resource_id)})
        assert violation.value.orig.diag.constraint_name == constraint

    with pytest.raises(IntegrityError) as violation, engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO carts (id, customer_id, status, created_at) "
            "VALUES (:id, :customer_id, 'OPEN', CURRENT_TIMESTAMP)"
        ), {"id": uuid4(), "customer_id": uuid4()})
    assert violation.value.orig.sqlstate == "23503"


def test_seed_is_idempotent_and_reset_restores_baseline(engine, manifest):
    reset(engine)
    expected = {key: len(manifest[key]) for key in fixture_counts(engine)}
    assert fixture_counts(engine) == expected == {
        "products": 4, "customers": 2, "carts": 9, "cartItems": 10, "orders": 3, "orderItems": 4,
    }
    cart_id = UUID(fixture_row(manifest, "carts", "SINGLE_GET_CART")["id"])
    order_id = UUID(fixture_row(manifest, "orders", "SINGLE_READ_ORDER")["id"])
    empty_id = UUID(fixture_row(manifest, "carts", "EMPTY_CART")["id"])
    try:
        with engine.begin() as connection:
            assert connection.scalar(select(CartItem.quantity).where(CartItem.cart_id == cart_id)) == 2
            assert connection.scalar(select(CartItem.quantity).where(CartItem.cart_id == empty_id)) is None
            assert connection.scalar(select(Order.total_amount).where(Order.id == order_id)) == 160_000
            connection.execute(update(CartItem).where(CartItem.cart_id == cart_id).values(quantity=3))

        assert seed(engine) is False
        assert seed(engine) is False
        assert fixture_counts(engine) == expected
        with engine.connect() as connection:
            assert connection.scalar(select(CartItem.quantity).where(CartItem.cart_id == cart_id)) == 3
            assert connection.scalar(text("SELECT count(*) FROM fixture_seed_history")) == 1
    finally:
        reset(engine)

    assert fixture_counts(engine) == expected
    with engine.connect() as connection:
        assert connection.scalar(select(CartItem.quantity).where(CartItem.cart_id == cart_id)) == 2
        assert connection.scalar(text("SELECT count(*) FROM fixture_seed_history")) == 1
