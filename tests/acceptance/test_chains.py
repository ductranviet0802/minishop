from tests.acceptance.helpers import (
    assert_money,
    assert_utc,
    checkout,
    created,
    json_response,
    unique_email,
)


def test_chain_a_find_and_add_to_cart(api, seeded):
    cart_id = seeded("carts", "CHAIN_A_CART")["id"]
    products = json_response(api.get("/products", params={"sku": "MUG-01"}))
    assert products["total"] == 1
    product = json_response(api.get(f"/products/{products['items'][0]['productId']}"))
    updated = json_response(
        api.put(f"/carts/{cart_id}/items/{product['productId']}", json={"quantity": 2})
    )
    cart = json_response(api.get(f"/carts/{updated['cartId']}"))

    assert cart == updated
    assert (cart["status"], cart["totalAmount"]) == ("OPEN", 160_000)
    assert [(line["productId"], line["sku"], line["quantity"]) for line in cart["items"]] == [
        (product["productId"], "MUG-01", 2)
    ]
    assert_money(cart)


def test_chain_b_order_for_new_customer(api, seeded):
    response = api.post("/customers", json={"name": "Minh Le", "email": unique_email()})
    customer = created(api, response, "customers", "customerId")
    response = api.post("/carts", json={"customerId": customer["customerId"]})
    cart = created(api, response, "carts", "cartId")
    note_id = seeded("products", "NOTE")["id"]
    updated = json_response(api.put(f"/carts/{cart['cartId']}/items/{note_id}", json={"quantity": 3}))
    order = checkout(api, updated["cartId"])

    assert (order["status"], order["totalAmount"]) == ("PLACED", 135_000)
    assert order["customerId"] == customer["customerId"]
    assert order["cartId"] == cart["cartId"]
    assert order["items"] == updated["items"]
    assert_money(order)


def test_chain_c_cancel_and_read_back(api, seeded):
    cart_id = seeded("carts", "CHAIN_C_CART")["id"]
    cart = json_response(api.get(f"/carts/{cart_id}"))
    order = checkout(api, cart["cartId"])
    cancelled = json_response(api.post(f"/orders/{order['orderId']}/cancel"))
    read_back = json_response(api.get(f"/orders/{cancelled['orderId']}"))

    assert {(item["sku"], item["quantity"]) for item in cart["items"]} == {("MUG-01", 1), ("NOTE-01", 2)}
    assert read_back == cancelled
    assert (read_back["status"], read_back["totalAmount"]) == ("CANCELLED", 170_000)
    assert read_back["items"] == order["items"] == cart["items"]
    assert_utc(read_back["cancelledAt"])
    assert_money(read_back)
