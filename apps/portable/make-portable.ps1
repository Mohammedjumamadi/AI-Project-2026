# ============================================================================
#  AI Media Verifier — بناء النسخة المحمولة
#  يجمع في مجلد واحد كل ما تحتاجه المنصة لتعمل على حاسوب ويندوز آخر دون تثبيت شيء:
#  PHP، بايثون ومكتباته، FFmpeg، نماذج الذكاء الاصطناعي، قاعدة بيانات SQLite جاهزة،
#  تطبيق أندرويد، ومحاكي أندرويد (اختياري). ثم يضغط المجلد في ملف ZIP.
#  الاستخدام:  powershell -ExecutionPolicy Bypass -File apps\portable\make-portable.ps1 [-Dest C:\AIMV-Portable] [-NoEmulator] [-NoZip]
# ============================================================================
param(
    [string]$Dest = (Join-Path $env:USERPROFILE 'AIMV-Portable'),
    [switch]$NoEmulator,
    [switch]$NoZip
)

$ErrorActionPreference = 'Stop'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent (Split-Path -Parent $Here)
$Rt   = Join-Path $Dest 'runtime'

function Say($text, $color = 'Cyan') { Write-Host $text -ForegroundColor $color }
function Copy-Tree([string]$From, [string]$To, [string[]]$ExcludeDirs = @(), [string[]]$ExcludeFiles = @(), [string[]]$Files = @()) {
    $arguments = @($From, $To) + $Files + @('/E', '/R:1', '/W:1', '/MT:16', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/XJ')
    if ($ExcludeDirs.Count) { $arguments += @('/XD') + $ExcludeDirs }
    if ($ExcludeFiles.Count) { $arguments += @('/XF') + $ExcludeFiles }
    & robocopy @arguments | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "فشل النسخ: $From (رمز $LASTEXITCODE)" }
}

if ($Dest -match '[^\x20-\x7E]') { throw 'اختر مسارًا بأحرف إنجليزية فقط للنسخة المحمولة.' }
if (Test-Path $Dest) { throw "المجلد موجود مسبقًا: $Dest — احذفه أو اختر مسارًا آخر بـ -Dest." }
New-Item -ItemType Directory -Force $Dest, $Rt | Out-Null

# --- 1) المنصة ---------------------------------------------------------------
Say '1/8 نسخ المنصة (Laravel)...'
$web = Join-Path $Root 'web'
Copy-Tree $web (Join-Path $Dest 'web') `
    -ExcludeDirs @((Join-Path $web 'node_modules'), (Join-Path $web 'storage'), (Join-Path $web '.git'), (Join-Path $web 'tests')) `
    -ExcludeFiles @('.env', 'database.sqlite', '*.log', '.phpunit.result.cache')
# مجلد التخزين يبدأ فارغًا: لا تُنقل ملفات المستخدمين المرفوعة ولا جلساتهم
foreach ($dir in 'app\private', 'app\public', 'framework\cache\data', 'framework\sessions', 'framework\views', 'framework\testing', 'logs') {
    New-Item -ItemType Directory -Force (Join-Path $Dest "web\storage\$dir") | Out-Null
}
Get-ChildItem (Join-Path $Dest 'web\bootstrap\cache') -Filter *.php -ErrorAction SilentlyContinue | Remove-Item -Force

