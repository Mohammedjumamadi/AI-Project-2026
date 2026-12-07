$ErrorActionPreference='Stop'
$root='C:\Users\Mohamed Alabani\OneDrive\Desktop\Color Help – Color Vision Assistance Website'
$utf=[Text.UTF8Encoding]::new($false)
$p=Join-Path $root 'app/Models/User.php'
$c=[IO.File]::ReadAllText($p).Replace('    protected $fillable = [',"    protected `$attributes = ['active' => true, 'role' => 'user'];`n`n    protected `$fillable = [")
[IO.File]::WriteAllText($p,$c,$utf)
$p=Join-Path $root 'tests/Feature/ExampleTest.php'
$c=[IO.File]::ReadAllText($p).Replace('class ExampleTest extends TestCase','class ExampleTest extends TestCase').Replace("    /**`n", "    /**`n")
$c=$c.Replace('        $response = $this->get', '        $this->artisan("migrate");' + "`n" + '        $this->seed();' + "`n" + '        $response = $this->get')
[IO.File]::WriteAllText($p,$c,$utf)
foreach($name in @('.env','.env.example')){
 $p=Join-Path $root $name
 $c=[IO.File]::ReadAllText($p)
 $c=$c -replace '(?m)^APP_NAME=.*$','APP_NAME="Color Help"' -replace '(?m)^APP_URL=.*$','APP_URL=http://127.0.0.1:8000' -replace '(?m)^APP_LOCALE=.*$','APP_LOCALE=ar' -replace '(?m)^DB_CONNECTION=.*$','DB_CONNECTION=mysql'
 $c=$c -replace '(?m)^#?\s*DB_HOST=.*$','DB_HOST=127.0.0.1' -replace '(?m)^#?\s*DB_PORT=.*$','DB_PORT=3306' -replace '(?m)^#?\s*DB_DATABASE=.*$','DB_DATABASE=color_help' -replace '(?m)^#?\s*DB_USERNAME=.*$','DB_USERNAME=root' -replace '(?m)^#?\s*DB_PASSWORD=.*$','DB_PASSWORD='
 [IO.File]::WriteAllText($p,$c,$utf)
}
