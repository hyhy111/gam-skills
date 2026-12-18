import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtemp, readFile, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { setTimeout as sleep } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { download } from '../scripts/release.mjs';

const block = 4 * 1024 * 1024;
const url = 'https://github.com/hyhy111/game-assets-maker/releases/download/v1.0.5/test.dmg';
const cdn = 'https://release-assets.githubusercontent.com/example?temporary=1';

async function fixture(t, size) {
  const dir = await mkdtemp(join(tmpdir(), 'gam ranges-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const data = Buffer.alloc(size);
  for (let start = 0; start < size; start += block) {
    data.fill(start / block + 1, start, Math.min(start + block, size));
  }
  const sha256 = createHash('sha256').update(data).digest('hex');
  return { dir, data, asset: { name: 'test.dmg', url, size, sha256 } };
}

function partial(data, index, truncate = false) {
  const start = index * block;
  const end = Math.min(data.length, start + block) - 1;
  const response = new Response(data.subarray(start, truncate ? end : end + 1), {
    status: 206,
    headers: { 'Content-Range': `bytes ${start}-${end}/${data.length}` },
  });
  Object.defineProperty(response, 'url', { value: cdn });
  return response;
}

test('eight concurrent requests, out-of-order writes and selective retry', async t => {
  const { dir, data, asset } = await fixture(t, block * 10 + 123);
  const calls = Array(11).fill(0);
  let active = 0, peak = 0;
  t.mock.method(globalThis, 'fetch', async (path, {headers}) => {
    const index = Number(headers.Range.match(/^bytes=(\d+)-/)[1]) / block;
    assert.equal(headers.Range, `bytes=${index * block}-${Math.min((index + 1) * block, data.length) - 1}`);
    assert.equal(path, index ? cdn : url);
    calls[index]++;
    peak = Math.max(peak, ++active);
    try {
      await sleep(index === 1 ? 30 : 2);
      if (index === 2 && calls[index] === 1) throw new TypeError('connection reset');
      if (index === 3 && calls[index] === 1) return new Response(null, {status: 503});
      return partial(data, index, index === 4 && calls[index] === 1);
    } finally {
      active--;
    }
  });
  const file = await download(asset, dir);
  assert.equal(peak, 8);
  assert.deepEqual(calls, [1, 1, 2, 2, 2, 1, 1, 1, 1, 1, 1]);
  assert.ok(data.equals(await readFile(file)));
});

test('HTTP 200 instead of a range reuses the full stream exactly once', async t => {
  const { dir, data, asset } = await fixture(t, block + 5);
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response(data));
  assert.ok(data.equals(await readFile(await download(asset, dir))));
  assert.equal(fetch.mock.callCount(), 1);
});

test('expired CDN link is refreshed through the original URL', async t => {
  const { dir, data, asset } = await fixture(t, block + 2);
  const paths = [];
  t.mock.method(globalThis, 'fetch', async path => {
    paths.push(path);
    if (path === cdn) return new Response(null, {status: 403});
    return partial(data, paths.length === 1 ? 0 : 1);
  });
  await download(asset, dir);
  assert.deepEqual(paths, [url, cdn, url]);
});

test('bad content range cancels the other workers before cleanup', async t => {
  const { dir, data, asset } = await fixture(t, block * 2 + 1);
  let cancelled = false;
  t.mock.method(globalThis, 'fetch', async (path, {headers, signal}) => {
    if (path === url) return partial(data, 0);
    if (headers.Range.startsWith('bytes=' + block + '-')) return partial(data, 0);
    return new Promise((resolve, reject) => {
      signal.addEventListener('abort', () => { cancelled = true; reject(signal.reason); });
    });
  });
  await assert.rejects(download(asset, dir), /Content-Range/);
  assert.ok(cancelled);
  assert.deepEqual(await readdir(dir), []);
});

test('wrong hash on assembled parts removes the installer', async t => {
  const { dir, data, asset } = await fixture(t, block + 1);
  t.mock.method(globalThis, 'fetch', async path => partial(data, path === url ? 0 : 1));
  data[block] ^= 1;
  await assert.rejects(download(asset, dir), /SHA-256/);
  assert.deepEqual(await readdir(dir), []);
});

test('CLI entry works without import.meta.main', () => {
  const script = fileURLToPath(new URL('../scripts/install.mjs', import.meta.url));
  assert.match(execFileSync(process.execPath, [script, '--help'], {encoding:'utf8'}), /install.*update/);
});
