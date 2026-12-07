# ============================================================================
#  AI Media Verifier — بناء تطبيق أندرويد (APK) بلا Gradle ولا Android Studio
#  المتطلبات: JDK 8 أو أحدث، وفي مجلد Android SDK: build-tools\30.0.3 و platforms\android-30
#  الاستخدام:  powershell -ExecutionPolicy Bypass -File apps\android\build.ps1 [-Server http://192.168.1.10:8010]
#  الناتج:     AIMediaVerifier.apk في جذر المشروع، ونسخة في web\public\downloads لتنزيلها من المنصة نفسها
# ============================================================================
param([string]$Server = '')

$ErrorActionPreference = 'Stop'
$App   = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root  = Split-Path -Parent (Split-Path -Parent $App)
$Sdk   = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { Join-Path $env:LOCALAPPDATA 'Android\Sdk' }
$Tools = Join-Path $Sdk 'build-tools\30.0.3'
$Jar   = Join-Path $Sdk 'platforms\android-30\android.jar'
$Jdk   = if ($env:JAVA_HOME) { Join-Path $env:JAVA_HOME 'bin' } else { Split-Path (Get-Command javac).Source }
# أدوات أندرويد لا تفتح المسارات غير اللاتينية، فيُنسخ المصدر إلى مجلد مؤقت بمسار لاتيني ويُبنى هناك
$Src   = $App
$App   = Join-Path $env:TEMP 'aimv-android-build'
$Out   = Join-Path $App 'build'

foreach ($need in @($Tools, $Jar, (Join-Path $Jdk 'javac.exe'))) {
    if (-not (Test-Path $need)) { throw "غير موجود: $need" }
}

function Run([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "فشل: $(Split-Path -Leaf $Exe) (رمز $LASTEXITCODE)" }
}

# العنوان الافتراضي الذي يظهر في شاشة الاتصال: عنوان هذا الحاسوب على الشبكة المحلية (يستطيع المستخدم تغييره في الهاتف)
if (-not $Server) {
    $ip = Get-NetIPAddress -AddressFamily IPv4 |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } |
        Select-Object -First 1 -ExpandProperty IPAddress
    $Server = if ($ip) { "http://${ip}:8010" } else { 'http://192.168.1.10:8010' }
}

if (Test-Path $App) { Remove-Item -LiteralPath $App -Recurse -Force }
New-Item -ItemType Directory -Force $App | Out-Null
Copy-Item (Join-Path $Src 'res'), (Join-Path $Src 'src'), (Join-Path $Src 'AndroidManifest.xml') $App -Recurse -Force
New-Item -ItemType Directory -Force (Join-Path $Out 'gen'), (Join-Path $Out 'classes'), (Join-Path $Out 'dex') | Out-Null

# 1) أيقونة التطبيق من أيقونة المنصة
$mipmap = Join-Path $App 'res\mipmap-xxxhdpi'
New-Item -ItemType Directory -Force $mipmap | Out-Null
Copy-Item (Join-Path $Root 'web\public\icons\icon-192.png') (Join-Path $mipmap 'ic_launcher.png') -Force

# 2) العنوان الافتراضي
$pkgDir = Join-Path $Out 'gen\test\aimv\verifier'
New-Item -ItemType Directory -Force $pkgDir | Out-Null
[IO.File]::WriteAllText((Join-Path $pkgDir 'BuildDefaults.java'),
    "package test.aimv.verifier;`n`nfinal class BuildDefaults {`n    static final String SERVER = `"$Server`";`n}`n")

# 3) الموارد
Run (Join-Path $Tools 'aapt2.exe') @('compile', '--dir', (Join-Path $App 'res'), '-o', (Join-Path $Out 'res.zip'))
Run (Join-Path $Tools 'aapt2.exe') @('link', '-o', (Join-Path $Out 'base.apk'), '-I', $Jar,
    '--manifest', (Join-Path $App 'AndroidManifest.xml'), '--java', (Join-Path $Out 'gen'), (Join-Path $Out 'res.zip'))

# 4) الترجمة إلى bytecode ثم إلى DEX
$sources = @(Get-ChildItem (Join-Path $App 'src'), (Join-Path $Out 'gen') -Recurse -Filter *.java | ForEach-Object FullName)
Run (Join-Path $Jdk 'javac.exe') (@('-encoding', 'UTF-8', '-source', '8', '-target', '8', '-nowarn', '-Xlint:-options',
    '-bootclasspath', $Jar, '-d', (Join-Path $Out 'classes')) + $sources)

$classes = @(Get-ChildItem (Join-Path $Out 'classes') -Recurse -Filter *.class | ForEach-Object FullName)
Run (Join-Path $Jdk 'java.exe') (@('-cp', (Join-Path $Tools 'lib\d8.jar'), 'com.android.tools.r8.D8', '--release',
    '--lib', $Jar, '--min-api', '23', '--output', (Join-Path $Out 'dex')) + $classes)

# 5) إضافة classes.dex إلى الحزمة، ثم المحاذاة والتوقيع
Copy-Item (Join-Path $Out 'base.apk') (Join-Path $Out 'unsigned.apk') -Force
Push-Location (Join-Path $Out 'dex')
try { Run (Join-Path $Jdk 'jar.exe') @('uf', (Join-Path $Out 'unsigned.apk'), 'classes.dex') } finally { Pop-Location }
Run (Join-Path $Tools 'zipalign.exe') @('-f', '-p', '4', (Join-Path $Out 'unsigned.apk'), (Join-Path $Out 'aligned.apk'))

# مفتاح توقيع تجريبي محلي (ليس مفتاح نشر في المتاجر)
$keystore = Join-Path $env:LOCALAPPDATA ("Android" + [IO.Path]::DirectorySeparatorChar + "aimv-debug.keystore")
if (-not (Test-Path $keystore)) {
    Run (Join-Path $Jdk 'keytool.exe') @('-genkeypair', '-keystore', $keystore, '-storepass', 'android', '-keypass', 'android',
        '-alias', 'aimvdebug', '-keyalg', 'RSA', '-keysize', '2048', '-validity', '10000', '-dname', 'CN=AI Media Verifier Debug, O=AIMV, C=LY')
}

$apk = Join-Path $Root 'AIMediaVerifier.apk'
$signed = Join-Path $Out 'AIMediaVerifier.apk'
Run (Join-Path $Jdk 'java.exe') @('-jar', (Join-Path $Tools 'lib\apksigner.jar'), 'sign', '--ks', $keystore,
    '--ks-pass', 'pass:android', '--key-pass', 'pass:android', '--ks-key-alias', 'aimvdebug', '--out', $signed, (Join-Path $Out 'aligned.apk'))
Run (Join-Path $Jdk 'java.exe') @('-jar', (Join-Path $Tools 'lib\apksigner.jar'), 'verify', '--min-sdk-version', '23', $signed)
Copy-Item $signed $apk -Force

$downloads = Join-Path $Root 'web\public\downloads'
New-Item -ItemType Directory -Force $downloads | Out-Null
Copy-Item $apk (Join-Path $downloads 'AIMediaVerifier.apk') -Force

Write-Host ("تم البناء: {0} ({1:N0} KB) — العنوان الافتراضي: {2}" -f $apk, ((Get-Item $apk).Length / 1KB), $Server) -ForegroundColor Green
