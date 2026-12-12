// Protected test runner for the MiniShop frontend (written by the reviewer, not the implementation).
//
// The harness execution profile compares stdout exactly, so this runner prints a fixed result:
//   node tests/run.mjs baseline    -> "PASS\n" when the runner self-test passes
//   node tests/run.mjs regression  -> "PASS\n" when every WI test passes, otherwise "FAIL\n" + names
//   node tests/run.mjs build       -> imports every frontend/src/**/*.ts module; exit 1 on failure
// Test modes always exit 0 so a failing assertion is reported as a stdout mismatch
// (ASSERTION_FAILED), not as a crashed command.
import { readdir } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const SUITES = {
  baseline: ['baseline/runner-selftest.test.ts'],
  regression: ['wi-02/api-client.test.ts'],
};
const DEFAULT_TEST_TIMEOUT_MS = 5_000;

/** Runs `{ name, fn }` tests sequentially; a test fails if it throws, rejects or times out. */
export async function runTests(tests, timeoutMs = DEFAULT_TEST_TIMEOUT_MS) {
  const passed = [];
  const failed = [];
  for (const { name, fn } of tests) {
    let timer;
    const timeout = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(`timed out after ${timeoutMs}ms`)), timeoutMs);
    });
    try {
      await Promise.race([Promise.resolve().then(fn), timeout]);
      passed.push(name);
    } catch (error) {
      failed.push({ name, message: oneLine(error) });
    } finally {
      clearTimeout(timer);
    }
  }
  return { passed, failed };
}

function oneLine(error) {
  const text = error instanceof Error ? `${error.name}: ${error.message}` : String(error);
  return text.replace(/\s+/g, ' ').slice(0, 300);
}

async function loadSuite(files) {
  const tests = [];
  for (const file of files) {
    try {
      const module = await import(pathToFileURL(join(here, file)).href);
      tests.push(...module.default);
    } catch (error) {
      tests.push({ name: `load ${file}`, fn: () => { throw error; } });
    }
  }
  return tests;
}

async function sourceFiles(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const nested = await Promise.all(entries.map(entry => {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) return sourceFiles(path);
    return entry.isFile() && entry.name.endsWith('.ts') ? [path] : [];
  }));
  return nested.flat();
}

async function build() {
  const files = await sourceFiles(join(here, '..', 'src'));
  if (files.length === 0) throw new Error('no frontend/src/**/*.ts files');
  for (const file of files.sort()) await import(pathToFileURL(file).href);
}

async function main(mode) {
  if (mode === 'build') {
    await build();
    return;
  }
  const files = SUITES[mode];
  if (!files) {
    process.stdout.write(`FAIL\nunknown mode ${mode}\n`);
    return;
  }
  const { failed } = await runTests(await loadSuite(files));
  if (failed.length === 0) process.stdout.write('PASS\n');
  else process.stdout.write(`FAIL\n${failed.map(item => `- ${item.name}: ${item.message}`).join('\n')}\n`);
}

if (import.meta.main) {
  main(process.argv[2]).catch(error => {
    process.stderr.write(`${oneLine(error)}\n`);
    process.exitCode = 1;
  });
}
