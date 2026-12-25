# Run with powershell.exe -NoProfile -NonInteractive -File install.ps1 <command>.
$ErrorActionPreference = 'Stop'
$installer = Join-Path $PSScriptRoot 'install.mjs'
$arch = $env:PROCESSOR_ARCHITEW6432
if (-not $arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
# Agent shells can omit both architecture environment variables.
if (-not $arch -and [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -eq 'X64') { $arch = 'AMD64' }
if ($arch -ne 'AMD64') { throw 'GAM requires Windows x64.' }

$probe = "process.exit(parseInt(process.versions.node,10)>=18 && typeof fetch==='function' && process.arch==='x64' ? 0 : 1)"
foreach ($candidate in (Get-Command node.exe -CommandType Application -All -ErrorAction SilentlyContinue)) {
    try {
        & $candidate.Source -e $probe *> $null
        if ($LASTEXITCODE -ne 0) { continue }
    } catch { continue }
    & $candidate.Source $installer @args
    exit $LASTEXITCODE
}

$version = 'v24.24.0'
$expected = '48d1892809ac34d21aed7b21b3fbf6d6a4273b34a6637215e02f2d8fcefcb38e'
$dir = Join-Path ([IO.Path]::GetTempPath()) ('gam-node-' + [guid]::NewGuid().ToString('N'))
$runtime = Join-Path $dir 'node.exe'
$curl = Join-Path $env:SystemRoot 'System32\curl.exe'
$code = 1
$null = New-Item -ItemType Directory -Path $dir
try {
    [Console]::Error.WriteLine("Using temporary Node.js $version for this command.")
    & $curl -q -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 300 --retry 2 "https://nodejs.org/dist/$version/win-x64/node.exe" -o $runtime
    if ($LASTEXITCODE -ne 0) { throw "Node.js download failed (curl $LASTEXITCODE)." }
    # An inherited PowerShell 7 module path can shadow the Windows PowerShell hash helper.
    Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Utility')
    if ((Get-FileHash -LiteralPath $runtime -Algorithm SHA256).Hash -ne $expected) {
        throw 'Node.js executable SHA-256 mismatch.'
    }

    # Keep incompatible Node flags out of this process only. Never change PATH or npm.
    $saved = @{}
    try {
        foreach ($name in 'NODE_OPTIONS', 'NODE_PATH', 'NODE_COMPILE_CACHE') {
            $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
            [Environment]::SetEnvironmentVariable($name, $null, 'Process')
        }
        & $runtime $installer @args
        $code = $LASTEXITCODE
    } finally {
        foreach ($name in $saved.Keys) {
            [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process')
        }
    }
} finally {
    # Antivirus and process shutdown can briefly hold the executable open.
    for ($attempt = 1; $attempt -le 5; $attempt++) {
        try {
            if (Test-Path -LiteralPath $dir) {
                Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction Stop
            }
            break
        } catch {
            if ($attempt -eq 5) { throw "Could not remove temporary Node directory: $dir" }
            Start-Sleep -Milliseconds (200 * $attempt)
        }
    }
}
exit $code
