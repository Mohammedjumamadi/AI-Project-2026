param(
    [switch]$SkipCheckpointDownload
)

$ErrorActionPreference = 'Stop'
$ServiceRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ServiceRoot '.venv\Scripts\python.exe'
$Repo = Join-Path $ServiceRoot 'fused-runtime\source'
$CheckpointDir = Join-Path $ServiceRoot 'models\fused'
$Checkpoint = Join-Path $CheckpointDir 'fused_opensdi.pth'
$PinnedCommit = 'e8580ebad33decf0787a96133af4fafee640e024'

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Python environment not found: $Python. Create ai-service/.venv first."
}

if (-not (Test-Path -LiteralPath (Join-Path $Repo '.git'))) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Repo) | Out-Null
    git clone https://github.com/AntonNuzhdin/FUSED.git $Repo
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the official FUSED source.' }
}

git -C $Repo fetch --depth 1 origin $PinnedCommit
if ($LASTEXITCODE -ne 0) { throw 'Could not fetch the pinned FUSED revision.' }
git -C $Repo checkout --detach $PinnedCommit
if ($LASTEXITCODE -ne 0) { throw 'Could not select the pinned FUSED revision.' }

& $Python -m pip install hydra-core==1.3.2 omegaconf==2.3.0 timm==1.0.24 'albumentations>=1.3.0,<2'
if ($LASTEXITCODE -ne 0) { throw 'Could not install FUSED runtime dependencies.' }

if (-not $SkipCheckpointDownload) {
    New-Item -ItemType Directory -Force -Path $CheckpointDir | Out-Null
    curl.exe -L --retry 5 --retry-all-errors --connect-timeout 30 -C - -o $Checkpoint 'https://huggingface.co/aonuzhdin/FUSED/resolve/main/fused_opensdi.pth'
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the FUSED checkpoint.' }
    if ((Get-Item -LiteralPath $Checkpoint).Length -lt 300MB) { throw 'The downloaded FUSED checkpoint is incomplete.' }
    & $Python (Join-Path $ServiceRoot 'download_fused_backbone.py')
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the FUSED ConvNeXt backbone.' }
}

Write-Host 'FUSED setup is ready.'
