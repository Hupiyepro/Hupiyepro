$ErrorActionPreference = "Stop"

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Backend virtual environment not found at $python. Create it and install backend dependencies first."
}

Set-Location $PSScriptRoot
$uvicornArgs = @("-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload")
$keyFile = $env:HUBIYE_DEV_HTTPS_KEY_FILE
$certFile = $env:HUBIYE_DEV_HTTPS_CERT_FILE
if ([string]::IsNullOrWhiteSpace($keyFile) -ne [string]::IsNullOrWhiteSpace($certFile)) {
    throw "Set both HUBIYE_DEV_HTTPS_KEY_FILE and HUBIYE_DEV_HTTPS_CERT_FILE to enable local HTTPS."
}
if (-not [string]::IsNullOrWhiteSpace($keyFile)) {
    $uvicornArgs += @("--ssl-keyfile", $keyFile, "--ssl-certfile", $certFile)
}

& $python @uvicornArgs
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
