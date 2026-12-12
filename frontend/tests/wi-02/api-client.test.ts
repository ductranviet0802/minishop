// Protected regression for WI-01 + WI-02 (REQ-01, REQ-10): the typed MiniShop API client.
// Written by the reviewer before implementation; see frontend/CONTRACT.md.
import assert from 'node:assert/strict';
import { createMinishopApi } from '../../src/api/minishopApi.ts';
import { ApiError, describeApiError } from '../../src/api/operationErrors.ts';

type Call = { url: string; init: RequestInit };
type Reply = { status: number; body?: unknown; text?: string; headers?: Record<string, string> };

/** A fetch double that records every call and answers with the queued replies in order. */
function fakeFetch(...replies: Reply[]) {
  const calls: Call[] = [];
  const fetch = async (url: string, init: RequestInit = {}) => {
    calls.push({ url, init });
    const reply = replies.shift() ?? { status: 200, body: {} };
    const payload = reply.text ?? JSON.stringify(reply.body ?? {});
    const contentType = reply.text === undefined ? 'application/json' : 'text/html';
    return new Response(payload, { status: reply.status, headers: { 'content-type': contentType, ...reply.headers } });
  };
  return { calls, fetch: fetch as unknown as typeof globalThis.fetch };
}

const OPERATIONS = ['cancelOrder', 'createCart', 'createCustomer', 'createOrder', 'getCart',
  'getCustomer', 'getOrder', 'getProduct', 'listProducts', 'setCartItem'];

const product = { productId: 'p-1', sku: 'MUG-01', name: 'Mug', unitPrice: 80000, currency: 'VND' };
const cart = { cartId: 'c-1', customerId: 'u-1', status: 'OPEN', items: [], totalAmount: 0, currency: 'VND', createdAt: '2026-01-01T00:00:00Z' };
const order = { orderId: 'o-1', cartId: 'c-1', customerId: 'u-1', status: 'PLACED', items: [], totalAmount: 0, currency: 'VND', createdAt: '2026-01-01T00:00:00Z', cancelledAt: null };
const customer = { customerId: 'u-1', name: 'An', email: 'an@example.com', createdAt: '2026-01-01T00:00:00Z' };

type Case = { name: string; call: (api: any) => Promise<unknown>; method: string; url: string; body?: unknown; status: number; response: unknown };

const CASES: Case[] = [
  { name: 'FR-01 listProducts', call: api => api.listProducts(), method: 'GET', url: '/api/v1/products', status: 200, response: { items: [product], total: 1 } },
  { name: 'FR-01 listProducts with sku', call: api => api.listProducts({ sku: 'MUG-01' }), method: 'GET', url: '/api/v1/products?sku=MUG-01', status: 200, response: { items: [product], total: 1 } },
  { name: 'FR-02 getProduct', call: api => api.getProduct('p-1'), method: 'GET', url: '/api/v1/products/p-1', status: 200, response: product },
  { name: 'FR-03 createCustomer', call: api => api.createCustomer({ name: 'An', email: 'an@example.com' }), method: 'POST', url: '/api/v1/customers', body: { name: 'An', email: 'an@example.com' }, status: 201, response: customer },
  { name: 'FR-04 getCustomer', call: api => api.getCustomer('u-1'), method: 'GET', url: '/api/v1/customers/u-1', status: 200, response: customer },
  { name: 'FR-05 createCart', call: api => api.createCart({ customerId: 'u-1' }), method: 'POST', url: '/api/v1/carts', body: { customerId: 'u-1' }, status: 201, response: cart },
  { name: 'FR-06 getCart', call: api => api.getCart('c-1'), method: 'GET', url: '/api/v1/carts/c-1', status: 200, response: cart },
  { name: 'FR-07 setCartItem', call: api => api.setCartItem('c-1', 'p-1', { quantity: 2 }), method: 'PUT', url: '/api/v1/carts/c-1/items/p-1', body: { quantity: 2 }, status: 200, response: cart },
  { name: 'FR-08 createOrder', call: api => api.createOrder({ cartId: 'c-1' }), method: 'POST', url: '/api/v1/orders', body: { cartId: 'c-1' }, status: 201, response: order },
  { name: 'FR-09 getOrder', call: api => api.getOrder('o-1'), method: 'GET', url: '/api/v1/orders/o-1', status: 200, response: order },
  { name: 'FR-10 cancelOrder', call: api => api.cancelOrder('o-1'), method: 'POST', url: '/api/v1/orders/o-1/cancel', status: 200, response: { ...order, status: 'CANCELLED', cancelledAt: '2026-01-02T00:00:00Z' } },
];

function contractTest(item: Case) {
  return {
    name: `${item.name}: method, path, body, headers and response`,
    async fn() {
      const { calls, fetch } = fakeFetch({ status: item.status, body: item.response });
      const result = await item.call(createMinishopApi({ fetch }));
      assert.deepEqual(result, item.response);
      assert.equal(calls.length, 1);
      const [{ url, init }] = calls;
      assert.equal(url, item.url);
      assert.equal(init.method, item.method);
      const headers = new Headers(init.headers);
      assert.equal(headers.get('accept'), 'application/json');
      if (item.body === undefined) {
        assert.equal(init.body, undefined);
      } else {
        assert.equal(headers.get('content-type'), 'application/json');
        assert.deepEqual(JSON.parse(String(init.body)), item.body);
      }
    },
  };
}

