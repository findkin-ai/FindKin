$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$root = (Get-Location).Path
$python = Join-Path $root '.local-runtime/Scripts/python.exe'
$npm = (Get-Command npm.cmd -ErrorAction Stop).Source
if (!(Test-Path -LiteralPath $python)) {
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) { & $launcher.Source -3 -m venv .local-runtime }
    else { & python.exe -m venv .local-runtime }
    if ($LASTEXITCODE -ne 0) { throw 'Install 64-bit Python 3.11 or newer and retry.' }
}
$pipStamp = Join-Path $root '.local-runtime/requirements.sha256'
$pipHash = (Get-FileHash backend/requirements-demo.txt).Hash
if (!(Test-Path -LiteralPath $pipStamp) -or (Get-Content -LiteralPath $pipStamp -Raw).Trim() -ne $pipHash) {
    & $python -m pip install -r backend/requirements-demo.txt
    if ($LASTEXITCODE -ne 0) { throw 'Could not install the Python dependencies.' }
    Set-Content -LiteralPath $pipStamp -Value $pipHash
}
$npmStamp = Join-Path $root 'frontend/node_modules/.findkin-lock.sha256'
$npmHash = (Get-FileHash frontend/package-lock.json).Hash
if (!(Test-Path -LiteralPath $npmStamp) -or (Get-Content -LiteralPath $npmStamp -Raw).Trim() -ne $npmHash) {
    & $npm --prefix frontend ci
    if ($LASTEXITCODE -ne 0) { throw 'Could not install the frontend dependencies.' }
    Set-Content -LiteralPath $npmStamp -Value $npmHash
}
$detector = Join-Path $root 'models/face_detection_yunet_2023mar.onnx'
$encoder = Join-Path $root 'models/face-encoder.onnx'
if ((Test-Path -LiteralPath $encoder) -and !(Test-Path -LiteralPath $detector)) {
    $download = Join-Path $root '.local-runtime/yunet-download.onnx'
    $uri = 'https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx'
    Invoke-WebRequest -Uri $uri -OutFile $download -UseBasicParsing -TimeoutSec 120
    if ((Get-FileHash -LiteralPath $download).Hash -ne '8F2383E4DD3CFBB4553EA8718107FC0423210DC964F9F4280604804ED2552FA4') {
        throw 'YuNet detector checksum did not match the reviewed upstream model.'
    }
    Move-Item -LiteralPath $download -Destination $detector
}
$env:NEXT_TELEMETRY_DISABLED = '1'
& $npm --prefix frontend run build
if ($LASTEXITCODE -ne 0) { throw 'Could not build the public frontend.' }
$url = 'http://127.0.0.1:5178'
$server = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','backend.demo_api:app','--host','127.0.0.1','--port','5178','--no-access-log') -WorkingDirectory $root -WindowStyle Hidden -PassThru
try {
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if ($server.HasExited) { break }
        try {
            Invoke-WebRequest -Uri "$url/" -UseBasicParsing -TimeoutSec 2 | Out-Null
            if (!$server.HasExited) { $ready = $true }
            break
        } catch { Start-Sleep -Seconds 1 }
    }
    if (!$ready) { throw 'FindKin could not start. Ensure port 5178 is free.' }
    Start-Process $url
    Write-Host "FindKin is running at $url. Press Enter to stop."
    [void][Console]::ReadLine()
} finally {
    if (!$server.HasExited) { Stop-Process -Id $server.Id }
}

