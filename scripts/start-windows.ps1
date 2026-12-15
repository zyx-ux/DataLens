$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$apiPort = if ($env:DATALENS_API_PORT) { [int]$env:DATALENS_API_PORT } else { 8000 }
if ($apiPort -lt 1 -or $apiPort -gt 65535 -or $apiPort -eq 5173) {
    throw 'Choose a valid DATALENS_API_PORT distinct from 5173.'
}
$env:DATALENS_API_PORT = "$apiPort"
foreach ($port in @(5173, $apiPort)) {
    $probe = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $port)
    try { $probe.Start() }
    catch { throw "Cannot bind 127.0.0.1:$port. Check for another running service." }
    finally { $probe.Stop() }
}

$node = (Get-Command node.exe).Source
$nodeVersion = & $node -p 'process.versions.node'
if ([version]$nodeVersion -lt [version]'22.12.0') { throw 'Install Node.js 22.12 or newer with npm.' }
if (-not (Test-Path -LiteralPath $python)) {
    $venv = Join-Path $backend '.venv'
    if (Test-Path -LiteralPath $venv) { throw 'Check the existing backend\.venv directory.' }
    $launcher = 'python.exe'
    $options = @()
    if ($env:DATALENS_PYTHON) { $launcher = $env:DATALENS_PYTHON }
    elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
        $launcher = 'py.exe'
        $options = @('-3.12')
    }
    & $launcher @options -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))'
    if ($LASTEXITCODE) { throw 'Set DATALENS_PYTHON to the full path of Python 3.12.' }
    & $launcher @options -m venv $venv
    if ($LASTEXITCODE) { throw 'Set DATALENS_PYTHON to the full path of Python 3.12.' }
}
& $python -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))'
if ($LASTEXITCODE) { throw 'The backend virtual environment requires Python 3.12.' }
& $python -m pip install -r (Join-Path $backend 'requirements-lock.txt')
if ($LASTEXITCODE) { throw 'Backend dependency installation failed.' }
& $python -m pip check
if ($LASTEXITCODE) { throw 'Inconsistent Python dependencies.' }

Push-Location $frontend
try {
    if (-not (Test-Path -LiteralPath 'node_modules\vite\bin\vite.js')) {
        & npm.cmd ci
        if ($LASTEXITCODE) { throw 'Frontend dependency installation failed.' }
    }
    $vite = Start-Process -FilePath $node -WorkingDirectory $frontend -WindowStyle Hidden `
        -ArgumentList 'node_modules/vite/bin/vite.js' -PassThru
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if ($vite.HasExited) { throw 'Vite exited. Run npm.cmd ci and npm.cmd run dev in frontend.' }
        try {
            $null = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:5173/ -TimeoutSec 2
            break
        } catch { Start-Sleep -Milliseconds 300 }
    }
    if ($attempt -eq 30) { throw 'Vite startup timed out.' }
    Write-Host 'Open http://127.0.0.1:5173/ after API startup. Press Ctrl+C here to stop.'
    & $python -m uvicorn app.main:app --app-dir $backend --host 127.0.0.1 --port $apiPort
    if ($LASTEXITCODE) { throw 'Backend stopped with an error.' }
} finally {
    if ($vite -and -not $vite.HasExited) { $vite.Kill() }
    Pop-Location
}
