# ============================================================================
#  AI Media Verifier — تشغيل كل المكوّنات ومراقبتها
#  1) قاعدة البيانات MariaDB (XAMPP) إن لم تكن تعمل
#  2) خدمة الذكاء الاصطناعي FastAPI على المنفذ 8001 (تحمّل النماذج عند البدء)
#  3) موقع Laravel على المنفذ 8010
#  4) عامل الطابور الذي ينفّذ التحليلات
#  كل مكوّن (عدا قاعدة البيانات) يعمل داخل «مشرف» مخفي يعيد تشغيله تلقائيًا إذا توقف.
#  الاستخدام:  powershell -ExecutionPolicy Bypass -File start-aimv.ps1
#  الإيقاف:    powershell -ExecutionPolicy Bypass -File stop-aimv.ps1
# ============================================================================
#  وضع الهاتف:  أضف -Lan ليستمع الموقع على الشبكة المحلية (لازم لتطبيق أندرويد)؛ بدونه يبقى على هذا الحاسوب فقط.
param([switch]$Quiet, [switch]$Lan, [switch]$AnalysisOnly, [switch]$AiOnly,
      [ValidateRange(1, 4)][int]$AnalysisWorkers = 2)

# في وضع الهاتف يستمع الموقع على كل واجهات الشبكة؛ خدمة التحليل وقاعدة البيانات تبقيان محليتين دائمًا
$WebHost = if ($Lan) { '0.0.0.0' } else { '127.0.0.1' }

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Web  = Join-Path $Root 'web'
$Ai   = Join-Path $Root 'ai-service'
$Logs = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force $Logs | Out-Null

$Php = (Get-Command php -ErrorAction SilentlyContinue).Source
if (-not $Php) { $Php = 'C:\xampp\php\php.exe' }
$Py = Join-Path $Ai '.venv\Scripts\python.exe'
$MysqlExe = 'C:\xampp\mysql\bin\mysqld.exe'
$MysqlIni = 'C:\xampp\mysql\bin\my.ini'

function Say($text, $color = 'Gray') { if (-not $Quiet) { Write-Host $text -ForegroundColor $color } }

function Test-Port([int]$Port) {
    $client = [System.Net.Sockets.TcpClient]::new()
    try {
        $connect = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
        if (-not $connect.AsyncWaitHandle.WaitOne(500)) { return $false }
        $client.EndConnect($connect)
        return $true
    } catch {
        return $false
    } finally {
        $client.Dispose()
    }
}

function Test-Supervisor([string]$Name) {
    $pidFile = Join-Path $Logs "supervisor-$Name.pid"
    if (-not (Test-Path -LiteralPath $pidFile)) { return $false }
    try {
        $process = Get-Process -Id ([int](Get-Content -LiteralPath $pidFile -Raw)) -ErrorAction Stop
        if ($process.ProcessName -match '^(powershell|pwsh)$') { return $true }
    } catch { }
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    return $false
}

# يشغّل الأمر داخل حلقة PowerShell مخفية تعيد تشغيله بعد 5 ثوانٍ إذا توقف لأي سبب
function Start-Supervised([string]$Name, [string]$Command, [int]$Port = 0) {
    if (Test-Supervisor $Name) { Say "  [$Name] يعمل مسبقًا تحت المراقبة" 'DarkGray'; return }
    if ($Port -and (Test-Port $Port)) { Say "  [$Name] المنفذ $Port مستخدم مسبقًا — أوقفه أولًا بـ stop-aimv.ps1 ليعمل تحت المراقبة" 'Yellow'; return }
    $log = Join-Path $Logs "$Name.log"
    $pidFile = Join-Path $Logs "supervisor-$Name.pid"
    $loop = "# AIMV-SUPERVISOR:$Name`n" +
            "Set-Location '$Root'`n" +
            "Set-Content -LiteralPath '$pidFile' -Value `$PID`n" +
            "try { while (`$true) { & { $Command } *>> '$log'; Add-Content '$log' ('[' + (Get-Date -Format s) + '] stopped, restarting in 5s'); Start-Sleep 5 } } finally { Remove-Item -LiteralPath '$pidFile' -Force -ErrorAction SilentlyContinue }"
    Start-Process powershell -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', $loop) | Out-Null
    Say "  [$Name] بدأ التشغيل (السجل: logs\$Name.log)" 'Green'
}

function Wait-Http([string]$Url, [int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try { Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5 | Out-Null; return $true } catch { Start-Sleep 3 }
    }
    return $false
}

