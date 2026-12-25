import { spawn, spawnSync } from 'node:child_process';
import { once } from 'node:events';
import { setTimeout as sleep } from 'node:timers/promises';
import { access, constants, lstat, mkdir, mkdtemp, rename, rm, rmdir, writeFile } from 'node:fs/promises';
import { homedir, tmpdir } from 'node:os';
import { dirname, join, win32 } from 'node:path';
import { version } from './release.mjs';

const app = 'Game Assets Maker.app';
const bundle = 'com.hyhy111.game-assets-maker';

export function run(file, args, options = {}) {
  const result = spawnSync(file, args, { encoding: 'utf8', windowsHide: true, ...options });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    const error = new Error(`${file} exited ${result.status ?? result.signal}: ${result.stderr.trim()}`);
    throw error;
  }
  return result.stdout.trim();
}

export function platformFor(os = process.platform, arch = process.arch, exec = run) {
  if (os === 'win32' && arch === 'x64') return os;
  if (os === 'darwin' && (arch === 'arm64' ||
      (arch === 'x64' && exec('/usr/sbin/sysctl', ['-in', 'sysctl.proc_translated']) === '1'))) return os;
  throw new Error(`Unsupported ${os}/${arch}. Use Windows x64 or Apple Silicon macOS.`);
}

async function stat(path) {
  try { return await lstat(path); }
  catch (error) { if (error.code !== 'ENOENT') throw error; }
}

async function requireFile(path) {
  if (!(await stat(path))?.isFile()) throw new Error('Missing or unsafe executable: ' + path);
}

export async function macBundle(dir, exec = run) {
  if (!(await stat(dir))?.isDirectory()) throw new Error('Invalid app directory: ' + dir);
  const info = join(dir, 'Contents', 'Info.plist');
  const read = key => exec('/usr/bin/plutil', ['-extract', key, 'raw', '-o', '-', info]);
  if (read('CFBundleIdentifier') !== bundle || read('CFBundleExecutable') !== 'game-assets-maker') {
    throw new Error('Unexpected app at ' + dir);
  }
  const bin = join(dir, 'Contents', 'MacOS');
  const cli = join(bin, 'gam-agent');
  await requireFile(join(bin, 'game-assets-maker'));
  const hasCli = (await stat(cli))?.isFile();
  return { dir, cli: hasCli ? cli : null, version: version(read('CFBundleShortVersionString')) };
}

async function macStatus() {
  const system = join('/Applications', app);
  const user = join(homedir(), 'Applications', app);
  const locations = [];
  for (const dir of [system, user]) if (await stat(dir)) locations.push(dir);
  if (locations.length > 1) throw new Error('Multiple GAM copies in /Applications and ~/Applications');
  if (locations.length) return macBundle(locations[0]);
  try { await access(dirname(system), constants.W_OK); }
  catch { return { dir: user, version: null }; }
  return { dir: system, version: null };
}

