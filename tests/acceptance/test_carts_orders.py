import pytest

from tests.acceptance.helpers import (
    assert_money,
    assert_utc,
    checkout,
    json_response,
    new_cart,
)
from tests.support import BAD_ID, MISSING_ID, error


def test_create_cart_and_read_it_back(api, seeded):
    customer_id = seeded("customers", "AN")["id"]
    cart = new_cart(api, customer_id)
    assert cart["customerId"] == customer_id
    assert (cart["status"], cart["items"], cart["totalAmount"]) == ("OPEN", [], 0)
    assert_money(cart)
    assert_utc(cart["createdAt"])
    assert json_response(api.get(f"/carts/{cart['cartId']}")) == cart
    assert new_cart(api, customer_id)["cartId"] != cart["cartId"]
    error(api.post("/carts", json={"customerId": MISSING_ID}), 404, "CUSTOMER_NOT_FOUND")
    error(api.post("/carts", json={"customerId": BAD_ID}), 422, "VALIDATION_ERROR")
    error(api.post("/carts", json={}), 422, "VALIDATION_ERROR")
    error(api.post("/carts", json={"customerId": customer_id, "status": "OPEN"}), 422, "VALIDATION_ERROR")


def test_read_seeded_populated_and_checked_out_carts(api, seeded):
    populated_id = seeded("carts", "SINGLE_GET_CART")["id"]
    populated = json_response(api.get(f"/carts/{populated_id}"))
    assert (populated["status"], populated["totalAmount"]) == ("OPEN", 240_000)
    assert [(item["sku"], item["quantity"]) for item in populated["items"]] == [("BAG-01", 2)]
    assert_money(populated)
    checked_out_id = seeded("carts", "SINGLE_READ_ORDER_CART")["id"]
    checked_out = json_response(api.get(f"/carts/{checked_out_id}"))
    assert (checked_out["status"], checked_out["totalAmount"]) == ("CHECKED_OUT", 160_000)
    assert_money(checked_out)
    error(api.get(f"/carts/{MISSING_ID}"), 404, "CART_NOT_FOUND")
    error(api.get(f"/carts/{BAD_ID}"), 422, "VALIDATION_ERROR")


def test_delete_cart_item_and_last_line(api, seeded):
    # Chain C needs its seeded cart intact for checkout and cancellation.
    note = seeded("products", "NOTE")["id"]
    mug = seeded("products", "MUG")["id"]
    initial = new_cart(api, seeded("customers", "AN")["id"], mug)
    path = f"/carts/{initial['cartId']}"
    full = json_response(api.put(f"{path}/items/{note}", json={"quantity": 2}))
    assert (full["status"], full["totalAmount"]) == ("OPEN", 170_000)

    cart = json_response(api.delete(f"{path}/items/{note}"))
    assert cart == initial
    assert [(item["productId"], item["quantity"]) for item in cart["items"]] == [(mug, 1)]
    assert cart["totalAmount"] == 80_000
    assert json_response(api.get(path)) == cart
    error(api.delete(f"{path}/items/{note}"), 404, "CART_ITEM_NOT_FOUND")
    assert json_response(api.get(path)) == cart

    empty = json_response(api.delete(f"{path}/items/{mug}"))
    assert empty["items"] == []
    assert empty["totalAmount"] == 0
    assert json_response(api.get(path)) == empty


def test_delete_cart_item_errors(api, seeded):
    closed = seeded("carts", "SINGLE_READ_ORDER_CART")["id"]
    mug = seeded("products", "MUG")["id"]
    error(api.delete(f"/carts/{closed}/items/{mug}"), 409, "CART_ALREADY_CHECKED_OUT")
    error(api.delete(f"/carts/{MISSING_ID}/items/{mug}"), 404, "CART_NOT_FOUND")
    error(api.delete(f"/carts/{BAD_ID}/items/{mug}"), 422, "VALIDATION_ERROR")
    error(api.delete(f"/carts/{closed}/items/{BAD_ID}"), 422, "VALIDATION_ERROR")


def test_put_add_update_repeat_and_read(api, seeded):
    note = seeded("products", "NOTE")
    mug = seeded("products", "MUG")
    cart_id = seeded("carts", "SINGLE_PUT_CART")["id"]
    item_path = f"/carts/{cart_id}/items/{note['id']}"
    updated_cart = json_response(api.put(item_path, json={"quantity": 3}))
    repeated = json_response(api.put(item_path, json={"quantity": 3}))
    assert repeated == updated_cart
    assert repeated["totalAmount"] == 135_000
    assert repeated["items"] == [{
        "productId": note["id"], "sku": note["sku"], "name": note["name"],
        "quantity": 3, "unitPrice": 45_000, "lineTotal": 135_000,
    }]
    assert json_response(api.get(f"/carts/{cart_id}")) == updated_cart
    customer_id = seeded("customers", "LINH")["id"]
    new_id = new_cart(api, customer_id, note["id"], 3)["cartId"]
    added_cart = json_response(api.put(f"/carts/{new_id}/items/{mug['id']}", json={"quantity": 2}))
    assert len(added_cart["items"]) == 2
    assert added_cart["totalAmount"] == 295_000
    assert_money(added_cart)
    assert json_response(api.get(f"/carts/{new_id}")) == added_cart