$AnalysisWorkerCommand = "while (`$true) { `$client = [System.Net.Sockets.TcpClient]::new(); try { `$connect = `$client.BeginConnect('127.0.0.1', 3306, `$null, `$null); if (`$connect.AsyncWaitHandle.WaitOne(500)) { `$client.EndConnect(`$connect); break } } catch { } finally { `$client.Dispose() }; Start-Sleep 1 }; & '$Php' -d memory_limit=512M '$Web\artisan' analysis:work --timeout=900 --sleep=1 --max-time=3600"
function Start-AnalysisWorkers {
    for ($i = 1; $i -le $AnalysisWorkers; $i++) {
        Start-Supervised "queue-$i" $AnalysisWorkerCommand
    }
}
$AiServiceCommand = "`$env:AI_ENGINE_PROVIDER='local'; `$env:AI_FUSED_ENABLED='1'; `$env:NO_ALBUMENTATIONS_UPDATE='1'; `$env:HF_HUB_OFFLINE='1'; `$env:TRANSFORMERS_OFFLINE='1'; `$env:PYTHONIOENCODING='utf-8'; `$env:OMP_NUM_THREADS='4'; `$env:MKL_NUM_THREADS='4'; & '$Py' -m uvicorn app.main:app --app-dir '$Ai' --host 127.0.0.1 --port 8001"
if ($AiOnly) {
    Start-Supervised 'ai-service' $AiServiceCommand 8001
    exit
}
if ($AnalysisOnly) {
    Start-AnalysisWorkers
    exit
}

Say "`nتشغيل AI Media Verifier..." 'Cyan'

# 1) قاعدة البيانات: لا نراقبها لأنها مشتركة مع مشاريع أخرى في XAMPP، نشغّلها فقط إن كانت متوقفة
if (Test-Port 3306) {
    Say '  [mariadb] تعمل مسبقًا' 'DarkGray'
} elseif (Test-Path $MysqlExe) {
    Start-Process $MysqlExe -ArgumentList @("--defaults-file=$MysqlIni", '--standalone') -WindowStyle Hidden | Out-Null
    Say '  [mariadb] بدأ التشغيل' 'Green'
} else {
    Say "  [mariadb] لم يُعثر على $MysqlExe — شغّل MySQL من لوحة XAMPP" 'Yellow'
}

# 2) خدمة الذكاء الاصطناعي
Start-Supervised 'ai-service' $AiServiceCommand 8001

# 3) موقع Laravel
Start-Supervised 'web' "& '$Php' -d upload_max_filesize=128M -d post_max_size=130M -d memory_limit=512M '$Web\artisan' serve --host=$WebHost --port=8010" 8010

# 4) عامل الطابور (ينتظر قاعدة البيانات قبل البدء حتى لا يفشل فورًا)
Start-AnalysisWorkers

# التحقق
Say "`nانتظار جاهزية الخدمات (تحميل النماذج قد يستغرق دقيقة أو دقيقتين في أول مرة)..." 'Cyan'
$aiOk  = Wait-Http 'http://127.0.0.1:8001/health' 240
$webOk = Wait-Http 'http://127.0.0.1:8010/up' 60
$dbOk  = Test-Port 3306
$lanIp = if ($Lan) {
    Get-NetIPAddress -AddressFamily IPv4 |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        Select-Object -First 1 -ExpandProperty IPAddress
}

Say ''
Say ("  قاعدة البيانات   : " + ($(if ($dbOk) { 'تعمل' } else { 'متوقفة' })))  $(if ($dbOk) { 'Green' } else { 'Red' })
Say ("  خدمة التحليل    : " + ($(if ($aiOk) { 'تعمل  http://127.0.0.1:8001' } else { 'لم تجهز بعد — راجع logs\ai-service.log' }))) $(if ($aiOk) { 'Green' } else { 'Yellow' })
Say ("  الموقع          : " + ($(if ($webOk) { 'يعمل  http://127.0.0.1:8010' } else { 'لم يجهز بعد — راجع logs\web.log' }))) $(if ($webOk) { 'Green' } else { 'Yellow' })
Say ''
if ($Lan) {
    Say ("  عنوان الهاتف    : " + $(if ($lanIp) { "http://${lanIp}:8010  (أدخله في تطبيق أندرويد؛ الهاتف والحاسوب على الشبكة نفسها)" } else { 'لم يُعثر على عنوان شبكة محلية — تأكد من اتصال Wi-Fi' })) 'Cyan'
    Say '  إن لم يتصل الهاتف، اسمح لـ PHP بالمرور في جدار حماية ويندوز (شبكة خاصة).' 'DarkGray'
    Say ''
}
