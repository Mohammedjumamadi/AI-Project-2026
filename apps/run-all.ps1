# ============================================================================
#  AI Media Verifier — تشغيل الكل بنقرة واحدة
#  1) يشغّل خدمات المنصة من هذا المجلد (ويوقف أي نسخة أخرى تعمل على المنافذ نفسها)
#  2) يشغّل محاكي أندرويد، يثبّت التطبيق عليه، ويفتحه متصلًا بالمنصة
#  الاستخدام: انقر مرتين على «تشغيل الكل.bat» في جذر المشروع
# ============================================================================
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Sdk  = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { Join-Path $env:LOCALAPPDATA 'Android\Sdk' }
$Adb  = Join-Path $Sdk 'platform-tools\adb.exe'
$Emu  = Join-Path $Sdk 'emulator\emulator.exe'
$Avd  = 'aimv_phone'
$Pkg  = 'test.aimv.verifier'

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }
function Test-Site { try { Invoke-WebRequest 'http://127.0.0.1:8010/manifest.webmanifest' -UseBasicParsing -TimeoutSec 4 | Out-Null; $true } catch { $false } }

# --- 1) المنصة ---------------------------------------------------------------
# نتأكد أن الخدمات العاملة هي خدمات هذا المجلد؛ أي نسخة أخرى على المنافذ نفسها تُوقف أولًا
$mine = Get-CimInstance Win32_Process -Filter "Name = 'php.exe'" |
    Where-Object { $_.CommandLine -like "*$Root\web\artisan*serve*" }
if (-not $mine -or -not (Test-Site)) {
    Say 'تشغيل خدمات المنصة...' 'Cyan'
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'stop-aimv.ps1') | Out-Null
    Start-Process powershell -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$(Join-Path $Root 'start-aimv.ps1')`"", '-Quiet')
    $deadline = (Get-Date).AddMinutes(3)
    while (-not (Test-Site)) {
        if ((Get-Date) -gt $deadline) { throw 'لم يجهز الموقع خلال 3 دقائق. راجع logs\web.log' }
        Start-Sleep 2
    }
}
Say '  الموقع يعمل: http://127.0.0.1:8010' 'Green'

# --- 2) محاكي أندرويد --------------------------------------------------------
if (-not ((Test-Path $Adb) -and (Test-Path $Emu))) {
    Say '  محاكي أندرويد غير مثبت في Android SDK، فتُخطّيت هذه الخطوة.' 'Yellow'
    return
}
$apk = Join-Path $Root 'AIMediaVerifier.apk'
if (-not (Test-Path $apk)) { Say '  ملف APK غير مبني (apps\android\build.ps1)' 'Yellow'; return }

# تعريف الجهاز الافتراضي يُكتب مرة واحدة (هاتف 1080×2400 بنظام أندرويد 14)
$avdHome = Join-Path $env:USERPROFILE '.android\avd'
$avdDir  = Join-Path $avdHome "$Avd.avd"
if (-not (Test-Path (Join-Path $avdDir 'config.ini'))) {
    New-Item -ItemType Directory -Force $avdDir | Out-Null
    $ascii = New-Object Text.UTF8Encoding $false
    [IO.File]::WriteAllText((Join-Path $avdHome "$Avd.ini"), "avd.ini.encoding=UTF-8`npath=$avdDir`npath.rel=avd\$Avd.avd`ntarget=android-34`n", $ascii)
    $config = @(
        "AvdId=$Avd", 'avd.ini.displayname=AIMV Phone', 'PlayStore.enabled=false',
        'abi.type=x86_64', 'hw.cpu.arch=x86_64', 'hw.cpu.ncore=4', 'hw.ramSize=3072', 'vm.heapSize=256',
        'image.sysdir.1=system-images\android-34\default\x86_64\', 'tag.id=default', 'tag.display=Default Android System Image',
        'hw.lcd.width=1080', 'hw.lcd.height=2400', 'hw.lcd.density=420', 'skin.name=1080x2400', 'skin.path=_no_skin', 'showDeviceFrame=no',
        'hw.keyboard=yes', 'hw.gpu.enabled=yes', 'hw.gpu.mode=auto', 'hw.audioInput=no', 'hw.camera.back=none', 'hw.camera.front=none',
        'disk.dataPartition.size=4G', 'sdcard.size=512M', 'fastboot.forceColdBoot=no', 'hw.initialOrientation=portrait'
    )
    [IO.File]::WriteAllText((Join-Path $avdDir 'config.ini'), (($config -join "`n") + "`n"), $ascii)
}

$env:ANDROID_SDK_ROOT = $Sdk
$env:ANDROID_HOME = $Sdk
# مخرجات adb على stderr ليست أخطاء؛ نعتمد على رمز الخروج بدل إيقاف السكربت عندها
$ErrorActionPreference = 'Continue'
cmd /c "`"$Adb`" start-server >nul 2>nul"
$running = (& $Adb devices) -match '^emulator-\d+\s+device'
if (-not $running) {
    Say 'تشغيل محاكي أندرويد (الإقلاع الأول يأخذ دقيقة أو دقيقتين)...' 'Cyan'
    Start-Process $Emu -ArgumentList @('-avd', $Avd, '-netdelay', 'none', '-netspeed', 'full', '-no-boot-anim') -WindowStyle Minimized
}
& $Adb wait-for-device
$deadline = (Get-Date).AddMinutes(6)
while ((cmd /c "`"$Adb`" shell getprop sys.boot_completed 2>nul") -notmatch '1') {
    if ((Get-Date) -gt $deadline) { throw 'لم يكتمل إقلاع المحاكي خلال 6 دقائق.' }
    Start-Sleep 3
}
Say '  المحاكي يعمل' 'Green'

# أدوات أندرويد لا تفتح المسارات غير اللاتينية، فيُثبَّت الملف من نسخة مؤقتة
$tmpApk = Join-Path $env:TEMP 'AIMediaVerifier.apk'
Copy-Item $apk $tmpApk -Force
& $Adb install -r $tmpApk | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'تعذّر تثبيت التطبيق على المحاكي.' }

# 10.0.2.2 داخل المحاكي = هذا الحاسوب، فيتصل التطبيق بالمنصة مباشرة بلا وضع الهاتف
& $Adb shell am start -n "$Pkg/.MainActivity" --es server 'http://10.0.2.2:8010' | Out-Null
Say '  تطبيق أندرويد: فُتح على المحاكي ومتصل بالمنصة' 'Green'
Say ''
Say 'للإيقاف: أغلق نافذة المحاكي، ثم شغّل stop-aimv.ps1 لإيقاف خدمات المنصة.' 'DarkGray'
