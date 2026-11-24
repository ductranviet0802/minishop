from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx

from tests.acceptance.helpers import (
    assert_money,
    assert_utc,
    checkout,
    json_response,
    new_cart,
    unique_email,
)
from tests.support import error


def race(api, left, right):
    barrier = Barrier(2, timeout=10)

    def send(request):
        method, path, options = request
        with httpx.Client(base_url=api.base_url, timeout=10, trust_env=False) as client:
            barrier.wait()
            return client.request(method, path, **options)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(send, request) for request in (left, right)]
        return [future.result(timeout=20) for future in futures]


def test_duplicate_email_creates_exactly_one_customer(api):
    email = unique_email()
    request = ("POST", "/customers", {"json": {"name": "Minh Le", "email": email}})
    uppercase = ("POST", "/customers", {"json": {"name": "An Tran", "email": email.upper()}})
    success, conflict = sorted(race(api, request, uppercase), key=lambda response: response.status_code)
    customer = json_response(success, 201)
    assert customer["email"] == email
    error(conflict, 409, "EMAIL_ALREADY_EXISTS")
    assert json_response(api.get(f"/customers/{customer['customerId']}")) == customer


def test_parallel_checkouts_only_place_one_order(api, seeded):
    cart = new_cart(api, seeded("customers", "AN")["id"], seeded("products", "PEN")["id"], 4)
    request = ("POST", "/orders", {"json": {"cartId": cart["cartId"]}})
    success, conflict = sorted(race(api, request, request), key=lambda response: response.status_code)
    order = json_response(success, 201)
    error(conflict, 409, "CART_ALREADY_CHECKED_OUT")
    assert order["items"] == cart["items"]
    assert order["totalAmount"] == 100_000
    assert json_response(api.get(f"/orders/{order['orderId']}")) == order
    assert json_response(api.get(f"/carts/{cart['cartId']}"))["status"] == "CHECKED_OUT"


def test_parallel_cancel_sets_one_timestamp(api, seeded):
    cart = new_cart(api, seeded("customers", "LINH")["id"], seeded("products", "NOTE")["id"])
    order = checkout(api, cart["cartId"])
    request = ("POST", f"/orders/{order['orderId']}/cancel", {})
    success, conflict = sorted(race(api, request, request), key=lambda response: response.status_code)
    cancelled = json_response(success)
    error(conflict, 409, "ORDER_ALREADY_CANCELLED")
    assert_utc(cancelled["cancelledAt"])
    assert cancelled == {**order, "status": "CANCELLED", "cancelledAt": cancelled["cancelledAt"]}
    assert json_response(api.get(f"/orders/{order['orderId']}")) == cancelled


def test_put_racing_checkout_persists_consistent_snapshot(api, seeded):
    product = seeded("products", "MUG")
    cart = new_cart(api, seeded("customers", "LINH")["id"], product["id"])
    cart_id = cart["cartId"]
    put_request = ("PUT", f"/carts/{cart_id}/items/{product['id']}", {"json": {"quantity": 3}})
    checkout_request = ("POST", "/orders", {"json": {"cartId": cart_id}})
    put, placement = race(api, put_request, checkout_request)
    order = json_response(placement, 201)
    if put.status_code == 200:
        update = put.json()
        assert update["status"] == "OPEN"
        assert update["items"] == order["items"]
        expected_quantity = 3
    else:
        error(put, 409, "CART_ALREADY_CHECKED_OUT")
        expected_quantity = 1

    final_cart = json_response(api.get(f"/carts/{cart_id}"))
    assert final_cart["status"] == "CHECKED_OUT"
    assert final_cart["items"] == order["items"]
    assert len(order["items"]) == 1
    assert order["items"][0]["quantity"] == expected_quantity
    assert_money(order)
    assert final_cart["totalAmount"] == order["totalAmount"]