Say '2/8 نسخ خدمة التحليل...'
$ai = Join-Path $Root 'ai-service'
Copy-Tree $ai (Join-Path $Dest 'ai-service') `
    -ExcludeDirs @((Join-Path $ai '.venv'), '__pycache__', '.pytest_cache', (Join-Path $ai 'tests')) -ExcludeFiles @('.env')

# --- 2) PHP -------------------------------------------------------------------
Say '3/8 نسخ PHP...'
$phpHome = Split-Path (Get-Command php).Source
& robocopy $phpHome (Join-Path $Rt 'php') php.exe *.dll license.txt /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
Copy-Tree (Join-Path $phpHome 'ext') (Join-Path $Rt 'php\ext')
# مكتبات Visual C++ التي يحتاجها PHP وبايثون تُوضع بجانب الملفات التنفيذية، فلا يلزم تثبيتها في الجهاز الآخر
foreach ($dll in 'vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll') {
    Copy-Item (Join-Path $env:SystemRoot "System32\$dll") (Join-Path $Rt 'php') -Force
}
$ini = @(
    '; إعداد PHP للنسخة المحمولة. مسار الإضافات يُمرَّر عند التشغيل لأنه يتغير بتغيّر مكان المجلد',
    'memory_limit=512M', 'post_max_size=130M', 'upload_max_filesize=128M', 'max_execution_time=180', 'max_file_uploads=20',
    'display_errors=Off', 'log_errors=On', 'default_charset="UTF-8"', 'date.timezone=UTC',
    'extension=bz2', 'extension=curl', 'extension=fileinfo', 'extension=gd', 'extension=mbstring', 'extension=exif',
    'extension=openssl', 'extension=pdo_sqlite', 'extension=sqlite3', 'extension=zip'
)
[IO.File]::WriteAllText((Join-Path $Rt 'php\php.ini'), (($ini -join "`r`n") + "`r`n"), (New-Object Text.UTF8Encoding $false))

# --- 3) بايثون ----------------------------------------------------------------
Say '4/8 نسخ بايثون ومكتبات الذكاء الاصطناعي (الأكبر حجمًا)...'
$venv = Join-Path $ai '.venv'
$pyHome = ((Get-Content (Join-Path $venv 'pyvenv.cfg')) -match '^home\s*=') -replace '^home\s*=\s*', '' | Select-Object -First 1
if (-not (Test-Path (Join-Path $pyHome 'python.exe'))) { throw "لم يُعثر على بايثون الأساسي: $pyHome" }
Copy-Tree $pyHome (Join-Path $Rt 'python') -ExcludeDirs @(
    (Join-Path $pyHome 'Doc'), (Join-Path $pyHome 'tcl'), (Join-Path $pyHome 'Scripts'), (Join-Path $pyHome 'include'), (Join-Path $pyHome 'libs'),
    (Join-Path $pyHome 'share'), (Join-Path $pyHome 'Lib\site-packages'), (Join-Path $pyHome 'Lib\test'), (Join-Path $pyHome 'Lib\idlelib'),
    (Join-Path $pyHome 'Lib\tkinter'), (Join-Path $pyHome 'Lib\turtledemo'), '__pycache__')
Copy-Tree (Join-Path $venv 'Lib\site-packages') (Join-Path $Rt 'python\Lib\site-packages') -ExcludeDirs @('__pycache__')

# --- 4) FFmpeg ----------------------------------------------------------------
Say '5/8 نسخ FFmpeg والنماذج...'
$ffmpeg = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
if (-not $ffmpeg) {
    $ffmpeg = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages') -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
}
if (-not $ffmpeg) { throw 'لم يُعثر على FFmpeg في هذا الجهاز.' }
New-Item -ItemType Directory -Force (Join-Path $Rt 'ffmpeg') | Out-Null
Copy-Item $ffmpeg, (Join-Path (Split-Path $ffmpeg) 'ffprobe.exe') (Join-Path $Rt 'ffmpeg') -Force

# --- 5) النماذج ---------------------------------------------------------------
# فقط النماذج التي تستخدمها الخدمة فعلًا (من registry.py)، بصيغة مخزن Hugging Face نفسها لتُحمَّل بلا إنترنت
$hub = if ($env:HF_HOME) { Join-Path $env:HF_HOME 'hub' } else { Join-Path $env:USERPROFILE '.cache\huggingface\hub' }
$ids = [regex]::Matches((Get-Content (Join-Path $ai 'app\registry.py') -Raw), 'hf_id="([^"]+)"') | ForEach-Object { $_.Groups[1].Value }
foreach ($id in $ids) {
    $name = 'models--' + ($id -replace '/', '--')
    $from = Join-Path $hub $name
    if (-not (Test-Path $from)) { throw "النموذج غير موجود في المخزن المحلي: $id" }
    # مجلد blobs يكرّر محتوى snapshots، فيُستثنى
    Copy-Tree $from (Join-Path $Dest "models\hub\$name") -ExcludeDirs @((Join-Path $from 'blobs'))
}

# --- 6) أندرويد ---------------------------------------------------------------
Say '6/8 نسخ تطبيق أندرويد والمحاكي...'
New-Item -ItemType Directory -Force (Join-Path $Dest 'android') | Out-Null
Copy-Item (Join-Path $Root 'AIMediaVerifier.apk') (Join-Path $Dest 'android') -Force
$sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { Join-Path $env:LOCALAPPDATA 'Android\Sdk' }
$image = 'system-images\android-34\default\x86_64'
if (-not $NoEmulator -and (Test-Path (Join-Path $sdk 'emulator\emulator.exe')) -and (Test-Path (Join-Path $sdk $image))) {
    foreach ($part in 'emulator', 'platform-tools', $image) { Copy-Tree (Join-Path $sdk $part) (Join-Path $Rt "android-sdk\$part") }
} else {
    Say '    (بدون محاكي: يُستخدم التطبيق على هاتف حقيقي)' 'DarkGray'
}

# --- 7) الإعداد وقاعدة البيانات ----------------------------------------------
Say '7/8 إنشاء الإعدادات وقاعدة البيانات...'
$random = New-Object Security.Cryptography.RNGCryptoServiceProvider
$bytes = New-Object byte[] 32; $random.GetBytes($bytes); $appKey = 'base64:' + [Convert]::ToBase64String($bytes)
$random.GetBytes($bytes); $aiKey = -join ($bytes | ForEach-Object { $_.ToString('x2') })
$plain = New-Object Text.UTF8Encoding $false
$envLines = @(
    'APP_NAME="AI Media Verifier"', 'APP_ENV=local', "APP_KEY=$appKey", 'APP_DEBUG=false', 'APP_URL=http://127.0.0.1:8010',
    'APP_LOCALE=ar', 'APP_FALLBACK_LOCALE=en', 'APP_FAKER_LOCALE=ar_SA', 'APP_MAINTENANCE_DRIVER=file', 'BCRYPT_ROUNDS=12',
    'LOG_CHANNEL=stack', 'LOG_STACK=single', 'LOG_DEPRECATIONS_CHANNEL=null', 'LOG_LEVEL=warning',
    '# قاعدة بيانات SQLite داخل المجلد: لا تحتاج خادم قواعد بيانات', 'DB_CONNECTION=sqlite',
    '# الموقع وعامل الطابور يكتبان في القاعدة معًا: وضع WAL ومهلة انتظار للقفل بدل الفشل الفوري',
    'DB_BUSY_TIMEOUT=20000', 'DB_JOURNAL_MODE=wal', 'DB_SYNCHRONOUS=normal', 'DB_TRANSACTION_MODE=IMMEDIATE',
    'SESSION_DRIVER=database', 'SESSION_LIFETIME=120', 'SESSION_ENCRYPT=false', 'SESSION_PATH=/', 'SESSION_DOMAIN=null',
    'BROADCAST_CONNECTION=log', 'FILESYSTEM_DISK=local', 'QUEUE_CONNECTION=database', 'DB_QUEUE_RETRY_AFTER=960', 'CACHE_STORE=database',
    'MAIL_MAILER=log', 'MAIL_FROM_ADDRESS="no-reply@aimediaverifier.test"', 'MAIL_FROM_NAME="${APP_NAME}"',
    'AI_SERVICE_URL=http://127.0.0.1:8001', "AI_SERVICE_KEY=$aiKey", 'AI_SERVICE_TIMEOUT=300', 'UPLOAD_MAX_MB=100', 'RETENTION_DAYS=30'
)
[IO.File]::WriteAllText((Join-Path $Dest 'web\.env'), (($envLines -join "`n") + "`n"), $plain)
[IO.File]::WriteAllText((Join-Path $Dest 'ai-service\.env'), "AI_SERVICE_KEY=$aiKey`nAI_DEVICE=cpu`nAI_PRELOAD=1`n", $plain)

