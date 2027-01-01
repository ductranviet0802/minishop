from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import Cart, CartItem, Customer, Order, OrderItem, Product, utc_now


def _not_found(resource: str) -> DomainError:
    return DomainError(
        404, f"{resource.upper()}_NOT_FOUND", f"{resource} was not found."
    )


def _checked_out_cart() -> DomainError:
    return DomainError(409, "CART_ALREADY_CHECKED_OUT", "Cart is already checked out.")


def require_open_cart(cart: Cart) -> None:
    if cart.status != "OPEN":
        raise _checked_out_cart()


def require_placed_order(order: Order) -> None:
    if order.status != "PLACED":
        raise DomainError(409, "ORDER_ALREADY_CANCELLED", "Order is already cancelled.")


def _product_data(product: Product) -> dict:
    return {
        "product_id": product.id,
        "sku": product.sku,
        "name": product.name,
        "unit_price": product.unit_price,
        "currency": product.currency,
    }


def list_products(session: Session, sku: str | None = None) -> list[dict]:
    query = select(Product).order_by(Product.sku)
    if sku is not None:
        query = query.where(Product.sku == sku.strip().upper())
    return [_product_data(product) for product in session.scalars(query)]


def _get_product(session: Session, product_id: UUID) -> Product:
    product = session.get(Product, product_id)
    if product is None:
        raise _not_found("Product")
    return product


def get_product(session: Session, product_id: UUID) -> dict:
    return _product_data(_get_product(session, product_id))


def _customer_data(customer: Customer) -> dict:
    return {
        "customer_id": customer.id,
        "name": customer.name,
        "email": customer.email,
        "created_at": customer.created_at,
    }


def _get_customer(session: Session, customer_id: UUID) -> Customer:
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise _not_found("Customer")
    return customer


def get_customer(session: Session, customer_id: UUID) -> dict:
    return _customer_data(_get_customer(session, customer_id))


def _constraint_name(error: IntegrityError) -> str | None:
    return getattr(getattr(error.orig, "diag", None), "constraint_name", None)


def create_customer(session: Session, name: str, email: str) -> dict:
    name = name.strip()
    if not 1 <= len(name) <= 100:
        raise DomainError(
            422,
            "VALIDATION_ERROR",
            "Request validation failed",
            details=({
                "location": ["body", "name"],
                "message": "Name must contain 1 to 100 characters after trimming.",
            },),
        )

    try:
        with session.begin():
            customer = Customer(name=name, email=email.strip().lower())
            session.add(customer)
            session.flush()
            return _customer_data(customer)
    except IntegrityError as error:
        if _constraint_name(error) == "uq_customers_email":
            raise DomainError(
                409, "EMAIL_ALREADY_EXISTS", "Email is already registered."
            ) from None
        raise


def _item_data(
    product_id: UUID,
    sku: str,
    name: str,
    quantity: int,
    unit_price: int,
) -> dict:
    return {
        "product_id": product_id,
        "sku": sku,
        "name": name,
        "quantity": quantity,
        "unit_price": unit_price,
        "line_total": quantity * unit_price,
    }


def total_amount(items: Iterable[dict]) -> int:
    return sum(item["line_total"] for item in items)


def _cart_data(cart: Cart, items: list[dict]) -> dict:
    return {
        "cart_id": cart.id,
        "customer_id": cart.customer_id,
        "status": cart.status,
        "items": items,
        "total_amount": total_amount(items),
        "currency": "VND",
        "created_at": cart.created_at,
    }


def create_cart(session: Session, customer_id: UUID) -> dict:
    with session.begin():
        _get_customer(session, customer_id)
        cart = Cart(customer_id=customer_id, status="OPEN")
        session.add(cart)
        session.flush()
        return _cart_data(cart, [])


def get_cart(session: Session, cart_id: UUID) -> dict:
    query = (
        select(Cart, CartItem, Product)
        .select_from(Cart)
        .outerjoin(CartItem, CartItem.cart_id == Cart.id)
        .outerjoin(Product, Product.id == CartItem.product_id)
        .where(Cart.id == cart_id)
        .order_by(Product.sku)
        .execution_options(populate_existing=True)
    )
    rows = session.execute(query).all()
    if not rows:
        raise _not_found("Cart")
    items = [
        _item_data(
            product.id, product.sku, product.name, item.quantity, item.unit_price
        )
        for _, item, product in rows
        if item is not None
    ]
    return _cart_data(rows[0][0], items)


