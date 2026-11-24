from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app import services
from app.routers.common import DatabaseSession, errors, example, fixture_path
from app.schemas import Product, ProductList, SkuQuery

router = APIRouter(prefix="/products", tags=["Products"])


@router.get(
    "",
    operation_id="listProducts",
    response_model=ProductList,
    responses=errors(422),
    description=(
        "List products sorted by SKU. Supply `sku` to match one SKU. "
        "In chain A, use `MUG-01` and copy `items[0].productId` into Get Product."
    ),
)
def list_products(
    session: DatabaseSession,
    sku: Annotated[SkuQuery | None, Query(openapi_examples=example("MUG-01", "Chain A"))] = None,
):
    items = services.list_products(session, sku)
    return {"items": items, "total": len(items)}


@router.get(
    "/{productId}",
    operation_id="getProduct",
    response_model=Product,
    responses=errors(404, 422),
    description=(
        "Read a product by UUID. The example is NOTE. In chain A, use the UUID "
        "from List Products and copy the returned `productId` into Set Cart Item."
    ),
)
def get_product(
    productId: Annotated[UUID, fixture_path("products", "NOTE", "MUG")],
    session: DatabaseSession,
):
    return services.get_product(session, productId)
