# MiniShop frontend — protected contract for WI-01 + WI-02

This file and everything under `frontend/tests/` are written by a human reviewer and are
**not editable** by the implementation. The tests are the executable specification.

Source: released implementation plan v2 (REQ-01, REQ-02, REQ-10; WI-01, WI-02) and
the local planning bundle (`api-contract-v1.0.json`, OpenAPI 3.1, condensed below; kept
outside the repository, so it is not available in a clone).

## Runtime rules

- TypeScript executed directly by Node.js 24 type stripping. No build step, no dependencies.
- Use only erasable TypeScript syntax: no `enum`, no `namespace`, no parameter properties,
  no `import =`. Use `type`/`interface`, string-literal unions and `as const` objects.
- ES modules. Relative imports between source files must include the `.ts` extension,
  e.g. `import type { Product } from '../domain/models.ts'`.
- No `console.*` calls in `frontend/src/` (requests and bodies must never be logged).

## Files to implement

| File | Purpose |
|---|---|
| `frontend/package.json` | `{"name":"minishop-frontend","private":true,"type":"module"}` plus a `test` script `node tests/run.mjs regression` |
| `frontend/tsconfig.json` | Documents the setup: `strict`, `noEmit`, `allowImportingTsExtensions`, `erasableSyntaxOnly`, `module`/`moduleResolution` `nodenext` |
| `frontend/src/domain/models.ts` | Types for every operation input and output below (camelCase, VND integers, statuses) |
| `frontend/src/domain/errors.ts` | Types for the error envelope: `ApiErrorBody`, `ApiErrorDetail`, `ApiErrorKind` |
| `frontend/src/api/httpClient.ts` | Shared request function used by every operation |
| `frontend/src/api/minishopApi.ts` | `createMinishopApi(options)` |
| `frontend/src/api/operationErrors.ts` | `class ApiError extends Error` and `describeApiError(error)` |

## Public API (exact)

```ts
createMinishopApi({ fetch, baseUrl = '' }: { fetch: typeof globalThis.fetch; baseUrl?: string })
```

Returns an object with **exactly** these 10 functions and nothing else. Every function accepts a
last optional `options?: { signal?: AbortSignal }`, and the signal is passed to `fetch` unchanged.

| Function | Request |
|---|---|
| `listProducts(query?: { sku?: string }, options?)` | `GET /api/v1/products` (`?sku=<encoded>` only when `sku` is given) |
| `getProduct(productId, options?)` | `GET /api/v1/products/{productId}` |
| `createCustomer({ name, email }, options?)` | `POST /api/v1/customers` body `{"name","email"}` |
| `getCustomer(customerId, options?)` | `GET /api/v1/customers/{customerId}` |
| `createCart({ customerId }, options?)` | `POST /api/v1/carts` body `{"customerId"}` |
| `getCart(cartId, options?)` | `GET /api/v1/carts/{cartId}` |
| `setCartItem(cartId, productId, { quantity }, options?)` | `PUT /api/v1/carts/{cartId}/items/{productId}` body `{"quantity"}` |
| `createOrder({ cartId }, options?)` | `POST /api/v1/orders` body `{"cartId"}` |
| `getOrder(orderId, options?)` | `GET /api/v1/orders/{orderId}` |
| `cancelOrder(orderId, options?)` | `POST /api/v1/orders/{orderId}/cancel` (no body) |

- URL = `baseUrl + path`. Path parameters are encoded with `encodeURIComponent`.
- `fetch(url: string, init)` where `init.method` is uppercase, `init.headers` has
  `Accept: application/json`, and requests with a body also have `Content-Type: application/json`.
  Requests without a body have no `body` property set (or `undefined`).
- Bodies contain **only** the documented fields; unknown properties on the input are dropped.
  The client never generates IDs or timestamps.
- `quantity` must be an integer from 1 to 99. Otherwise the call rejects with a `RangeError`
  and `fetch` is not called.
- A 2xx response resolves with the parsed JSON body unchanged.

## Errors

`ApiError` fields: `status: number`, `kind: ApiErrorKind`, `code: string`, `message: string`,
`details: { location: (string|number)[]; message: string }[]`, `requestId?: string`.

| Situation | Result |
|---|---|
| 404 / 409 / 422 with envelope `{"error":{"code","message","details"}}` | `ApiError`, kind `not_found` / `conflict` / `validation`, fields copied from the envelope |
| Any other non-2xx with an envelope | kind `unexpected`, fields copied from the envelope |
| Non-2xx without a valid envelope (e.g. HTML) | kind `unexpected`, code `HTTP_ERROR`, message `Request failed with status <status>`, details `[]` |
| `fetch` rejects with an `AbortError` | the same error is rethrown unchanged |
| `fetch` rejects otherwise | `ApiError` status `0`, kind `network`, code `NETWORK_ERROR`, details `[]` |

`requestId` is the response `X-Request-ID` header when present (the backend generates it).

`describeApiError(error: ApiError): string` returns a user-facing message:
- `not_found`, `conflict`, `validation`: includes the server `message`; for `validation`
  also each detail `message`.
- `unexpected`, `network`: a safe generic sentence that does **not** include the server message,
  plus `Reference: <requestId>` when a request ID is known.

## Response shapes (from the OpenAPI contract)

- `Product { productId, sku, name, unitPrice: int, currency }`; `ProductList { items: Product[], total: int }`
- `Customer { customerId, name, email, createdAt }`; `CreateCustomer { name (≤100), email (≤254) }`
- `CartItem { productId, sku, name, quantity (1–99), unitPrice, lineTotal }`
- `Cart { cartId, customerId, status: 'OPEN'|'CHECKED_OUT', items: CartItem[], totalAmount, currency, createdAt }`
- `Order { orderId, cartId, customerId, status: 'PLACED'|'CANCELLED', items: OrderItem[], totalAmount, currency, createdAt, cancelledAt: string|null }`
- Amounts are integers in VND and are authoritative from the server.
