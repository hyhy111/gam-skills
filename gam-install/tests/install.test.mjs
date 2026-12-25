import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { cpSync, mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { mkdtemp, readdir, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import test from 'node:test';
import { execute } from '../scripts/install.mjs';
import { compare, download, release, version } from '../scripts/release.mjs';
import { platformFor, windowsLocation, setupWindows, replaceMac, requireClosed, verify, waitForMacApp } from '../scripts/platform.mjs';

const bytes = Buffer.from('GAM test installer');
const sha256 = createHash('sha256').update(bytes).digest('hex');
const name = 'GameAssetsMaker-1.0.5-windows-x64-Setup.exe';
const url = 'https://github.com/hyhy111/game-assets-maker/releases/download/v1.0.5/' + name;
const file = { name, browser_download_url: url, size: bytes.length, digest: 'sha256:' + sha256 };
const info = { tag_name: 'v1.0.5', assets: [file] };

async function temp(t) {
  const dir = await mkdtemp(join(tmpdir(), 'gam test 中文-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
}

test('platform and release versions', () => {
  assert.equal(platformFor('darwin', 'x64', () => '1'), 'darwin');
  assert.equal(platformFor('darwin', 'arm64'), 'darwin');
  assert.equal(platformFor('win32', 'x64'), 'win32');
  assert.throws(() => platformFor('darwin', 'x64', () => '0'));
  assert.throws(() => platformFor('linux', 'x64'));
  assert.ok(compare('1.10.0', '1.9.1') > 0);
  assert.ok(compare('v1.0.0', '1.0.5') < 0);
  assert.equal(compare('v1.0.5', '1.0.5'), 0);
  for (const input of ['../1.0.0', '1.1.0-beta', 'latest', undefined]) assert.throws(() => version(input));
});

test('use the official platform asset and verify streamed bytes', async t => {
  const dir = await temp(t);
  t.mock.method(globalThis, 'fetch', async path => {
    if (path === url) return new Response(new ReadableStream({
      start(controller) {
        controller.enqueue(bytes.subarray(0, 4));
        controller.enqueue(bytes.subarray(4));
        controller.close();
      },
    }));
    assert.equal(path, 'https://api.github.com/repos/hyhy111/game-assets-maker/releases/latest');
    return Response.json(info);
  });
  const asset = await release('win32');
  assert.equal(asset.sha256, sha256);
  assert.deepEqual(await readFile(await download(asset, dir)), bytes);
  await assert.rejects(download(asset, dir), /EEXIST/);
  assert.deepEqual(await readFile(join(dir, name)), bytes);
});

test('no pre-release, missing asset, arbitrary URL, wrong tag or absent digest', async t => {
  let data;
  t.mock.method(globalThis, 'fetch', async () => Response.json(data));
  for (data of [
    { ...info, prerelease: true }, { ...info, draft: true },
    { ...info, assets: [] }, { ...info, assets: [{ ...file, browser_download_url: 'https://example.org' }] },
    { ...info, assets: [{ ...file, digest: null }] },
  ]) await assert.rejects(release('win32'));
  data = info;
  await assert.rejects(release('win32', '1.2.0'));
});

test('fallback checksum is bound to its exact filename', async t => {
  const data = { ...info, assets: [{ ...file, digest: null }, {name: name + '.sha256', browser_download_url: url + '.sha256'}] };
  let claimed = name;
  t.mock.method(globalThis, 'fetch', async path => {
    if (path === url + '.sha256') return new Response(sha256 + '  ' + claimed + '\r\n');
    assert.ok(path.endsWith('/tags/v1.0.5'));
    return Response.json(data);
  });
  assert.equal((await release('win32', '1.0.5')).sha256, sha256);
  claimed = name + '.other';
  await assert.rejects(release('win32', '1.0.5'));
});

test('bad hashes, truncation and excess bytes leave no installer', async t => {
  const dir = await temp(t);
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response(bytes));
  const asset = { name, url, sha256, size: bytes.length };
  for (const change of [{sha256:'0'.repeat(64)}, {size:1}, {size:100}]) {
    const before = fetch.mock.callCount();
    await assert.rejects(download({...asset, ...change}, dir));
    // Only a truncated response can recover by retrying.
    assert.equal(fetch.mock.callCount() - before, change.size === 100 ? 6 : 1);
    assert.deepEqual(await readdir(dir), []);
  }
});

test('Windows honors custom directories and passes independent Inno arguments', () => {
  const local = 'C:\\Users\\测试 用户\\AppData\\Local';
  const dir = 'D:\\应用 目录\\Game Assets Maker';
  assert.equal(windowsLocation(null, local).dir, local + '\\Programs\\Game Assets Maker');
  const custom = windowsLocation({ InstallLocation: dir + '\\', DisplayVersion: '1.0.4' }, local);
  assert.equal(custom.dir, dir);
  assert.equal(custom.cli, dir + '\\gam-agent.exe');
  for (const invalid of ['', 'D:\\', 'D:\\apps\\..', 'relative']) {
    assert.throws(() => windowsLocation({InstallLocation: invalid, DisplayVersion:'1.0.4'}, local));
  }
  setupWindows(name, custom.dir, (path, args) => {
    assert.equal(path, name);
    for (const flag of ['/NORESTART', '/VERYSILENT', '/NOCLOSEAPPLICATIONS', '/DIR=' + dir]) assert.ok(args.includes(flag));
  });
  assert.throws(() => setupWindows(name, dir, () => { throw Error('WebView2'); }), /WebView2/);
});

test('running processes and failed version checks stop the operation', () => {
  requireClosed('darwin', () => '/opt/homebrew/bin/node\n/bin/sh');
  assert.throws(() => requireClosed('darwin', () => '/Applications/Game Assets Maker.app/Contents/MacOS/game-assets-maker'), /quit GAM/);
  assert.throws(() => requireClosed('darwin', () => { throw Error('ps failed'); }), /ps failed/);
  assert.throws(() => verify({version:'1.0.5', cli:'gam-agent'}, '1.0.5', () => '1.0.4'), /mismatch/);
});

function fakeApp(dir, ver) {
  const bin = join(dir, 'Contents', 'MacOS');
  mkdirSync(bin, { recursive: true });
  writeFileSync(join(bin, 'gam-agent'), '');
  writeFileSync(join(bin, 'game-assets-maker'), '');
  writeFileSync(join(dir, 'Contents', 'Info.plist'), ver);
}

test('macOS restores the old bundle after a failed replacement and detaches the DMG', async t => {
  const parent = await temp(t);
  const app = 'Game Assets Maker.app';
  const dir = join(parent, app);
  fakeApp(dir, '1.0.4');
  let detached = false, mount, failCheck = true;
  function exec(cmd, args) {
    if (cmd === '/usr/bin/hdiutil') {
      if (args[0] === 'attach') {
        mount = args.at(-2);
        fakeApp(join(mount, app), '1.0.5');
      } else {
        assert.equal(args[1], mount);
        rmSync(join(mount, app), { recursive: true });
        detached = true;
      }
    } else if (cmd === '/usr/bin/ditto') {
      cpSync(args[0], args[1], {recursive:true});
    } else if (cmd === '/usr/bin/plutil') {
      if (args[1] === 'CFBundleIdentifier') return 'com.hyhy111.game-assets-maker';
      if (args[1] === 'CFBundleExecutable') return 'game-assets-maker';
      const value = readFileSync(args.at(-1),'utf8');
      if (failCheck && dirname(dirname(args.at(-1))) === dir && value === '1.0.5') throw Error('failed final check');
      return value;
    } else if (cmd === '/bin/ps') return '/usr/bin/node';
    else assert.fail(cmd);
  }
  await assert.rejects(replaceMac('example.dmg', {dir,version:'1.0.4'}, '1.0.5', assert.fail, exec), /failed final check/);
  assert.ok(detached);
  assert.equal(await readFile(join(dir, 'Contents', 'Info.plist'), 'utf8'), '1.0.4');
  assert.deepEqual(await readdir(parent), [app]);
  failCheck = false;
  const blocked = () => { throw Error('verification blocked'); };
  const error = await replaceMac('example.dmg', {dir,version:'1.0.4'}, '1.0.5', blocked, exec).catch(e => e);
  assert.equal(error.message, 'verification blocked');
  assert.equal(await readFile(join(error.backup, 'Contents', 'Info.plist'), 'utf8'), '1.0.4');
  assert.equal(await readFile(join(dir, 'Contents', 'Info.plist'), 'utf8'), '1.0.5');
});

test('macOS launch requires a running executable from the intended app', async () => {
  const dir = '/Applications/Game Assets Maker.app';
  assert.equal(await waitForMacApp(dir, () => '/other/game-assets-maker', 1), false);
  assert.equal(await waitForMacApp(dir, () => join(dir, 'Contents', 'MacOS', 'game-assets-maker'), 1), true);
});

test('Windows install, update, skip, refusal and launch decisions', async t => {
  const root = await temp(t);
  let installed = null;
  const actions = [];
  const host = {
    platformFor: () => 'win32',
    status: () => ({ dir: root, version: installed }),
    markWindowsDownload: () => actions.push('mark'),
    requireClosed: () => actions.push('check-process'),
    setupWindows: (path, target) => {
      assert.deepEqual(readFileSync(path), bytes);
      assert.equal(target, root);
      actions.push('setup');
      installed = '1.0.5';
    },
    verify: (app, expected) => { assert.equal(app.version, expected); actions.push('verify'); },
    launch: () => actions.push('launch'),
    model: (_cli, action) => {
      actions.push(action);
      return { ok: false, error: { code: 'INPUT_INVALID' } };
    },
  };
  t.mock.method(globalThis, 'fetch', async path => path === url ? new Response(bytes) : Response.json(info));
  await assert.rejects(execute(['update'], host, root), /not found/);
  await assert.rejects(execute(['install', '--other'], host, root), /usage|node scripts/);
  const result = await execute(['install', '--launch'], host, root);
  assert.equal(result.action, 'installed');
  assert.equal(result.cuda.state, 'unavailable');
  assert.deepEqual(actions, ['check-process', 'mark', 'check-process', 'setup', 'verify', 'launch', 'status']);
  actions.length = 0;
  assert.equal((await execute(['update'], host, root)).action, 'already-installed');
  assert.deepEqual(actions, ['verify']);
  actions.length = 0;
  await execute(['update', '--launch', '--no-cuda'], host, root);
  await execute(['verify', '--launch'], host, root);
  assert.deepEqual(actions, ['verify', 'launch', 'verify', 'launch']);
  installed = '1.1.0';
  await assert.rejects(execute(['update'], host, root), /downgrade/);
  installed = '1.0.4';
  assert.equal((await execute(['check'], host, root)).updateAvailable, true);
  actions.length = 0;
  assert.equal((await execute(['update', '--launch'], host, root)).action, 'updated');
  assert.deepEqual(actions.slice(-3), ['verify', 'launch', 'status']);
  assert.deepEqual(await readdir(root), []);
});

test('blocked macOS launch does not trigger a second CLI prompt', async t => {
  const root = await temp(t);
  const host = {
    platformFor: () => 'darwin',
    status: () => ({ dir: root, version: '1.0.5' }),
    launch: () => {},
    waitForMacApp: () => false,
    verify: () => assert.fail('CLI was invoked'),
  };
  const result = await execute(['verify', '--launch'], host, root);
  assert.equal(result.cliVerified, false);
  assert.ok(result.verificationPending);
});

test('macOS passes the verified DMG directly to the native installer', async t => {
  const root = await temp(t);
  const dmg = name.replace('windows-x64-Setup.exe', 'macos-arm64.dmg');
  const dmgUrl = url.replace(name, dmg);
  const asset = { ...file, name: dmg, browser_download_url: dmgUrl };
  t.mock.method(globalThis, 'fetch', async path =>
    path === dmgUrl ? new Response(bytes) : Response.json({ ...info, assets: [asset] }));
  const host = {
    platformFor: () => 'darwin',
    status: () => ({ dir: root, version: null }),
    requireClosed: () => {},
    markWindowsDownload: () => assert.fail('unexpected download marker'),
    replaceMac: async path => assert.deepEqual(await readFile(path), bytes),
  };
  await execute(['install'], host, root);
  assert.deepEqual(await readdir(root), []);
});
