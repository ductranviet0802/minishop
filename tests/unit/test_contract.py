import json

from openapi_spec_validator import validate

from app.main import app
from tests.support import API_PREFIX, OPERATIONS, load_fixture


def test_openapi_is_valid_and_has_exact_operations():
    spec = app.openapi()
    validate(spec)
    found = {
        (method, path[len(API_PREFIX):]): operation
        for path, entry in spec["paths"].items()
        for method, operation in entry.items()
        if path.startswith(API_PREFIX + "/")
    }
    assert all(path.startswith(API_PREFIX + "/") for path in spec["paths"])
    assert found.keys() == OPERATIONS.keys()
    assert len({operation["operationId"] for operation in found.values()}) == len(OPERATIONS)
    for key, (operation_id, tag, success, *errors) in OPERATIONS.items():
        operation = found[key]
        assert operation["operationId"] == operation_id
        assert operation["tags"] == [tag]
        responses = operation["responses"]
        if success == 201:
            assert "Location" in responses["201"]["headers"]
        assert "application/json" in responses[str(success)]["content"]
        for status in errors:
            schema = responses[str(status)]["content"]["application/json"]["schema"]
            assert schema["$ref"] == "#/components/schemas/ErrorEnvelope"


def test_openapi_documents_public_contract_and_fixture_examples():
    spec = app.openapi()
    schemas = spec["components"]["schemas"]
    product = schemas["Product"]
    assert set(product["required"]) == {"productId", "sku", "name", "unitPrice", "currency"}
    assert product["properties"]["unitPrice"]["type"] == "integer"
    order = schemas["Order"]
    assert "cancelledAt" in order["required"]
    assert {"type": "null"} in order["properties"]["cancelledAt"]["anyOf"]

    for name, fields in {
        "CreateCustomer": {"name", "email"},
        "CreateCart": {"customerId"},
        "SetCartItem": {"quantity"},
        "CreateOrder": {"cartId"},
    }.items():
        assert set(schemas[name]["required"]) == fields
        assert set(schemas[name]["properties"]) == fields
        assert schemas[name]["additionalProperties"] is False
    quantity = schemas["SetCartItem"]["properties"]["quantity"]
    assert quantity["type"] == "integer"
    assert (quantity["minimum"], quantity["maximum"]) == (1, 99)

    manifest = load_fixture()
    examples = collect_examples(spec)
    for group in ("products", "customers", "carts", "orders"):
        assert any(row["id"] in examples for row in manifest[group]), group


def collect_examples(value):
    if isinstance(value, dict):
        return " ".join(
            json.dumps(child) if key in ("example", "examples") else collect_examples(child)
            for key, child in value.items()
        )
    if isinstance(value, list):
        return " ".join(collect_examples(child) for child in value)
    return ""