# تُنشأ القاعدة بـ PHP المحمول نفسه وببيئة نظيفة، فيكون هذا أول اختبار للحزمة
$php = Join-Path $Rt 'php\php.exe'
$savedPath = $env:PATH
$env:PATH = (Join-Path $Rt 'php') + ';' + $env:SystemRoot + '\System32;' + $env:SystemRoot
$env:PHPRC = Join-Path $Rt 'php'
$ext = 'extension_dir=' + (Join-Path $Rt 'php\ext')
[IO.File]::WriteAllBytes((Join-Path $Dest 'web\database\database.sqlite'), [byte[]]@())
Push-Location (Join-Path $Dest 'web')
try {
    & $php -d $ext artisan migrate --seed --force --no-interaction | Select-Object -Last 3
    if ($LASTEXITCODE -ne 0) { throw 'فشل إنشاء قاعدة البيانات بـ PHP المحمول.' }
    # مقاييس التقييم الحقيقية (إن وُجدت) تُستورد لتظهر في لوحة المدير وصفحة «عن المنصة»
    Get-ChildItem (Join-Path $Root 'evaluation\results') -Filter *.json -ErrorAction SilentlyContinue | ForEach-Object {
        & $php -d $ext artisan evaluation:import $_.FullName 2>&1 | Out-Null
    }
    foreach ($command in 'config:clear', 'route:clear', 'view:clear', 'cache:clear') { & $php -d $ext artisan $command | Out-Null }
} finally {
    Pop-Location
    $env:PATH = $savedPath
    Remove-Item Env:PHPRC -ErrorAction SilentlyContinue
}

