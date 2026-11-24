from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Response

from app import services
from app.routers.common import (
    DatabaseSession,
    created,
    errors,
    example,
    fixture_id,
    fixture_path,
    set_location,
)
from app.schemas import CreateOrder, Order

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post(
    "",
    operation_id="createOrder",
    status_code=201,
    response_model=Order,
    responses=created(404, 409, 422),
    description=(
        "Check out a nonempty OPEN cart and place an order. In chain B, use the `cartId` "
        "from Set Cart Item and verify PLACED, the customer and cart UUIDs, and 135,000 VND. "
        "In chain C, use the `cartId` from Get Cart and copy the returned `orderId` into Cancel Order."
    ),
)
def create_order(
    body: Annotated[
        CreateOrder, Body(openapi_examples=example(
            {"cartId": fixture_id("carts", "SINGLE_CHECKOUT_CART")}, "Checkout fixture"
        ))
    ],
    session: DatabaseSession,
    response: Response,
):
    order = services.create_order(session, body.cart_id)
    set_location(response, "orders", order["order_id"])
    return order


@router.get(
    "/{orderId}",
    operation_id="getOrder",
    response_model=Order,
    responses=errors(404, 422),
    description=(
        "Read an order with the item details and prices captured at checkout. In chain C, use "
        "the `orderId` from Cancel Order. Verify CANCELLED, `cancelledAt`, and the same "
        "items and 170,000 VND total."
    ),
)
def get_order(
    orderId: Annotated[UUID, fixture_path("orders", "SINGLE_READ_ORDER")],
    session: DatabaseSession,
):
    return services.get_order(session, orderId)


@router.post(
    "/{orderId}/cancel",
    operation_id="cancelOrder",
    response_model=Order,
    responses=errors(404, 409, 422),
    description=(
        "Cancel a PLACED order. Cancellation preserves the items and total. In chain C, use "
        "the `orderId` from Create Order and copy the returned `orderId` into Get Order."
    ),
)
def cancel_order(
    orderId: Annotated[UUID, fixture_path("orders", "SINGLE_CANCEL_ORDER")],
    session: DatabaseSession,
):
    return services.cancel_order(session, orderId)
