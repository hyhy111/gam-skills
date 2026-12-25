import assert from 'node:assert/strict';
import test from 'node:test';
import { prepareCuda } from '../scripts/cuda.mjs';
import { execute } from '../scripts/install.mjs';
import { cudaSource, model } from '../scripts/platform.mjs';

const cli = 'D:\\测试 目录\\gam-agent.exe';
const offline = { ok: false, operation: 'model.status', error: { code: 'UI_NOT_RUNNING' } };
function status(weights, runtime = 'needs_download', state = 'compatible', code) {
  return { ok: true, data: {
    platform: 'win32', device: { state },
    model: { model: 'birefnet-lite-onnx', phase: weights, error: { code } },
    cuda: { phase: runtime, gpu_ready: runtime === 'ready', error: { code } },
    ready: weights === 'ready' && runtime === 'ready' && state === 'compatible',
  } };
}

function fixture(receipts, source = 'huawei') {
  const calls = [];
  return {
    calls,
    platformFor: () => 'win32',
    status: () => ({ cli, version: '1.0.7' }),
    verify: () => calls.push('verify'),
    launch: () => calls.push('launch'),
    cudaSource: () => source,
    model: (file, action, selected) => {
      assert.equal(file, cli);
      calls.push([action, selected].filter(Boolean).join(' '));
      return receipts.shift();
    },
  };
}

test('use Windows home region and default to official when unknown', () => {
  assert.equal(cudaSource(() => 'True'), 'huawei');
  assert.equal(cudaSource(() => 'False'), 'pypi');
  assert.equal(cudaSource(() => { throw Error('Unavailable'); }), 'pypi');
});

test('execute the bundled CLI directly, retain structured failures and identify older releases', () => {
  const receipt = model(cli, 'status', undefined, (file, args, options) => {
    assert.equal(file, cli);
    assert.deepEqual(args, ['model', 'status']);
    assert.equal(options.windowsHide, true);
    assert.equal(options.env.PYTHONIOENCODING, 'utf-8');
    return { status: 1, stdout: JSON.stringify(offline) };
  });
  assert.deepEqual(receipt, offline);
  assert.throws(() => model(cli, 'status', undefined, () => ({ status: 2 })), /does not support/);
  model(cli, 'prepare', 'pypi', (file, args) => {
    assert.deepEqual(args, ['model', 'prepare', '--source', 'pypi']);
    return { status: 0, stdout: '{"operation":"model.prepare","ok":true}' };
  });
});

test('wait for startup, prepare both stages once and follow active downloads', async () => {
  const host = fixture([offline, status('needs_download'), status('downloading'), status('initializing'),
    status('ready'), status('ready', 'verifying'), status('ready', 'initializing'), status('ready', 'ready')]);
  const result = await prepareCuda(host, cli, { launch: true }, () => {});
  assert.equal(result.ready, true);
  assert.deepEqual(host.calls, ['status', 'status', 'prepare huawei', 'status', 'status', 'prepare huawei', 'status', 'status']);
});

test('existing installation supports explicit source and local weights without a release lookup', async () => {
  const host = fixture([status('initializing'), status('ready'), status('ready', 'ready')]);
  const result = await execute(['cuda', '--launch', '--source', 'pypi'], host);
  assert.equal(result.cuda.ready, true);
  assert.deepEqual(host.calls, ['verify', 'launch', 'status', 'prepare pypi', 'prepare pypi']);
  for (const args of [['cuda', '--source', 'invalid'], ['cuda', '--no-cuda'], ['install', '--source', 'pypi'],
    ['update', '--launch', '--no-cuda', '--source', 'huawei'], ['verify', '--source', 'huawei']]) {
    await assert.rejects(execute(args, host), /node scripts/);
  }
  await assert.rejects(execute(['cuda'], { platformFor: () => 'darwin' }), /Windows x64/);
});

test('skip incompatible devices, ready runtimes and unavailable clients without downloading', async () => {
  for (const state of ['no_nvidia', 'unknown', 'driver', 'unsupported']) {
    const host = fixture([status('needs_download', 'needs_download', state)]);
    const { cuda } = await execute(['cuda'], host);
    assert.equal(cuda.state, 'skipped');
    assert.equal(cuda.device.state, state);
    assert.deepEqual(host.calls, ['verify', 'status']);
  }
  for (const item of [offline, status('ready', 'ready')]) {
    const host = fixture([item]);
    const { cuda } = await execute(['cuda'], host);
    assert.equal(cuda.ready, item.ok);
    assert.deepEqual(host.calls, ['verify', 'status']);
  }
});

test('automatic mainland source retries a failed download once via official sources', async () => {
  const host = fixture([status('needs_download'), status('failed', 'needs_download', 'compatible', 'MODEL_DOWNLOAD_FAILED'),
    status('ready'), status('ready', 'ready')]);
  const result = await prepareCuda(host, cli);
  assert.equal(result.ready, true);
  assert.deepEqual(host.calls, ['status', 'prepare huawei', 'prepare pypi', 'prepare huawei']);
  assert.deepEqual(result.sources, { model: 'pypi', cuda: 'huawei' });
  const failure = status('ready', 'failed', 'compatible', 'GPU_DOWNLOAD_FAILED');
  const retry = fixture([status('ready'), failure, failure]);
  assert.equal((await prepareCuda(retry, cli)).error, 'GPU_DOWNLOAD_FAILED');
  assert.deepEqual(retry.calls, ['status', 'prepare huawei', 'prepare pypi']);
  const pinned = fixture([status('ready'), failure]);
  assert.equal((await prepareCuda(pinned, cli, { source: 'huawei' })).state, 'failed');
  assert.deepEqual(pinned.calls, ['status', 'prepare huawei']);
});

test('stop on pause or missing receipt, and never claim readiness from incompatible evidence', async () => {
  const paused = fixture([status('ready', 'paused')]);
  assert.equal((await prepareCuda(paused, cli, { command: 'update' })).state, 'paused');
  assert.deepEqual(paused.calls, ['status']);
  const resume = fixture([status('ready', 'paused'), status('ready', 'ready')]);
  assert.equal((await execute(['cuda'], resume)).cuda.ready, true);
  assert.deepEqual(resume.calls, ['verify', 'status', 'prepare huawei']);
  for (const item of [status('ready', 'paused'), offline, status('ready', 'failed', 'compatible', 'GPU_ABI_MISMATCH')]) {
    const host = fixture([status('ready'), item], 'pypi');
    const result = await prepareCuda(host, cli, { command: 'cuda' });
    assert.equal(result.ready, false);
    assert.deepEqual(host.calls, ['status', 'prepare pypi']);
  }
  const stale = status('ready', 'ready');
  stale.data.cuda.gpu_ready = false;
  const host = fixture([stale]);
  assert.equal((await prepareCuda(host, cli)).ready, false);
  assert.deepEqual(host.calls, ['status']);
});
