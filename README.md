# Mini Shop API Lab

Mini Shop is a FastAPI and PostgreSQL lab for practicing HTTP requests, validation, and resource state changes. Swagger UI serves the OpenAPI contract and its browser assets from the same API origin. All amounts are integers in Vietnamese đồng (VND).

## Run locally

Install Docker with Compose v2 and Python 3. Then run these commands from the project directory. Use `python` if that is the Python command on your system.

```sh
python3 scripts/init_env.py --project minishop --port 8000
docker compose up -d --build --wait --wait-timeout 120
docker compose ps
curl --fail --silent --show-error http://127.0.0.1:8000/health/ready
```

Open <http://localhost:8000/docs> and select **Try it out** on an operation. The raw contract is at <http://localhost:8000/openapi.json>. All exercise paths start with `/api/v1`. The API binds to host loopback and PostgreSQL connects through the Compose network. See the [VPS runbook](docs/vps.md) for access, upgrades, backups, and resets.

Use the [Vietnamese software requirements specification](docs/srs-minishop.md) for acceptance criteria, ISTQB test design examples, and requirements-to-test traceability.

## Deploy to Vercel

See the [Vercel runbook](docs/vercel.md) to prepare a hosted PostgreSQL database and deploy a preview with Swagger UI.

## Standalone exercises

The [lab-v1 manifest](app/fixtures/lab-v1.json) assigns fixed UUIDs to the aliases below. Copy the matching row's `id` into the request. Swagger fills these IDs through the example selector. Use a fresh email each time you practice creating a customer.

| Request | Input | Expected result |
| --- | --- | --- |
| `GET /products` | SKU `MUG-01` | 200 with one product priced 80,000 VND. Omit the filter for BAG-01, MUG-01, NOTE-01, and PEN-01 in that order. |
| `GET /products/{productId}` | NOTE | 200 with NOTE-01 at 45,000 VND. |
| `POST /customers` | `{"name":"Minh Le","email":"minh.single@example.com"}` | 201 and a `Location` pointing to the customer. Try `LINH.SEED@example.com` for 409 `EMAIL_ALREADY_EXISTS`. |
| `GET /customers/{customerId}` | LINH | 200 with Linh Nguyen and `linh.seed@example.com`. |
| `POST /carts` | `{"customerId":"<AN id>"}` | 201 with an OPEN cart, no items, and zero total. |
| `GET /carts/{cartId}` | SINGLE_GET_CART | 200 with two BAG items in one line and a 240,000 VND total. |
| `PUT /carts/{cartId}/items/{productId}` | SINGLE_PUT_CART, NOTE, `{"quantity":3}` | 200 with one line, quantity 3, and 135,000 VND. Repeat to verify the same result. |
| `DELETE /carts/{cartId}/items/{productId}` | CHAIN_C_CART, NOTE | 200 with 1 MUG and 80,000 VND. Repeat for 404 `CART_ITEM_NOT_FOUND`. Reset before chain C. |
| `POST /orders` | `{"cartId":"<SINGLE_CHECKOUT_CART id>"}` | 201 with a PLACED order, 1 MUG, 2 PEN, and 130,000 VND. EMPTY_CART gives 409 `CART_EMPTY`. |
| `GET /orders/{orderId}` | SINGLE_READ_ORDER | 200 with a PLACED order, 2 MUG, 160,000 VND, and `cancelledAt: null`. |
| `POST /orders/{orderId}/cancel` | SINGLE_CANCEL_ORDER | 200 with a CANCELLED order, `cancelledAt`, and its original 115,000 VND total. ALREADY_CANCELLED_ORDER gives 409 `ORDER_ALREADY_CANCELLED`. |

Use `00000000-0000-4000-8000-000000009999` to exercise 404 responses and `not-a-uuid` to exercise 422 responses. Validation errors include field locations in `error.details`. Checkout and cancellation each succeed once per resource. Use a fresh lab or ask the instructor to reset the lab before repeating them against seeded resources.

## Four-request chains

### A. Find a product and add it to a cart

1. Call `GET /products?sku=MUG-01` and copy `items[0].productId`.
2. Call `GET /products/{productId}` with that ID and copy `productId` from the product.
3. Call `PUT /carts/{cartId}/items/{productId}` with CHAIN_A_CART, that product ID, and `{"quantity":2}`. Copy `cartId` from the response.
4. Call `GET /carts/{cartId}` with that ID. Expect 2 MUG and 160,000 VND.

### B. Place an order for a new customer

1. Call `POST /customers` with a name and fresh email. Copy `customerId`.
2. Call `POST /carts` with that `customerId` in the body. Copy `cartId`.
3. Call `PUT /carts/{cartId}/items/{productId}` with that cart ID, NOTE, and `{"quantity":3}`. Copy `cartId` from the response.
4. Call `POST /orders` with that `cartId` in the body. Expect a PLACED order, the same customer and cart IDs, and 135,000 VND.

### C. Cancel an order and read it back

1. Call `GET /carts/{cartId}` with CHAIN_C_CART. Verify 1 MUG, 2 NOTE, and 170,000 VND. Copy `cartId`.
2. Call `POST /orders` with that `cartId` in the body. Copy `orderId`.
3. Call `POST /orders/{orderId}/cancel` with that ID. Copy `orderId` from the response.
4. Call `GET /orders/{orderId}` with that ID. Expect CANCELLED, a non-null `cancelledAt`, the original lines, and 170,000 VND.

## Run every test

```sh
python3 scripts/test.py
```

The runner builds the test image, runs unit and contract tests, starts an isolated Compose stack, and runs PostgreSQL integration, HTTP acceptance, and browser tests. It saves JUnit results and the live OpenAPI contract to `artifacts/minishop-test/`. The same entry point runs in GitHub Actions. To export a running stack's contract independently, run `curl --fail http://127.0.0.1:8000/openapi.json -o openapi.json`.
