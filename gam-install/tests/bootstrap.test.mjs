import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { once } from 'node:events';
import { chmod, mkdir, mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { delimiter, dirname, join } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

const mac = process.platform === 'darwin' && process.arch === 'arm64';
const win = process.platform === 'win32' && process.arch === 'x64';
const scripts = fileURLToPath(new URL('../scripts/', import.meta.url));
const shell = mac ? '/bin/bash' : join(process.env.SystemRoot || '', 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe');
const entry = mac ? 'install.sh' : 'install.ps1';
const flags = mac ? [] : ['-NoProfile', '-NonInteractive', '-File'];

// Test copies substitute a local payload for the network, never a production download.
async function fixture(t) {
  const root = await mkdtemp(join(tmpdir(), 'gam bootstrap 中文-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const temp = join(root, 'temp');
  const payload = join(root, 'payload');
  const empty = join(root, 'no-node');
  await mkdir(temp);
  await mkdir(empty);
  let wrapper = await readFile(join(scripts, entry), 'utf8');
  const env = { ...process.env, TMPDIR: temp, TEMP: temp, TMP: temp, TEST_NODE: process.execPath, TEST_DIR: root };
  for (const key of Object.keys(env)) {
    if (key.toUpperCase() === 'PATH') delete env[key];
  }
  env.PATH = empty;
  if (mac) {
    const packageName = /version=(v[\d.]+)/.exec(wrapper)[1];
    const bin = 'node-' + packageName + '-darwin-arm64/bin';
    await mkdir(join(root, bin), { recursive: true });
    await writeFile(join(root, bin, 'node'), '#!/bin/bash\nexec "$TEST_NODE" "$@"\n', {mode: 0o755});
    const tar = spawnSync('/usr/bin/tar', ['-czf', payload, '-C', root, bin + '/node']);
    assert.equal(tar.status, 0);
    await writeFile(join(root, 'fake-curl'), '#!/bin/bash\nfor out in "$@"; do :; done\n/bin/cp "$TEST_DIR/payload" "$out"\n');
    await chmod(join(root, 'fake-curl'), 0o755);
    wrapper = wrapper.replace('/usr/bin/curl', '"$TEST_DIR/fake-curl"');
  } else {
    await writeFile(payload, await readFile(process.execPath));
    wrapper = wrapper.replace(/^    & \$curl .*$/m, "    Copy-Item -LiteralPath (Join-Path $env:TEST_DIR 'payload') -Destination $runtime\n    $LASTEXITCODE = 0");
  }
  const hash = createHash('sha256').update(await readFile(payload)).digest('hex');
  wrapper = wrapper.replace(/[a-f0-9]{64}/, hash);
  assert.doesNotMatch(wrapper, /\/usr\/bin\/curl|& \$curl /);
  const script = join(root, entry);
  await writeFile(script, wrapper);
  await writeFile(join(root, 'install.mjs'), `
    import { writeFileSync } from 'node:fs';
    import { join } from 'node:path';
    writeFileSync(join(process.env.TEST_DIR, 'started'), 'ok');
    console.log(JSON.stringify({args:process.argv.slice(2), path:process.env.PATH, options:process.env.NODE_OPTIONS}));
    if (process.argv[2] === 'fail') process.exitCode = 17;
    if (process.argv[2] === 'wait') setTimeout(() => {}, 30000);
  `);
  const run = (...args) => spawnSync(shell, [...flags, script, ...args], { env, encoding:'utf8', timeout: 15000 });
  return { root, temp, payload, env, script, run };
}

test('reuse compatible Node without fetching anything', {skip: !mac && !win}, async t => {
  const {env, run, temp, payload} = await fixture(t);
  if (win) {
    delete env.PROCESSOR_ARCHITECTURE;
    delete env.PROCESSOR_ARCHITEW6432;
  }
  env.PATH = [env.PATH, dirname(process.execPath)].join(delimiter);
  await rm(payload);
  const args = win ? ['update', '--launch', '--source', 'huawei'] : ['update', '--launch'];
  const child = run(...args);
  assert.equal(child.status, 0, child.stderr);
  assert.deepEqual(JSON.parse(child.stdout).args, args);
  assert.deepEqual(await readdir(temp), []);
});

test('portable Node preserves arguments, PATH and exit code, and cleans both outcomes', {skip: !mac && !win}, async t => {
  const {env, run, temp} = await fixture(t);
  // An existing Node that fails the compatibility probe must not be replaced.
  env.PATH = [env.PATH, dirname(process.execPath)].join(delimiter);
  env.NODE_OPTIONS = '--invalid-test-flag';
  for (const command of ['install', 'fail']) {
    const args = [command, '--version', '1.0.5', '--launch'];
    const child = run(...args);
    assert.equal(child.status, command === 'fail' ? 17 : 0, child.stderr);
    assert.deepEqual(JSON.parse(child.stdout), {args, path:env.PATH});
    assert.deepEqual(await readdir(temp), []);
  }
});

test('hash mismatch prevents execution and cleans temporary files', {skip: !mac && !win}, async t => {
  const {root, run, temp, payload} = await fixture(t);
  await writeFile(payload, 'corrupt download');
  const child = run('install');
  assert.notEqual(child.status, 0);
  assert.match(child.stderr, /SHA-256 mismatch/);
  assert.ok(!(await readdir(root)).includes('started'));
  assert.deepEqual(await readdir(temp), []);
});

test('macOS termination cleans temporary Node and stops the child', {skip: !mac}, async t => {
  const {root, temp, env, script} = await fixture(t);
  const child = spawn(shell, [script, 'wait'], {env, stdio:'ignore'});
  const done = once(child, 'exit');
  for (let i = 0; i < 100 && !(await readdir(root)).includes('started'); i++) await sleep(50);
  child.kill('SIGTERM');
  assert.equal((await done)[0], 143);
  assert.ok((await readdir(root)).includes('started'));
  assert.deepEqual(await readdir(temp), []);
});

test('runtime download failure stops before installation and leaves no files', {skip: !mac && !win}, async t => {
  const {root, run, temp, payload} = await fixture(t);
  await rm(payload);
  const child = run('install');
  assert.notEqual(child.status, 0);
  assert.ok(!(await readdir(root)).includes('started'));
  assert.deepEqual(await readdir(temp), []);
});