async function rejection(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new assert.AssertionError({ message: 'expected the call to reject' });
}

const envelope = (code: string, message: string, details: unknown[] = []) => ({ error: { code, message, details } });

export default [
  {
    name: 'REQ-01 the client exposes exactly the 10 documented operations',
    fn() {
      const api = createMinishopApi({ fetch: fakeFetch().fetch });
      assert.deepEqual(Object.keys(api).sort(), OPERATIONS);
      for (const name of OPERATIONS) assert.equal(typeof api[name as keyof typeof api], 'function', name);
    },
  },
  ...CASES.map(contractTest),
  {
    name: 'baseUrl is prefixed and path/query parameters are URI-encoded',
    async fn() {
      const { calls, fetch } = fakeFetch({ status: 200, body: product }, { status: 200, body: { items: [], total: 0 } });
      const api = createMinishopApi({ fetch, baseUrl: 'https://shop.test' });
      await api.getProduct('a b/c?d');
      await api.listProducts({ sku: 'A&B C' });
      assert.equal(calls[0].url, 'https://shop.test/api/v1/products/a%20b%2Fc%3Fd');
      assert.equal(calls[1].url, 'https://shop.test/api/v1/products?sku=A%26B%20C');
    },
  },
  {
    name: 'request bodies drop undocumented fields and never invent IDs or timestamps',
    async fn() {
      const { calls, fetch } = fakeFetch({ status: 201, body: customer }, { status: 201, body: cart }, { status: 201, body: order }, { status: 200, body: cart });
      const api = createMinishopApi({ fetch });
      await api.createCustomer({ name: 'An', email: 'an@example.com', customerId: 'x', createdAt: 'y' } as never);
      await api.createCart({ customerId: 'u-1', status: 'OPEN' } as never);
      await api.createOrder({ cartId: 'c-1', totalAmount: 1 } as never);
      await api.setCartItem('c-1', 'p-1', { quantity: 3, unitPrice: 1 } as never);
      assert.deepEqual(calls.map(call => JSON.parse(String(call.init.body))), [
        { name: 'An', email: 'an@example.com' }, { customerId: 'u-1' }, { cartId: 'c-1' }, { quantity: 3 },
      ]);
    },
  },
  {
    name: 'setCartItem accepts quantity 1 and 99 and rejects invalid quantities before any request',
    async fn() {
      const { calls, fetch } = fakeFetch({ status: 200, body: cart }, { status: 200, body: cart });
      const api = createMinishopApi({ fetch });
      await api.setCartItem('c-1', 'p-1', { quantity: 1 });
      await api.setCartItem('c-1', 'p-1', { quantity: 99 });
      for (const quantity of [0, 100, 1.5, -1, Number.NaN, '2']) {
        const error = await rejection(api.setCartItem('c-1', 'p-1', { quantity } as never));
        assert.ok(error instanceof RangeError, `quantity ${String(quantity)} must reject with RangeError`);
      }
      assert.equal(calls.length, 2);
    },
  },
  {
    name: 'REQ-10 404, 409 and 422 envelopes map to typed ApiError with X-Request-ID',
    async fn() {
      const details = [{ location: ['body', 'quantity'], message: 'must be at most 99' }];
      const { fetch } = fakeFetch(
        { status: 404, body: envelope('PRODUCT_NOT_FOUND', 'Product not found'), headers: { 'x-request-id': 'req-404' } },
        { status: 409, body: envelope('CART_NOT_OPEN', 'Cart is not open') },
        { status: 422, body: envelope('VALIDATION_ERROR', 'Request validation failed', details) },
      );
      const api = createMinishopApi({ fetch });
      const notFound = await rejection(api.getProduct('missing'));
      const conflict = await rejection(api.createOrder({ cartId: 'c-1' }));
      const invalid = await rejection(api.getCart('c-1'));
      assert.ok(notFound instanceof ApiError && conflict instanceof ApiError && invalid instanceof ApiError);
      assert.deepEqual({ status: notFound.status, kind: notFound.kind, code: notFound.code, message: notFound.message, details: notFound.details, requestId: notFound.requestId },
        { status: 404, kind: 'not_found', code: 'PRODUCT_NOT_FOUND', message: 'Product not found', details: [], requestId: 'req-404' });
      assert.deepEqual([conflict.status, conflict.kind, conflict.code], [409, 'conflict', 'CART_NOT_OPEN']);
      assert.deepEqual([invalid.status, invalid.kind, invalid.code, invalid.details], [422, 'validation', 'VALIDATION_ERROR', details]);
      assert.equal(conflict.requestId, undefined);
    },
  },
  {
    name: 'REQ-10 unexpected and non-JSON failures become safe generic ApiErrors',
    async fn() {
      const { fetch } = fakeFetch(
        { status: 500, body: envelope('INTERNAL_ERROR', 'stack trace: secret table users'), headers: { 'x-request-id': 'req-500' } },
        { status: 502, text: '<html><body>Bad gateway at 10.0.0.7</body></html>' },
      );
      const api = createMinishopApi({ fetch });
      const server = await rejection(api.getOrder('o-1'));
      const gateway = await rejection(api.getOrder('o-1'));
      assert.ok(server instanceof ApiError && gateway instanceof ApiError);
      assert.deepEqual([server.status, server.kind, server.code, server.requestId], [500, 'unexpected', 'INTERNAL_ERROR', 'req-500']);
      assert.deepEqual({ status: gateway.status, kind: gateway.kind, code: gateway.code, message: gateway.message, details: gateway.details },
        { status: 502, kind: 'unexpected', code: 'HTTP_ERROR', message: 'Request failed with status 502', details: [] });
    },
  },
  {
    name: 'network failures map to kind network and aborts are rethrown unchanged',
    async fn() {
      const network = await rejection(createMinishopApi({ fetch: (async () => { throw new TypeError('fetch failed'); }) as never }).getCart('c-1'));
      assert.ok(network instanceof ApiError);
      assert.deepEqual([network.status, network.kind, network.code, network.details], [0, 'network', 'NETWORK_ERROR', []]);

      const controller = new AbortController();
      const abortError = new DOMException('The operation was aborted.', 'AbortError');
      let seenSignal: AbortSignal | null | undefined;
      const aborting = (async (_url: string, init: RequestInit) => { seenSignal = init.signal; throw abortError; }) as never;
      const aborted = await rejection(createMinishopApi({ fetch: aborting }).getProduct('p-1', { signal: controller.signal }));
      assert.equal(seenSignal, controller.signal);
      assert.equal(aborted, abortError);
    },
  },
  {
    name: 'every operation forwards the caller AbortSignal to fetch',
    async fn() {
      const { calls, fetch } = fakeFetch(...CASES.map(item => ({ status: item.status, body: item.response })));
      const api = createMinishopApi({ fetch });
      const signal = new AbortController().signal;
      const withSignal: ((a: any) => Promise<unknown>)[] = [
        a => a.listProducts({}, { signal }), a => a.getProduct('p-1', { signal }), a => a.createCustomer({ name: 'An', email: 'an@example.com' }, { signal }),
        a => a.getCustomer('u-1', { signal }), a => a.createCart({ customerId: 'u-1' }, { signal }), a => a.getCart('c-1', { signal }),
        a => a.setCartItem('c-1', 'p-1', { quantity: 1 }, { signal }), a => a.createOrder({ cartId: 'c-1' }, { signal }),
        a => a.getOrder('o-1', { signal }), a => a.cancelOrder('o-1', { signal }),
      ];
      for (const call of withSignal) await call(api);
      assert.equal(calls.length, 10);
      for (const call of calls) assert.equal(call.init.signal, signal, call.url);
    },
  },
  {
    name: 'describeApiError shows actionable server messages but hides unexpected details',
    fn() {
      const make = (status: number, kind: string, message: string, details: unknown[] = [], requestId?: string) => {
        const error = Object.create(ApiError.prototype);
        return Object.assign(error, { status, kind, code: 'X', message, details, requestId });
      };
      assert.match(describeApiError(make(404, 'not_found', 'Product not found')), /Product not found/);
      assert.match(describeApiError(make(409, 'conflict', 'Cart is not open')), /Cart is not open/);
      const validation = describeApiError(make(422, 'validation', 'Request validation failed', [{ location: ['body', 'quantity'], message: 'must be at most 99' }]));
      assert.match(validation, /Request validation failed/);
      assert.match(validation, /must be at most 99/);
      const unexpected = describeApiError(make(500, 'unexpected', 'stack trace: secret table users', [], 'req-500'));
      assert.doesNotMatch(unexpected, /secret table/);
      assert.match(unexpected, /Reference: req-500/);
      const network = describeApiError(make(0, 'network', 'fetch failed'));
      assert.doesNotMatch(network, /Reference:/);
      assert.ok(network.length > 0);
    },
  },
  {
    name: 'the client never logs requests, bodies or errors',
    async fn() {
      const methods = ['log', 'info', 'debug', 'warn', 'error', 'trace'] as const;
      const original = methods.map(method => console[method]);
      const used: string[] = [];
      methods.forEach(method => { console[method] = (() => { used.push(method); }) as never; });
      try {
        const { fetch } = fakeFetch({ status: 201, body: customer }, { status: 422, body: envelope('VALIDATION_ERROR', 'bad', []) }, { status: 500, text: 'oops' });
        const api = createMinishopApi({ fetch });
        await api.createCustomer({ name: 'An', email: 'an@example.com' });
        await rejection(api.createCustomer({ name: 'An', email: 'an@example.com' }));
        await rejection(api.getCart('c-1'));
      } finally {
        methods.forEach((method, index) => { console[method] = original[index] as never; });
      }
      assert.deepEqual(used, []);
    },
  },
];
