import pytest
from pydantic import ValidationError

from app.schemas import CreateCustomer, SetCartItem


def test_customer_input_normalization():
    customer = CreateCustomer.model_validate({"name": "  Minh Le ", "email": "  MINH@EXAMPLE.COM "})
    assert customer.name == "Minh Le"
    assert customer.email == "minh@example.com"


@pytest.mark.parametrize("name", ["\t ", "A" * 101])
def test_rejects_invalid_name_after_trimming(name):
    with pytest.raises(ValidationError):
        CreateCustomer.model_validate({"name": name, "email": "minh@example.com"})


@pytest.mark.parametrize("quantity", [1, 99])
def test_accepts_strict_quantity_bounds(quantity):
    assert SetCartItem.model_validate({"quantity": quantity}).quantity == quantity


@pytest.mark.parametrize("quantity", [0, 100, 1.0, 1.5, "2", True, None])
def test_rejects_invalid_quantity(quantity):
    with pytest.raises(ValidationError):
        SetCartItem.model_validate({"quantity": quantity})
