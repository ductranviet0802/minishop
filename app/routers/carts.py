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
from app.schemas import Cart, CreateCart, SetCartItem

router = APIRouter(prefix="/carts", tags=["Carts"])


@router.post(
    "",
    operation_id="createCart",
    status_code=201,
    response_model=Cart,
    responses=created(404, 422),
    description=(
        "Create an OPEN cart with zero items and zero total. In chain B, use the "
        "`customerId` from Create Customer and copy the returned `cartId` into Set Cart Item."
    ),
)
def create_cart(
    body: Annotated[
        CreateCart, Body(openapi_examples=example({"customerId": fixture_id("customers", "AN")}, "AN"))
    ],
    session: DatabaseSession,
    response: Response,
):
    cart = services.create_cart(session, body.customer_id)
    set_location(response, "carts", cart["cart_id"])
    return cart


@router.get(
    "/{cartId}",
    operation_id="getCart",
    response_model=Cart,
    responses=errors(404, 422),
    description=(
        "Read an OPEN or CHECKED_OUT cart. In chain A, use the `cartId` from Set Cart Item "
        "and verify 2 MUG and 160,000 VND. In chain C, use CHAIN_C_CART, verify 1 MUG and 2 NOTE "
        "at 170,000 VND, and copy the returned `cartId` into Create Order."
    ),
)
def get_cart(
    cartId: Annotated[UUID, fixture_path("carts", "SINGLE_GET_CART", "CHAIN_C_CART")],
    session: DatabaseSession,
):
    return services.get_cart(session, cartId)


@router.put(
    "/{cartId}/items/{productId}",
    operation_id="setCartItem",
    response_model=Cart,
    responses=errors(404, 409, 422),
    description=(
        "Set an absolute quantity. Resending the same request keeps the amount and number of "
        "lines the same. In chain A, use CHAIN_A_CART, the `productId` from Get Product, "
        "and quantity 2. Copy the returned `cartId` into Get Cart. "
        "In chain B, use the `cartId` from Create Cart, product NOTE, and quantity 3. "
        "Copy the returned `cartId` into Create Order."
    ),
)
def set_cart_item(
    cartId: Annotated[UUID, fixture_path("carts", "SINGLE_PUT_CART", "CHAIN_A_CART")],
    productId: Annotated[UUID, fixture_path("products", "NOTE", "MUG")],
    body: Annotated[SetCartItem, Body(openapi_examples=example({"quantity": 3}, "Set quantity"))],
    session: DatabaseSession,
):
    return services.set_cart_item(session, cartId, productId, body.quantity)


@router.delete(
    "/{cartId}/items/{productId}",
    operation_id="deleteCartItem",
    response_model=Cart,
    responses=errors(404, 409, 422),
    description=(
        "Remove the entire product line from an OPEN cart and return the updated cart. "
        "A missing cart returns CART_NOT_FOUND, a missing line returns CART_ITEM_NOT_FOUND, "
        "and a checked-out cart returns CART_ALREADY_CHECKED_OUT."
    ),
)
def delete_cart_item(
    cartId: Annotated[UUID, fixture_path("carts", "CHAIN_C_CART")],
    productId: Annotated[UUID, fixture_path("products", "NOTE", "MUG")],
    session: DatabaseSession,
):
    return services.delete_cart_item(session, cartId, productId)
