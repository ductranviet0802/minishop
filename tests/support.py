import json
from pathlib import Path

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "app" / "fixtures" / "lab-v1.json"
API_PREFIX = "/api/v1"
MISSING_ID = "00000000-0000-4000-8000-000000009999"
BAD_ID = "not-a-uuid"
OPERATIONS = {
    ("get", "/products"): ("listProducts", "Products", 200, 422),
    ("get", "/products/{productId}"): ("getProduct", "Products", 200, 404, 422),
    ("post", "/customers"): ("createCustomer", "Customers", 201, 409, 422),
    ("get", "/customers/{customerId}"): ("getCustomer", "Customers", 200, 404, 422),
    ("post", "/carts"): ("createCart", "Carts", 201, 404, 422),
    ("get", "/carts/{cartId}"): ("getCart", "Carts", 200, 404, 422),
    ("put", "/carts/{cartId}/items/{productId}"): (
        "setCartItem", "Carts", 200, 404, 409, 422,
    ),
    ("delete", "/carts/{cartId}/items/{productId}"): (
        "deleteCartItem", "Carts", 200, 404, 409, 422,
    ),
    ("post", "/orders"): ("createOrder", "Orders", 201, 404, 409, 422),
    ("get", "/orders/{orderId}"): ("getOrder", "Orders", 200, 404, 422),
    ("post", "/orders/{orderId}/cancel"): ("cancelOrder", "Orders", 200, 404, 409, 422),
}


def load_fixture():
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def fixture_row(manifest, group, key):
    return next(row for row in manifest[group] if row["key"] == key)


def error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    details = body["error"]
    assert details["code"] == code
    assert details["message"]
    assert isinstance(details["details"], list)
    return details["details"]
