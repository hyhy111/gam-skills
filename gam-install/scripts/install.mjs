import { mkdir, mkdtemp, rm, rmdir } from 'node:fs/promises';
import { existsSync, realpathSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { compare, download, release, version } from './release.mjs';
import { prepareCuda } from './cuda.mjs';
import * as localHost from './platform.mjs';

const usage = 'node scripts/install.mjs status | check | verify | download | install | update | cuda [--version X.Y.Z] [--launch] [--source huawei|pypi | --no-cuda]';

function parse([command, ...args]) {
  if (!['status', 'check', 'verify', 'download', 'install', 'update', 'cuda'].includes(command)) throw new Error(usage);
  let requested, source, launch = false, skipCuda = false;
  while (args.length) {
    const option = args.shift();
    if (option === '--version' && !requested && ['check', 'download', 'install', 'update'].includes(command)) requested = version(args.shift());
    else if (option === '--launch' && !launch && ['install', 'update', 'verify', 'cuda'].includes(command)) launch = true;
    else if (option === '--source' && !source && ['huawei', 'pypi'].includes(args[0])) source = args.shift();
    else if (option === '--no-cuda' && !skipCuda && ['install', 'update'].includes(command)) skipCuda = true;
    else throw new Error(usage);
  }
  const autoCuda = launch && ['install', 'update'].includes(command) && !skipCuda;
  if (source && !autoCuda && command !== 'cuda') throw new Error(usage);
  return { command, requested, launch, source, skipCuda, autoCuda };
}

async function getFile(host, asset, dir, platform) {
  console.error(`Downloading ${asset.name} (${asset.size} bytes) from GitHub Releases`);
  const file = await download(asset, dir);
  if (platform === 'win32') await host.markWindowsDownload(file);
  return file;
}

async function finish(host, platform, installed, expected, action, launch) {
  const result = { action, ...installed, cliVerified: false, launchRequested: false };
  if (installed.version !== expected) throw new Error('Installation did not produce version ' + expected);
  try {
    if (platform === 'darwin') {
      if (launch) {
        await host.launch(platform, installed);
        result.launchRequested = true;
      }
      // Only explicit verification may execute a CLI before the app has run.
      if ((launch && !(await host.waitForMacApp(installed.dir))) || (!launch && action !== 'verify')) {
        result.verificationPending = 'Open GAM, handle macOS security prompts, then run verify.';
        return result;
      }
    }
    host.verify(installed, expected);
    result.cliVerified = true;
    if (launch && platform === 'win32') {
      await host.launch(platform, installed);
      result.launchRequested = true;
    }
    return result;
  } catch (error) {
    error.result = result;
    throw error;
  }
}

export async function execute(args, host = localHost, temp = tmpdir()) {
  const options = parse(args);
  const platform = host.platformFor();
  if (platform !== 'win32' && (options.command === 'cuda' || options.source || options.skipCuda)) {
    throw new Error('CUDA setup requires Windows x64.');
  }
  // Release the installer lock before waiting for optional model and runtime downloads.
  const result = await install(options, host, temp, platform);
  if (platform === 'win32' && (options.autoCuda || options.command === 'cuda')) {
    result.cuda = await prepareCuda(host, result.cli, options);
  }
  return result;
}

async function install({ command, requested, launch }, host, temp, platform) {
  if (command === 'download') {
    const asset = await release(platform, requested);
    const dir = await mkdtemp(join(process.cwd(), 'gam-download-'));
    try {
      const file = await getFile(host, asset, dir, platform);
      return { action: 'downloaded', file, version: asset.version, sha256: asset.sha256 };
    } catch (error) {
      await rm(dir, { recursive: true, force: true });
      throw error;
    }
  }

  const current = await host.status(platform);
  if (command === 'status') return { platform, ...current };
  if (!current.version && ['update', 'verify', 'cuda'].includes(command)) throw new Error('GAM not found. Use install first.');
  if (command === 'verify' || command === 'cuda') return finish(host, platform, current, current.version, command, launch);
  const asset = await release(platform, requested);
  const order = current.version ? compare(asset.version, current.version) : 1;
  if (command === 'check') return { ...current, target: asset.version, updateAvailable: !!current.version && order > 0 };
  if (order < 0) throw new Error(`Refusing downgrade from ${current.version} to ${asset.version}`);
  if (order === 0) return finish(host, platform, current, asset.version, 'already-installed', launch);

  host.requireClosed(platform);
  const lock = join(temp, 'gam-install.lock');
  try { await mkdir(lock, { mode: 0o700 }); }
  catch (error) {
    if (error.code === 'EEXIST') throw new Error('Check for another installation before clearing ' + lock);
    throw error;
  }
  try {
    const file = await getFile(host, asset, lock, platform);
    const latest = await host.status(platform);
    if (current.dir !== latest.dir || current.version !== latest.version) throw new Error('Installation changed. Check again.');
    const complete = installed => finish(host, platform, installed, asset.version, current.version ? 'updated' : 'installed', launch);
    if (platform === 'darwin') return await host.replaceMac(file, current, asset.version, complete);
    host.requireClosed(platform);
    host.setupWindows(file, current.dir);
    return await complete(await host.status(platform));
  } finally {
    await rm(join(lock, asset.name), { force: true });
    await rmdir(lock);
  }
}

// Resolve symlinks for agents that link the skill into their own directories.
const entry = process.argv[1];
const isMain = import.meta.main ?? (entry && existsSync(entry) && pathToFileURL(realpathSync(entry)).href === import.meta.url);
if (isMain) {
  if (process.argv.length === 3 && ['-h', '--help'].includes(process.argv[2])) {
    console.log(usage);
  } else if (typeof globalThis.fetch !== 'function') {
    console.error(JSON.stringify({ error: 'Use Node.js 18+ with built-in fetch enabled.' }));
    process.exitCode = 1;
  } else {
    execute(process.argv.slice(2)).then(result => {
      console.log(JSON.stringify(result));
      if (result.action === 'cuda' && !result.cuda.ready) process.exitCode = 1;
    }).catch(error => {
      console.error(JSON.stringify({ ...error.result, error: error.message, cause: error.cause?.message, backup: error.backup }));
      process.exitCode = 1;
    });
  }
}
