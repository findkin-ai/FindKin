param(
    [string]$Python,
    [ValidateRange(1,65535)][int]$Port = 8000,
    [switch]$Rebuild
)

$ErrorActionPreference = 'Stop'
$FindKinRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $FindKinRoot
try {
    if (-not $Python) {
        $FindKinKnownPython = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
        $Python = if (Test-Path -LiteralPath '.venv/Scripts/python.exe') {
            (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
        } elseif (Test-Path -LiteralPath $FindKinKnownPython) {
            $FindKinKnownPython
        } else {
            'python'
        }
    }
    & $Python -B -c "import uvicorn, fastapi, torch, PIL, numpy, sklearn, matplotlib"
    if ($LASTEXITCODE -ne 0) {
        throw 'Select the Python environment containing the FindKin runtime with -Python. See docs/findkin-web.md.'
    }
    if ($Rebuild -or -not (Test-Path -LiteralPath 'web/dist/index.html')) {
        if (-not (Test-Path -LiteralPath 'web/node_modules/.bin/vite.cmd')) {
            throw 'Install the locked frontend dependencies once with npm.cmd --prefix web ci.'
        }
        & npm.cmd --prefix web run build
        if ($LASTEXITCODE -ne 0) { throw 'The frontend build failed.' }
    }
    Write-Host "FindKin research workspace at http://127.0.0.1:$Port"
    & $Python -B -m uvicorn findkin.web:app --host 127.0.0.1 --port $Port --no-access-log
    if ($LASTEXITCODE -ne 0) { throw 'The local FindKin server stopped with an error.' }
} finally {
    Pop-Location
}
