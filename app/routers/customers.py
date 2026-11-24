from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Response

from app import services
from app.routers.common import (
    DatabaseSession,
    created,
    errors,
    example,
    fixture_path,
    set_location,
)
from app.schemas import CreateCustomer, Customer

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.post(
    "",
    operation_id="createCustomer",
    status_code=201,
    response_model=Customer,
    responses=created(409, 422),
    description=(
        "Create a customer with a unique email. For chain B, supply a fresh email and copy "
        "the returned `customerId` into Create Cart."
    ),
)
def create_customer(
    body: Annotated[
        CreateCustomer, Body(openapi_examples=example(
            {"name": "Minh Le", "email": "minh.single@example.com"}, "Create a customer"
        ))
    ],
    session: DatabaseSession,
    response: Response,
):
    customer = services.create_customer(session, body.name, body.email)
    set_location(response, "customers", customer["customer_id"])
    return customer


@router.get(
    "/{customerId}",
    operation_id="getCustomer",
    response_model=Customer,
    responses=errors(404, 422),
)
def get_customer(
    customerId: Annotated[UUID, fixture_path("customers", "LINH")],
    session: DatabaseSession,
):
    return services.get_customer(session, customerId)