@pytest.mark.parametrize("quantity", [0, 100, 1.0, 2.5, "2", True, None])
def test_put_rejects_invalid_quantity(api, seeded, quantity):
    cart_id = seeded("carts", "EMPTY_CART")["id"]
    product_id = seeded("products", "MUG")["id"]
    details = error(
        api.put(f"/carts/{cart_id}/items/{product_id}", json={"quantity": quantity}),
        422,
        "VALIDATION_ERROR",
    )
    assert ["body", "quantity"] in [detail["location"] for detail in details]


def test_put_checks_validation_cart_status_then_product(api, seeded):
    open_id = seeded("carts", "EMPTY_CART")["id"]
    closed_id = seeded("carts", "SINGLE_READ_ORDER_CART")["id"]
    note_id = seeded("products", "NOTE")["id"]
    request = {"quantity": 1}
    error(api.put(f"/carts/{BAD_ID}/items/{MISSING_ID}", json=request), 422, "VALIDATION_ERROR")
    error(api.put(f"/carts/{MISSING_ID}/items/{BAD_ID}", json=request), 422, "VALIDATION_ERROR")
    error(api.put(f"/carts/{MISSING_ID}/items/{MISSING_ID}", json=request), 404, "CART_NOT_FOUND")
    error(api.put(f"/carts/{closed_id}/items/{MISSING_ID}", json=request), 409, "CART_ALREADY_CHECKED_OUT")
    error(api.put(f"/carts/{closed_id}/items/{note_id}", json=request), 409, "CART_ALREADY_CHECKED_OUT")
    error(api.put(f"/carts/{open_id}/items/{MISSING_ID}", json=request), 404, "PRODUCT_NOT_FOUND")
    error(api.put(f"/carts/{closed_id}/items/{MISSING_ID}", json={"quantity": 0}), 422, "VALIDATION_ERROR")


def test_checkout_creates_snapshot_and_closes_cart(api, seeded):
    cart_id = seeded("carts", "SINGLE_CHECKOUT_CART")["id"]
    before = json_response(api.get(f"/carts/{cart_id}"))
    order = checkout(api, cart_id)
    assert order["cartId"] == cart_id
    assert order["customerId"] == before["customerId"]
    assert (order["status"], order["cancelledAt"], order["totalAmount"]) == ("PLACED", None, 130_000)
    assert order["items"] == before["items"]
    assert_utc(order["createdAt"])
    assert_money(order)
    assert json_response(api.get(f"/orders/{order['orderId']}")) == order
    assert json_response(api.get(f"/carts/{cart_id}")) == {**before, "status": "CHECKED_OUT"}
    error(api.post("/orders", json={"cartId": cart_id}), 409, "CART_ALREADY_CHECKED_OUT")


def test_checkout_conflicts_and_missing_ids(api, seeded):
    empty_id = seeded("carts", "EMPTY_CART")["id"]
    error(api.post("/orders", json={"cartId": empty_id}), 409, "CART_EMPTY")
    error(api.post("/orders", json={"cartId": MISSING_ID}), 404, "CART_NOT_FOUND")
    error(api.post("/orders", json={"cartId": BAD_ID}), 422, "VALIDATION_ERROR")
    error(api.post("/orders", json={"cartId": empty_id, "totalAmount": 1}), 422, "VALIDATION_ERROR")


def test_read_seeded_order_and_missing_ids(api, seeded):
    seed = seeded("orders", "SINGLE_READ_ORDER")
    order = json_response(api.get(f"/orders/{seed['id']}"))
    assert order["orderId"] == seed["id"]
    assert (order["status"], order["cancelledAt"], order["totalAmount"]) == ("PLACED", None, 160_000)
    assert [(item["sku"], item["quantity"]) for item in order["items"]] == [("MUG-01", 2)]
    assert_money(order)
    error(api.get(f"/orders/{MISSING_ID}"), 404, "ORDER_NOT_FOUND")
    error(api.get(f"/orders/{BAD_ID}"), 422, "VALIDATION_ERROR")


def test_cancel_persists_time_keeps_snapshot_and_cart_closed(api, seeded):
    order_id = seeded("orders", "SINGLE_CANCEL_ORDER")["id"]
    before = json_response(api.get(f"/orders/{order_id}"))
    assert before["status"] == "PLACED"
    cancelled = json_response(api.post(f"/orders/{order_id}/cancel"))
    time = cancelled["cancelledAt"]
    assert_utc(time)
    assert cancelled == {**before, "status": "CANCELLED", "cancelledAt": time}
    assert cancelled["totalAmount"] == 115_000
    assert json_response(api.get(f"/orders/{order_id}")) == cancelled
    assert json_response(api.get(f"/carts/{cancelled['cartId']}"))["status"] == "CHECKED_OUT"
    error(api.post(f"/orders/{order_id}/cancel"), 409, "ORDER_ALREADY_CANCELLED")
    assert json_response(api.get(f"/orders/{order_id}")) == cancelled


def test_cancel_rejects_missing_and_cancelled_orders(api, seeded):
    order_id = seeded("orders", "ALREADY_CANCELLED_ORDER")["id"]
    error(api.post(f"/orders/{order_id}/cancel"), 409, "ORDER_ALREADY_CANCELLED")
    error(api.post(f"/orders/{MISSING_ID}/cancel"), 404, "ORDER_NOT_FOUND")
    error(api.post(f"/orders/{BAD_ID}/cancel"), 422, "VALIDATION_ERROR")