function powershell(script) {
  const shell = win32.join(process.env.SystemRoot, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe');
  return run(shell, ['-NoProfile', '-NonInteractive', '-Command',
    "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); " + script]);
}

export function cudaSource(query = powershell) {
  try {
    const mainland = query("(Get-WinHomeLocation).GeoId -eq [Globalization.RegionInfo]::new('CN').GeoId");
    if (mainland === 'True') return 'huawei';
  } catch { /* Use the official source when Windows has no usable region setting. */ }
  return 'pypi';
}

export function model(cli, action, source, exec = spawnSync) {
  const args = ['model', action];
  if (source) args.push('--source', source);
  const result = exec(cli, args, {
    encoding: 'utf8', windowsHide: true, timeout: 60000,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
  });
  if (result.error) throw result.error;
  if (result.status === 2) throw new Error('This gam-agent does not support ' + args.join(' '));
  // The CLI returns JSON on stdout for both successful and rejected operations.
  const receipt = JSON.parse(result.stdout);
  if (receipt.operation !== 'model.' + action || result.status !== (receipt.ok === true ? 0 : 1)) {
    throw new Error('Unexpected gam-agent model response');
  }
  return receipt;
}

export function windowsLocation(record, localAppData) {
  const dir = record ? record.InstallLocation : win32.join(localAppData, 'Programs', 'Game Assets Maker');
  if (!/^[a-z]:[\\/]/i.test(dir) || win32.resolve(dir) === win32.parse(win32.resolve(dir)).root) {
    throw new Error('Invalid Windows installation directory');
  }
  return {
    dir: win32.resolve(dir),
    cli: win32.join(dir, 'gam-agent.exe'),
    version: record ? version(record.DisplayVersion) : null,
  };
}

async function windowsStatus() {
  // Inno Setup records the selected per-user path, including custom destinations.
  const key = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{8A8F173F-8BCB-47DA-8E4C-4F9C763B313A}_is1';
  const json = powershell(`if (Test-Path -LiteralPath '${key}') {
    Get-ItemProperty -LiteralPath '${key}' | Select-Object InstallLocation,DisplayVersion | ConvertTo-Json -Compress
  }`);
  const result = windowsLocation(json && JSON.parse(json), process.env.LOCALAPPDATA);
  if (result.version) {
    if (!(await stat(result.cli))?.isFile()) result.cli = null;
    await requireFile(win32.join(result.dir, 'game-assets-maker.exe'));
  } else if (await stat(result.dir)) {
    throw new Error('Unrecognized installation directory: ' + result.dir);
  }
  return result;
}

export function status(platform) {
  return platform === 'darwin' ? macStatus() : windowsStatus();
}

export function requireClosed(platform, exec = run) {
  if (platform === 'win32') {
    if (!powershell("Get-Process | Where-Object { $_.ProcessName -in 'game-assets-maker','gam-agent' } | Select-Object -ExpandProperty Id")) return;
  } else {
    const processes = exec('/bin/ps', ['-axo', 'comm=']).split('\n');
    if (!processes.some(name => /(?:^|\/)(?:game-assets-maker|gam-agent)$/.test(name.trim()))) return;
  }
  throw new Error('Save work and quit GAM and gam-agent before installing. No processes were stopped.');
}

export async function markWindowsDownload(path) {
  await writeFile(path + ':Zone.Identifier', '[ZoneTransfer]\r\nZoneId=3\r\n');
}

export function verify(installed, expected, exec = run) {
  if (!installed.version || installed.version !== expected) throw new Error('Installed version mismatch');
  if (!installed.cli) throw new Error('Missing gam-agent');
  const actual = exec(installed.cli, ['--version'], { timeout: 60000 });
  if (actual !== expected) throw new Error('gam-agent version mismatch: ' + actual);
}

export async function replaceMac(file, target, expected, finish, exec = run) {
  const parent = dirname(target.dir);
  await mkdir(parent, { recursive: true });
  const work = await mkdtemp(join(parent, '.gam-install-'));
  const staged = join(work, app);
  const backup = join(work, 'previous.app');
  let keepBackup = false;
  try {
    const mount = await mkdtemp(join(tmpdir(), 'gam-mount-'));
    try {
      exec('/usr/bin/hdiutil', ['attach', '-readonly', '-nobrowse', '-mountpoint', mount, file]);
      try {
        const source = await macBundle(join(mount, app), exec);
        if (!source.cli || source.version !== expected) throw new Error('Unexpected DMG version');
        exec('/usr/bin/ditto', [source.dir, staged]);
      } finally {
        exec('/usr/bin/hdiutil', ['detach', mount]);
      }
    } finally {
      // Never recursively remove a mount point, even if detaching failed.
      await rmdir(mount).catch(() => {});
    }
    const candidate = await macBundle(staged, exec);
    if (!candidate.cli || candidate.version !== expected) throw new Error('Staged app version mismatch');
    requireClosed('darwin', exec);
    if (target.version) {
      if ((await macBundle(target.dir, exec)).version !== target.version) throw new Error('GAM changed during install');
      await rename(target.dir, backup);
      keepBackup = true;
    } else if (await stat(target.dir)) {
      throw new Error('Destination appeared during install');
    }
    let installed;
    try {
      await rename(staged, target.dir);
      installed = await macBundle(target.dir, exec);
      if (installed.version !== expected) throw new Error('Installed bundle mismatch');
    } catch (error) {
      if (keepBackup) {
        try {
          if (!(await stat(staged))) await rename(target.dir, staged);
          await rename(backup, target.dir);
          keepBackup = false;
        } catch {
          throw new Error('Restore the previous app from ' + backup, { cause: error });
        }
      }
      throw error;
    }
    // A security prompt can block first launch. Leave both copies for recovery.
    try {
      const result = await finish(installed);
      if (keepBackup && !result.cliVerified) result.backup = backup;
      else keepBackup = false;
      return result;
    } catch (error) {
      if (keepBackup) error.backup = backup;
      throw error;
    }
  } finally {
    if (!keepBackup) await rm(work, { recursive: true, force: true });
  }
}

export function setupWindows(file, dir, exec = run) {
  exec(file, ['/VERYSILENT', '/SP-', '/SUPPRESSMSGBOXES', '/NORESTART', '/NOCLOSEAPPLICATIONS',
    '/NORESTARTAPPLICATIONS', '/DIR=' + dir], { windowsHide: false });
}

// An accepted 'open' request does not mean Gatekeeper allowed the app to start.
export async function waitForMacApp(dir, exec = run, attempts = 10) {
  const executable = join(dir, 'Contents', 'MacOS', 'game-assets-maker');
  for (let i = 0; i < attempts; i++) {
    if (exec('/bin/ps', ['-axo', 'comm=']).split('\n').some(line => line.trim() === executable)) return true;
    if (i + 1 < attempts) await sleep(1000);
  }
  return false;
}

export async function launch(platform, installed) {
  if (platform === 'darwin') return run('/usr/bin/open', [installed.dir]);
  const child = spawn(win32.join(installed.dir, 'game-assets-maker.exe'), [], {
    cwd: installed.dir, detached: true, stdio: 'ignore',
  });
  await once(child, 'spawn');
  child.unref();
}