def _lock_open_cart(session: Session, cart_id: UUID) -> Cart:
    query = select(Cart).where(Cart.id == cart_id).with_for_update()
    cart = session.scalars(
        query.execution_options(populate_existing=True)
    ).one_or_none()
    if cart is None:
        raise _not_found("Cart")
    require_open_cart(cart)
    return cart


def set_cart_item(
    session: Session, cart_id: UUID, product_id: UUID, quantity: int
) -> dict:
    with session.begin():
        _lock_open_cart(session, cart_id)
        product = _get_product(session, product_id)
        cart_item = insert(CartItem).values(
            cart_id=cart_id,
            product_id=product_id,
            quantity=quantity,
            unit_price=product.unit_price,
        )
        session.execute(
            cart_item.on_conflict_do_update(
                index_elements=[CartItem.cart_id, CartItem.product_id],
                set_={"quantity": cart_item.excluded.quantity},
            )
        )
        return get_cart(session, cart_id)


def delete_cart_item(session: Session, cart_id: UUID, product_id: UUID) -> dict:
    with session.begin():
        _lock_open_cart(session, cart_id)
        statement = (
            delete(CartItem)
            .where(CartItem.cart_id == cart_id, CartItem.product_id == product_id)
            .returning(CartItem.product_id)
        )
        if session.scalar(statement) is None:
            raise DomainError(404, "CART_ITEM_NOT_FOUND", "Cart item was not found.")
        return get_cart(session, cart_id)


def _order_data(order: Order, items: list[dict]) -> dict:
    return {
        "order_id": order.id,
        "cart_id": order.cart_id,
        "customer_id": order.customer_id,
        "status": order.status,
        "items": items,
        "total_amount": order.total_amount,
        "currency": order.currency,
        "created_at": order.created_at,
        "cancelled_at": order.cancelled_at,
    }


def _write_order(session: Session, cart_id: UUID) -> dict:
    cart = _lock_open_cart(session, cart_id)
    items = get_cart(session, cart_id)["items"]
    if not items:
        raise DomainError(409, "CART_EMPTY", "Cart is empty.")
    order = Order(
        cart_id=cart_id,
        customer_id=cart.customer_id,
        status="PLACED",
        total_amount=total_amount(items),
        currency="VND",
    )
    session.add(order)
    session.flush()
    session.add_all(
        OrderItem(
            order_id=order.id,
            product_id=item["product_id"],
            sku=item["sku"],
            name=item["name"],
            quantity=item["quantity"],
            unit_price=item["unit_price"],
        )
        for item in items
    )
    session.execute(update(Cart).where(Cart.id == cart_id).values(status="CHECKED_OUT"))
    return _order_data(order, items)


def create_order(session: Session, cart_id: UUID) -> dict:
    try:
        with session.begin():
            return _write_order(session, cart_id)
    except IntegrityError as error:
        if _constraint_name(error) == "uq_orders_cart_id":
            raise _checked_out_cart() from None
        raise


def get_order(session: Session, order_id: UUID) -> dict:
    query = (
        select(Order, OrderItem)
        .select_from(Order)
        .outerjoin(OrderItem, OrderItem.order_id == Order.id)
        .where(Order.id == order_id)
        .order_by(OrderItem.sku)
        .execution_options(populate_existing=True)
    )
    rows = session.execute(query).all()
    if not rows:
        raise _not_found("Order")
    items = [
        _item_data(item.product_id, item.sku, item.name, item.quantity, item.unit_price)
        for _, item in rows
        if item is not None
    ]
    return _order_data(rows[0][0], items)


def cancel_order(session: Session, order_id: UUID) -> dict:
    with session.begin():
        query = select(Order).where(Order.id == order_id).with_for_update()
        order = session.scalars(
            query.execution_options(populate_existing=True)
        ).one_or_none()
        if order is None:
            raise _not_found("Order")
        require_placed_order(order)
        session.execute(
            update(Order)
            .where(Order.id == order_id)
            .values(status="CANCELLED", cancelled_at=utc_now())
        )
        return get_order(session, order_id)
