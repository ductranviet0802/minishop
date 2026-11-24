from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)
from pydantic.alias_generators import to_camel

Currency = Literal["VND"]
Quantity = Annotated[int, Field(strict=True, ge=1, le=99)]
NO_NULL_CHARACTER = r"^[^\x00]+$"
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=NO_NULL_CHARACTER
    ),
]


def normalize_sku(value: object) -> object:
    if isinstance(value, str):
        return value.strip().upper()
    return value


SkuQuery = Annotated[
    str, Field(min_length=1, max_length=40, pattern=NO_NULL_CHARACTER), BeforeValidator(normalize_sku)
]


class CartStatus(StrEnum):
    OPEN = "OPEN"
    CHECKED_OUT = "CHECKED_OUT"


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    CANCELLED = "CANCELLED"


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel)


class ResponseBody(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class CreateCustomer(RequestBody):
    name: Name
    email: Annotated[EmailStr, Field(max_length=254)]

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            if "<" in value or ">" in value:
                raise ValueError("Enter an email address without a display name")
            return value.strip().lower()
        return value

    @field_validator("email")
    @classmethod
    def lowercase_normalized_email(cls, value: str) -> str:
        return value.lower()


class CreateCart(RequestBody):
    customer_id: UUID


class SetCartItem(RequestBody):
    quantity: Quantity


class CreateOrder(RequestBody):
    cart_id: UUID


class Product(ResponseBody):
    product_id: UUID
    sku: Annotated[str, Field(min_length=1, max_length=40)]
    name: Name
    unit_price: Annotated[int, Field(gt=0)]
    currency: Currency


class ProductList(ResponseBody):
    items: list[Product]
    total: Annotated[int, Field(ge=0)]


class Customer(ResponseBody):
    customer_id: UUID
    name: Name
    email: EmailStr
    created_at: AwareDatetime


class CartItem(ResponseBody):
    product_id: UUID
    sku: Annotated[str, Field(min_length=1, max_length=40)]
    name: Name
    quantity: Quantity
    unit_price: Annotated[int, Field(gt=0)]
    line_total: Annotated[int, Field(gt=0)]


class Cart(ResponseBody):
    cart_id: UUID
    customer_id: UUID
    status: CartStatus
    items: list[CartItem]
    total_amount: Annotated[int, Field(ge=0)]
    currency: Currency
    created_at: AwareDatetime


class OrderItem(CartItem):
    """A snapshot of the item at checkout."""


class Order(ResponseBody):
    order_id: UUID
    cart_id: UUID
    customer_id: UUID
    status: OrderStatus
    items: list[OrderItem]
    total_amount: Annotated[int, Field(gt=0)]
    currency: Currency
    created_at: AwareDatetime
    cancelled_at: AwareDatetime | None


class ErrorDetail(ResponseBody):
    location: list[str | int]
    message: str


class Error(ResponseBody):
    code: str
    message: str
    details: list[ErrorDetail]


class ErrorEnvelope(ResponseBody):
    error: Error