# --- 8) ملفات التشغيل --------------------------------------------------------
Copy-Item (Join-Path $Here 'portable.ps1') $Rt -Force
# أسماء إنجليزية مرقّمة: أدوات الضغط وفك الضغط لا تتعامل كلها مع الأسماء العربية بسلامة
$launchers = @{ '1-Start-Platform' = 'start'; '2-Start-Platform-and-App' = 'app'; '3-Start-for-Phone' = 'phone'; '4-Stop' = 'stop' }
foreach ($name in $launchers.Keys) {
    $bat = "@echo off`r`nchcp 65001 >nul`r`ntitle AI Media Verifier`r`npowershell -NoProfile -ExecutionPolicy Bypass -File `"%~dp0runtime\portable.ps1`" -Mode $($launchers[$name])`r`necho.`r`npause`r`n"
    [IO.File]::WriteAllText((Join-Path $Dest "$name.bat"), $bat, $plain)
}
[IO.File]::WriteAllText((Join-Path $Dest 'README-AR.txt'), [IO.File]::ReadAllText((Join-Path $Here 'README-portable.txt'), [Text.Encoding]::UTF8).Replace("`r`n", "`n").Replace("`n", "`r`n"), (New-Object Text.UTF8Encoding $true))
Copy-Item (Join-Path $Root 'docs') (Join-Path $Dest 'docs') -Recurse -Force

$size = (Get-ChildItem $Dest -Recurse -File | Measure-Object Length -Sum).Sum
Say ("المجلد جاهز: {0} ({1:N1} GB)" -f $Dest, ($size / 1GB)) 'Green'

if (-not $NoZip) {
    Say '8/8 ضغط المجلد (يأخذ عدة دقائق)...'
    $zip = "$Dest.zip"
    if (Test-Path $zip) { Remove-Item -LiteralPath $zip -Force }
    Push-Location (Split-Path $Dest)
    try { & tar.exe -a -c -f $zip (Split-Path -Leaf $Dest) } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw 'فشل الضغط.' }
    Say ("الملف المضغوط: {0} ({1:N1} GB)" -f $zip, ((Get-Item $zip).Length / 1GB)) 'Green'
}
