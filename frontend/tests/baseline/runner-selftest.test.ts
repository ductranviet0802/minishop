// Baseline check: proves the protected runner really detects failures, so a regression
// "PASS" can only come from passing tests (never from a runner that ignores errors).
import assert from 'node:assert/strict';
import { runTests } from '../run.mjs';

export default [
  {
    name: 'a passing test is reported as passed',
    async fn() {
      const result = await runTests([{ name: 'ok', fn() {} }]);
      assert.deepEqual(result, { passed: ['ok'], failed: [] });
    },
  },
  {
    name: 'thrown errors, rejections and timeouts are reported as failed',
    async fn() {
      const result = await runTests([
        { name: 'throws', fn() { throw new Error('boom'); } },
        { name: 'rejects', fn: () => Promise.reject(new Error('nope')) },
        { name: 'hangs', fn: () => new Promise(() => {}) },
        { name: 'ok', fn() {} },
      ], 50);
      assert.deepEqual(result.passed, ['ok']);
      assert.deepEqual(result.failed.map((item: { name: string }) => item.name), ['throws', 'rejects', 'hangs']);
      assert.match(result.failed[2].message, /timed out after 50ms/);
    },
  },
];
