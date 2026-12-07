$ErrorActionPreference = 'Stop'
$ServiceRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ModelDir = Join-Path $ServiceRoot 'models\community_forensics'
$ModelPath = Join-Path $ModelDir 'model.safetensors'
$TempPath = "$ModelPath.download"
$ModelUrl = 'https://huggingface.co/OwensLab/commfor-model-384/resolve/6076002bf0d9dd37537f965ee2f06f826c333b61/model.safetensors'
$ExpectedBytes = 87262324
$ExpectedSha256 = 'B89F36275F3BF5E2B040EEE36597A8F19DB051BFF9A473A9CF7B2466284FB387'

New-Item -ItemType Directory -Force -Path $ModelDir | Out-Null
if (Test-Path -LiteralPath $ModelPath) {
    $existing = Get-FileHash -LiteralPath $ModelPath -Algorithm SHA256
    if ((Get-Item -LiteralPath $ModelPath).Length -eq $ExpectedBytes -and $existing.Hash -eq $ExpectedSha256) {
        Write-Host 'Community Forensics weights are already installed and verified.'
        exit 0
    }
}

Write-Host 'Downloading the pinned 83.2 MiB Community Forensics model...'
curl.exe -L --fail --retry 4 --retry-all-errors --connect-timeout 20 -C - -o $TempPath $ModelUrl
if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Rerun this script to resume the partial download.' }
$download = Get-Item -LiteralPath $TempPath
$hash = Get-FileHash -LiteralPath $TempPath -Algorithm SHA256
if ($download.Length -ne $ExpectedBytes -or $hash.Hash -ne $ExpectedSha256) {
    throw "Model verification failed (bytes=$($download.Length), sha256=$($hash.Hash)). The verified model was not replaced."
}
Move-Item -LiteralPath $TempPath -Destination $ModelPath -Force
Write-Host 'Community Forensics weights downloaded and SHA-256 verified.'
