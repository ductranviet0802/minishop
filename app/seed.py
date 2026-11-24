import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import Connection, Engine, Table, delete, select, text
from sqlalchemy.exc import IntegrityError

from app.models import (
    Cart,
    CartItem,
    Customer,
    FixtureSeedHistory,
    Order,
    OrderItem,
    Product,
)

VERSION = "lab-v1"
FIXTURE_LOCK = 0x4D494E4953484F50


def load_manifest() -> dict:
    path = Path(__file__).with_name("fixtures") / f"{VERSION}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _index(records: list[dict]) -> dict[str, dict]:
    records_by_key = {row["key"]: row for row in records}
    if len(records_by_key) != len(records):
        raise ValueError("Fixture contains a duplicate alias.")
    return records_by_key


def _timestamp(value: str) -> datetime:
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None:
        raise ValueError("Fixture timestamps require a timezone.")
    return timestamp.astimezone(UTC)


def _products(records: list[dict]) -> list[dict]:
    return [
        {
            "id": UUID(row["id"]),
            "sku": row["sku"],
            "name": row["name"],
            "unit_price": row["unitPrice"],
            "currency": row["currency"],
        }
        for row in records
    ]


def _customers(records: list[dict]) -> list[dict]:
    return [
        {
            "id": UUID(row["id"]),
            "name": row["name"].strip(),
            "email": row["email"].strip().lower(),
            "created_at": _timestamp(row["createdAt"]),
        }
        for row in records
    ]


def _carts(records: list[dict], customers: dict[str, dict]) -> list[dict]:
    return [
        {
            "id": UUID(row["id"]),
            "customer_id": UUID(customers[row["customer"]]["id"]),
            "status": row["status"],
            "created_at": _timestamp(row["createdAt"]),
        }
        for row in records
    ]


def _cart_items(
    records: list[dict], products: dict[str, dict], carts: dict[str, dict]
) -> list[dict]:
    return [
        {
            "cart_id": UUID(carts[row["cart"]]["id"]),
            "product_id": UUID(products[row["product"]]["id"]),
            "quantity": row["quantity"],
            "unit_price": row["unitPrice"],
        }
        for row in records
    ]


def _orders(
    records: list[dict], customers: dict[str, dict], carts: dict[str, dict]
) -> list[dict]:
    for row in records:
        cart = carts[row["cart"]]
        if cart["customer"] != row["customer"] or cart["status"] != "CHECKED_OUT":
            raise ValueError(
                f"Fixture order {row['key']} has an invalid cart reference."
            )

    return [
        {
            "id": UUID(row["id"]),
            "cart_id": UUID(carts[row["cart"]]["id"]),
            "customer_id": UUID(customers[row["customer"]]["id"]),
            "status": row["status"],
            "total_amount": row["totalAmount"],
            "currency": row["currency"],
            "created_at": _timestamp(row["createdAt"]),
            "cancelled_at": (
                _timestamp(row["cancelledAt"])
                if row["cancelledAt"] is not None
                else None
            ),
        }
        for row in records
    ]


def _order_items(
    records: list[dict], products: dict[str, dict], orders: dict[str, dict]
) -> list[dict]:
    return [
        {
            "order_id": UUID(orders[row["order"]]["id"]),
            "product_id": UUID(products[row["product"]]["id"]),
            "sku": row["sku"],
            "name": row["name"],
            "quantity": row["quantity"],
            "unit_price": row["unitPrice"],
        }
        for row in records
    ]


def _validate_totals(orders: list[dict], order_items: list[dict]) -> None:
    totals: dict[UUID, int] = defaultdict(int)
    for item in order_items:
        totals[item["order_id"]] += item["unit_price"] * item["quantity"]
    for order in orders:
        if order["total_amount"] != totals[order["id"]]:
            raise ValueError(
                f"Fixture order {order['id']} has an incorrect totalAmount."
            )


def manifest_rows(manifest: dict) -> list[tuple[Table, list[dict]]]:
    if manifest.get("version") != VERSION:
        raise ValueError(f"Expected fixture version {VERSION}.")
    try:
        products = _index(manifest["products"])
        customers = _index(manifest["customers"])
        carts = _index(manifest["carts"])
        orders = _index(manifest["orders"])
        order_rows = _orders(manifest["orders"], customers, carts)
        order_items = _order_items(manifest["orderItems"], products, orders)
        _validate_totals(order_rows, order_items)
        return [
            (Product.__table__, _products(manifest["products"])),
            (Customer.__table__, _customers(manifest["customers"])),
            (Cart.__table__, _carts(manifest["carts"], customers)),
            (CartItem.__table__, _cart_items(manifest["cartItems"], products, carts)),
            (Order.__table__, order_rows),
            (OrderItem.__table__, order_items),
        ]
    except KeyError as error:
        raise ValueError(
            f"Fixture contains an unknown alias or missing field {error}."
        ) from error


def _lock_fixture(connection: Connection) -> None:
    connection.execute(
        text("SELECT pg_advisory_xact_lock(:key)"), {"key": FIXTURE_LOCK}
    )


def _apply_manifest(connection: Connection) -> None:
    try:
        for table, rows in manifest_rows(load_manifest()):
            connection.execute(table.insert(), rows)
        connection.execute(
            FixtureSeedHistory.__table__.insert().values(version=VERSION)
        )
    except IntegrityError as error:
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        raise ValueError(
            f"Fixture {VERSION} could not be applied due to a database conflict"
            f" ({constraint or 'an unnamed constraint'})."
            " Check for existing fixture rows or invalid fixture data."
        ) from None


def seed(engine: Engine) -> bool:
    """Apply the fixture once. Return False when its history marker already exists."""
    with engine.begin() as connection:
        _lock_fixture(connection)
        query = select(FixtureSeedHistory.version).where(
            FixtureSeedHistory.version == VERSION
        )
        if connection.scalar(query) is not None:
            return False
        _apply_manifest(connection)
        return True


def reset(engine: Engine) -> None:
    """Restore the fixture while the operator has the verified lab offline."""
    with engine.begin() as connection:
        _lock_fixture(connection)
        other_version = select(FixtureSeedHistory.version).where(
            FixtureSeedHistory.version != VERSION
        )
        if connection.execute(other_version).first() is not None:
            raise ValueError(
                f"Reset only supports databases with fixture version {VERSION}."
            )

        connection.execute(
            text(
                "TRUNCATE TABLE public.order_items, public.orders, public.cart_items, "
                "public.carts, public.customers, public.products"
            )
        )
        connection.execute(
            delete(FixtureSeedHistory).where(FixtureSeedHistory.version == VERSION)
        )
        _apply_manifest(connection)
