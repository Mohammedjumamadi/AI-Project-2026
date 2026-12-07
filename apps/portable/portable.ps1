# ============================================================================
#  AI Media Verifier — النسخة المحمولة
#  تشغّل المنصة من هذا المجلد وحده: PHP وبايثون والنماذج وFFmpeg وقاعدة البيانات كلها داخله،
#  ولا تحتاج تثبيت أي برنامج ولا اتصالًا بالإنترنت.
#  الأوضاع:  start = المنصة فقط   |  phone = المنصة مرئية للهاتف على الشبكة المحلية
#            app   = المنصة + محاكي أندرويد وعليه التطبيق   |  stop = إيقاف كل شيء
# ============================================================================
param([ValidateSet('start', 'phone', 'app', 'stop')][string]$Mode = 'start')

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Rt   = Join-Path $Root 'runtime'
$Web  = Join-Path $Root 'web'
$Ai   = Join-Path $Root 'ai-service'
$Logs = Join-Path $Root 'logs'
$Php  = Join-Path $Rt 'php\php.exe'
$Py   = Join-Path $Rt 'python\python.exe'
$Sdk  = Join-Path $Rt 'android-sdk'
$Site = 'http://127.0.0.1:8010'

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }
function Test-Port([int]$Port) { [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) }
function Test-Url([string]$Url) { try { Invoke-WebRequest $Url -UseBasicParsing -TimeoutSec 4 | Out-Null; $true } catch { $false } }
function Wait-Url([string]$Url, [int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while (-not (Test-Url $Url)) { if ((Get-Date) -gt $deadline) { return $false }; Start-Sleep 2 }
    return $true
}

# كل عملية شغّلناها مصدرها مجلد runtime داخل هذه النسخة، فنوقفها بمسار ملفها التنفيذي (مع توابعها)
function Stop-All {
    $mine = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($Rt, [StringComparison]::OrdinalIgnoreCase) }
    foreach ($p in $mine) { cmd /c "taskkill /PID $($p.ProcessId) /T /F >nul 2>nul" }
    return @($mine).Count
}

if ($Mode -eq 'stop') {
    $n = Stop-All
    Say "أُوقفت المنصة ($n عملية)." 'Green'
    return
}

# --- فحوص قبل التشغيل --------------------------------------------------------
foreach ($need in @($Php, $Py, (Join-Path $Web 'artisan'), (Join-Path $Ai 'app\main.py'))) {
    if (-not (Test-Path $need)) { throw "ملف ناقص في النسخة المحمولة: $need — أعد فك الضغط كاملًا." }
}
if (-not [Environment]::Is64BitOperatingSystem) { throw 'هذه النسخة تتطلب ويندوز 64-بت.' }
$asciiPath = $Root -notmatch '[^\x20-\x7E]'

# بيئة نظيفة: لا نعتمد على أي PHP أو بايثون مثبت في الجهاز
$env:PATH = (Join-Path $Rt 'ffmpeg') + ';' + (Join-Path $Rt 'php') + ';' + (Join-Path $Rt 'python') + ';' + $env:SystemRoot + '\System32;' + $env:SystemRoot + ';' + $env:SystemRoot + '\System32\WindowsPowerShell\v1.0'
$env:PHPRC = Join-Path $Rt 'php'
$env:PHP_INI_SCAN_DIR = ''
$env:PYTHONHOME = ''
$env:PYTHONPATH = ''
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONUTF8 = '1'
$env:HF_HOME = Join-Path $Root 'models'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:FFPROBE_PATH = Join-Path $Rt 'ffmpeg\ffprobe.exe'
Remove-Item Env:PYTHONHOME, Env:PYTHONPATH -ErrorAction SilentlyContinue
$phpBase = '-d extension_dir="' + (Join-Path $Rt 'php\ext') + '"'

