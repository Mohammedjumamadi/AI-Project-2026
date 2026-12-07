# يوقف مكوّنات AI Media Verifier التي شغّلها start-aimv.ps1 (لا يوقف MariaDB لأنها مشتركة مع مشاريع أخرى)
$ErrorActionPreference = 'SilentlyContinue'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Logs = Join-Path $Root 'logs'

function Stop-ProcessTree([int]$ProcessId) {
    if ($ProcessId -gt 0) {
        & "$env:WINDIR\System32\taskkill.exe" /PID $ProcessId /T /F | Out-Null
    }
}

function Get-ListenerProcessId([int]$Port) {
    foreach ($line in (& "$env:WINDIR\System32\netstat.exe" -ano -p tcp)) {
        if ($line -match ":$Port\s+\S+\s+LISTENING\s+(\d+)\s*$") { return [int]$Matches[1] }
    }
    return 0
}

if (Test-Path -LiteralPath $Logs) {
    Get-ChildItem -LiteralPath $Logs -Filter 'supervisor-*.pid' -File | ForEach-Object {
        $supervisorPid = 0
        if ([int]::TryParse((Get-Content -LiteralPath $_.FullName -Raw), [ref]$supervisorPid)) {
            Stop-ProcessTree $supervisorPid
        }
        Remove-Item -LiteralPath $_.FullName -Force
    }
}

# أي عملية بقيت على منفذي الموقع وخدمة التحليل
foreach ($port in 8001, 8010) {
    foreach ($line in (& "$env:WINDIR\System32\netstat.exe" -ano -p tcp)) {
        if ($line -match ":$port\s+\S+\s+LISTENING\s+(\d+)\s*$") {
            Stop-ProcessTree ([int]$Matches[1])
        }
    }
}

Write-Host 'أُوقفت خدمة التحليل والموقع وعمال الطوابير (لم تُمس قاعدة MariaDB المشتركة).' -ForegroundColor Green
