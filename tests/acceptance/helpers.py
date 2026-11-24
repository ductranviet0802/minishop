from datetime import datetime, timedelta
from urllib.parse import urlsplit
from uuid import UUID, uuid4


def unique_email():
    return f"minh.{uuid4().hex}@example.com"


def json_response(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def created(api, response, collection, id_field):
    data = json_response(response, 201)
    resource_id = data[id_field]
    assert str(UUID(resource_id)) == resource_id
    location = urlsplit(response.headers["location"])
    if location.netloc:
        origin = urlsplit(str(api.base_url))
        assert (location.scheme, location.netloc) == (origin.scheme, origin.netloc)
    assert location.path == f"/api/v1/{collection}/{resource_id}"
    assert not location.query and not location.fragment
    return data


def assert_utc(value):
    parsed = datetime.fromisoformat(value)
    assert parsed.utcoffset() == timedelta(0)


def new_cart(api, customer_id, product_id=None, quantity=1):
    cart = created(api, api.post("/carts", json={"customerId": customer_id}), "carts", "cartId")
    if product_id is None:
        return cart
    return json_response(
        api.put(f"/carts/{cart['cartId']}/items/{product_id}", json={"quantity": quantity})
    )


def checkout(api, cart_id):
    return created(api, api.post("/orders", json={"cartId": cart_id}), "orders", "orderId")


def assert_money(document):
    assert document["currency"] == "VND"
    assert type(document["totalAmount"]) is int
    assert document["totalAmount"] == sum(item["lineTotal"] for item in document["items"])
    for item in document["items"]:
        assert type(item["unitPrice"]) is int
        assert type(item["lineTotal"]) is int
        assert item["lineTotal"] == item["quantity"] * item["unitPrice"]
