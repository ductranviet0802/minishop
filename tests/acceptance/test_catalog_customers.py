import pytest

from tests.acceptance.helpers import assert_utc, created, json_response, unique_email
from tests.support import BAD_ID, MISSING_ID, error


def test_catalog_returns_sorted_fixture_and_filter(api, manifest, seeded):
    expected = sorted(manifest["products"], key=lambda product: product["sku"])
    items = json_response(api.get("/products"))
    assert items["total"] == len(expected)
    assert items["items"] == [
        {
            "productId": product["id"],
            "sku": product["sku"],
            "name": product["name"],
            "unitPrice": product["unitPrice"],
            "currency": product["currency"],
        }
        for product in expected
    ]
    mug = seeded("products", "MUG")
    filtered = json_response(api.get("/products", params={"sku": "  mug-01  "}))
    assert filtered == {"items": [items["items"][1]], "total": 1}
    assert filtered["items"][0]["productId"] == mug["id"]
    assert json_response(api.get("/products", params={"sku": "MUG"})) == {"items": [], "total": 0}


@pytest.mark.parametrize("sku", ["", "   ", "9" * 41])
def test_invalid_sku(api, sku):
    details = error(api.get("/products", params={"sku": sku}), 422, "VALIDATION_ERROR")
    assert ["query", "sku"] in [item["location"] for item in details]


def test_read_product_and_missing_ids(api, seeded):
    note = seeded("products", "NOTE")
    product = json_response(api.get(f"/products/{note['id']}"))
    assert (product["productId"], product["sku"], product["unitPrice"]) == (
        note["id"], note["sku"], note["unitPrice"],
    )
    error(api.get(f"/products/{MISSING_ID}"), 404, "PRODUCT_NOT_FOUND")
    error(api.get(f"/products/{BAD_ID}"), 422, "VALIDATION_ERROR")


def test_create_customer_normalizes_and_reads_back(api):
    email = unique_email()
    response = api.post("/customers", json={"name": "  Minh Le ", "email": f" {email.upper()} "})
    customer = created(api, response, "customers", "customerId")
    assert customer["name"] == "Minh Le"
    assert customer["email"] == email
    assert_utc(customer["createdAt"])
    assert json_response(api.get(f"/customers/{customer['customerId']}")) == customer
    error(api.post("/customers", json={"name": "Another", "email": email}), 409, "EMAIL_ALREADY_EXISTS")


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"name": "Minh"}, "email"),
        ({"email": "minh@example.com"}, "name"),
        ({"name": "Minh", "email": "bad-address"}, "email"),
        ({"name": "Minh", "email": "a" * 243 + "@example.com"}, "email"),
        ({"name": "   ", "email": "minh@example.com"}, "name"),
        ({"name": "a" * 101, "email": "minh@example.com"}, "name"),
        ({"name": "Minh", "email": "minh@example.com", "id": MISSING_ID}, "id"),
    ],
)
def test_bad_customer_payload(api, payload, field):
    details = error(api.post("/customers", json=payload), 422, "VALIDATION_ERROR")
    assert ["body", field] in [item["location"] for item in details]


def test_malformed_json_returns_envelope_without_input(api):
    message = "example-private-input"
    response = api.post(
        "/customers", content=f'{{"name":{message}}}', headers={"Content-Type": "application/json"}
    )
    assert error(response, 422, "VALIDATION_ERROR")
    assert message not in response.text


def test_seed_customer_and_duplicate_email(api, seeded):
    linh = seeded("customers", "LINH")
    data = json_response(api.get(f"/customers/{linh['id']}"))
    assert (data["customerId"], data["name"], data["email"]) == (linh["id"], linh["name"], linh["email"])
    error(
        api.post("/customers", json={"name": "Minh", "email": linh["email"].upper()}),
        409,
        "EMAIL_ALREADY_EXISTS",
    )
    error(api.get(f"/customers/{MISSING_ID}"), 404, "CUSTOMER_NOT_FOUND")
    error(api.get(f"/customers/{BAD_ID}"), 422, "VALIDATION_ERROR")