New-Item -ItemType Directory -Force $Logs | Out-Null
function Start-Part([string]$Name, [string]$Exe, [string]$Arguments, [string]$WorkDir) {
    $out = Join-Path $Logs "$Name.log"
    Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $WorkDir -WindowStyle Hidden `
        -RedirectStandardOutput $out -RedirectStandardError (Join-Path $Logs "$Name.err.log") | Out-Null
}

# --- المنصة ------------------------------------------------------------------
$bind = if ($Mode -eq 'phone') { '0.0.0.0' } else { '127.0.0.1' }
$alreadyUp = Test-Url "$Site/manifest.webmanifest"
if ($alreadyUp -and $Mode -eq 'phone') {
    # وضع الهاتف يحتاج إعادة ربط المنفذ على الشبكة المحلية
    Stop-All | Out-Null
    Start-Sleep 2
    $alreadyUp = $false
}

if (-not $alreadyUp) {
    foreach ($port in 8010, 8001) {
        if (Test-Port $port) { throw "المنفذ $port مستخدم من برنامج آخر على هذا الجهاز. أغلقه ثم أعد المحاولة." }
    }
    Say 'تشغيل AI Media Verifier...' 'Cyan'

    Start-Part 'ai-service' $Py ('-m uvicorn app.main:app --app-dir "' + $Ai + '" --host 127.0.0.1 --port 8001') $Ai
    $router = Join-Path $Web 'vendor\laravel\framework\src\Illuminate\Foundation\resources\server.php'
    Start-Part 'web' $Php ($phpBase + ' -S ' + $bind + ':8010 -t "' + (Join-Path $Web 'public') + '" "' + $router + '"') (Join-Path $Web 'public')
    Start-Part 'queue' $Php ($phpBase + ' artisan queue:work --queue=analysis,default --timeout=900 --sleep=2') $Web

    if (-not (Wait-Url "$Site/up" 90)) { throw 'لم يبدأ الموقع. راجع logs\web.err.log' }
    Say "  الموقع يعمل: $Site" 'Green'
    Say '  تحميل نماذج الذكاء الاصطناعي (دقيقة أو دقيقتان في أول تشغيل)...' 'DarkGray'
    if (Wait-Url 'http://127.0.0.1:8001/health' 300) { Say '  خدمة التحليل تعمل' 'Green' }
    else { Say '  خدمة التحليل لم تجهز بعد — راجع logs\ai-service.err.log' 'Yellow' }
} else {
    Say "المنصة تعمل مسبقًا: $Site" 'Green'
}

if ($Mode -eq 'phone') {
    $ip = Get-NetIPAddress -AddressFamily IPv4 |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        Select-Object -First 1 -ExpandProperty IPAddress
    Say ''
    if ($ip) { Say "  عنوان الهاتف: http://${ip}:8010  (أدخله في تطبيق أندرويد؛ الهاتف والحاسوب على شبكة Wi-Fi نفسها)" 'Cyan' }
    else { Say '  لم يُعثر على عنوان شبكة محلية — تأكد من اتصال Wi-Fi.' 'Yellow' }
    Say '  ملف التطبيق: android\AIMediaVerifier.apk — وإن لم يتصل الهاتف فاسمح لـ php.exe في جدار حماية ويندوز.' 'DarkGray'
}

if ($Mode -ne 'app') {
    Start-Process $Site
    Say ''
    Say 'فُتحت المنصة في المتصفح. للإيقاف شغّل 4-Stop.bat.' 'DarkGray'
    return
}

# --- تطبيق أندرويد على المحاكي ------------------------------------------------
$Adb = Join-Path $Sdk 'platform-tools\adb.exe'
$Emu = Join-Path $Sdk 'emulator\emulator.exe'
$Apk = Join-Path $Root 'android\AIMediaVerifier.apk'
if (-not ((Test-Path $Adb) -and (Test-Path $Emu) -and (Test-Path $Apk))) {
    Say 'هذه النسخة لا تحتوي محاكي أندرويد. استخدم 3-Start-for-Phone.bat مع هاتف حقيقي.' 'Yellow'
    Start-Process $Site
    return
}
if (-not $asciiPath) {
    Say 'محاكي أندرويد لا يعمل من مسار فيه أحرف غير إنجليزية. انقل المجلد إلى مسار مثل C:\AIMV ثم أعد المحاولة.' 'Yellow'
    Start-Process $Site
    return
}

$env:ANDROID_SDK_ROOT = $Sdk
$env:ANDROID_HOME = $Sdk
$env:ANDROID_AVD_HOME = Join-Path $Rt 'avd'
$ErrorActionPreference = 'Continue'   # مخرجات أدوات أندرويد على stderr ليست أخطاء

$accel = (cmd /c "`"$Emu`" -accel-check 2>&1") -join ' '
if ($accel -notmatch 'is installed and usable|accel:\s*0') {
    Say 'هذا الجهاز لا يوفّر تسريع المحاكاة (Windows Hypervisor Platform)، فلن يعمل محاكي أندرويد عليه.' 'Yellow'
    Say 'فعّله من «تشغيل ميزات ويندوز أو إيقافها» ثم أعد التشغيل، أو استخدم هاتفًا حقيقيًا عبر 3-Start-for-Phone.bat.' 'Yellow'
    Start-Process $Site
    return
}

# تعريف الجهاز الافتراضي يُكتب عند كل تشغيل لأن مساره يتغير بتغيّر مكان المجلد
$avd = 'aimv_phone'
$avdDir = Join-Path $env:ANDROID_AVD_HOME "$avd.avd"
New-Item -ItemType Directory -Force $avdDir | Out-Null
$plain = New-Object Text.UTF8Encoding $false
[IO.File]::WriteAllText((Join-Path $env:ANDROID_AVD_HOME "$avd.ini"), "avd.ini.encoding=UTF-8`npath=$avdDir`ntarget=android-34`n", $plain)
if (-not (Test-Path (Join-Path $avdDir 'config.ini'))) {
    $config = @(
        "AvdId=$avd", 'avd.ini.displayname=AIMV Phone', 'PlayStore.enabled=false',
        'abi.type=x86_64', 'hw.cpu.arch=x86_64', 'hw.cpu.ncore=4', 'hw.ramSize=3072', 'vm.heapSize=256',
        'image.sysdir.1=system-images\android-34\default\x86_64\', 'tag.id=default', 'tag.display=Default Android System Image',
        'hw.lcd.width=1080', 'hw.lcd.height=2400', 'hw.lcd.density=420', 'skin.name=1080x2400', 'skin.path=_no_skin', 'showDeviceFrame=no',
        'hw.keyboard=yes', 'hw.gpu.enabled=yes', 'hw.gpu.mode=auto', 'hw.audioInput=no', 'hw.camera.back=none', 'hw.camera.front=none',
        'disk.dataPartition.size=4G', 'sdcard.size=512M', 'fastboot.forceColdBoot=no', 'hw.initialOrientation=portrait'
    )
    [IO.File]::WriteAllText((Join-Path $avdDir 'config.ini'), (($config -join "`n") + "`n"), $plain)
}

cmd /c "`"$Adb`" start-server >nul 2>nul"
if (-not ((cmd /c "`"$Adb`" devices 2>nul") -match '^emulator-\d+\s+device')) {
    Say 'تشغيل محاكي أندرويد (الإقلاع الأول يأخذ دقيقة أو دقيقتين)...' 'Cyan'
    Start-Process $Emu -ArgumentList "-avd $avd -netdelay none -netspeed full -no-boot-anim" -WindowStyle Minimized
}
$deadline = (Get-Date).AddMinutes(8)
while (((cmd /c "`"$Adb`" shell getprop sys.boot_completed 2>nul") -join '') -notmatch '1') {
    if ((Get-Date) -gt $deadline) { Say 'لم يكتمل إقلاع المحاكي خلال 8 دقائق.' 'Yellow'; Start-Process $Site; return }
    Start-Sleep 3
}
Say '  المحاكي يعمل' 'Green'

cmd /c "`"$Adb`" install -r `"$Apk`" >nul 2>nul"
if ($LASTEXITCODE -ne 0) { Say '  تعذّر تثبيت التطبيق على المحاكي.' 'Yellow'; return }
# داخل المحاكي، 10.0.2.2 هو هذا الحاسوب نفسه
cmd /c "`"$Adb`" shell am start -n test.aimv.verifier/.MainActivity --es server http://10.0.2.2:8010 >nul 2>nul"
Say '  تطبيق أندرويد: فُتح على المحاكي ومتصل بالمنصة' 'Green'
Say ''
Say 'للإيقاف: أغلق نافذة المحاكي ثم شغّل 4-Stop.bat.' 'DarkGray'
