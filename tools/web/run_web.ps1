# The live test in a browser: an HTML5 build of the demo in an Edge without a window, and a Blender without a window
# beside it. Everything on this computer; works over SSH too.
#   powershell -ExecutionPolicy Bypass -File tools\web\run_web.ps1 -Blender <blender.exe> -Work <folder> [-Site <folder>] [-Only test_axes,end]
# -Site: an HTML5 export that is already there. Without it, Igor makes one from a copy of the project.
# The game tells Blender what it sees, so the result is in Blender's output: <Work>\server.log. The page's console: <Work>\console.log.
param(
    [Parameter(Mandatory = $true)][string]$Blender,
    [Parameter(Mandatory = $true)][string]$Work,
    [string]$Site = '',
    [string]$Only = '',
    [int]$Seconds = 600,
    [int]$Port = 24780
)
$ErrorActionPreference = 'Continue'
$repo = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
New-Item -ItemType Directory -Force $Work | Out-Null
if (-not $Site) {
    $Site = "$Work\site"
    foreach ($d in 'site', 'src', 'cache', 'temp') { if (Test-Path "$Work\$d") { Remove-Item -Recurse -Force "$Work\$d" } }
    $rt = (Get-ChildItem 'C:\ProgramData\GameMakerStudio2\Cache\runtimes' -Directory -Filter 'runtime-*' | Sort-Object { [version]($_.Name -replace 'runtime-', '') } -Descending | Select-Object -First 1).FullName
    $uf = Get-ChildItem "$env:APPDATA\GameMakerStudio2" -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'licence.plist') } | Select-Object -First 1
    robocopy "$repo\source\GMBlender_gml" "$Work\src" /E /NFL /NDL /NJH /NJS /NP | Out-Null
    New-Item -ItemType Directory -Force $Site | Out-Null
    Push-Location $Work
    # with both /of and /tf: without /tf the last step fails. Igor leaves the finished site beside the zip
    & "$rt\bin\igor\windows\x64\Igor.exe" -j=4 "/uf=$($uf.FullName)" "/rp=$rt" "/project=$Work\src\GMBlender.yyp" "/cache=$Work\cache" "/temp=$Work\temp" "/of=$Site\game.zip" "/tf=$Site\game.zip" /runtime=VM /config=Default -- HTML5 zip *> "$Work\igor.log"
    Pop-Location
    if (-not (Test-Path "$Site\index.html")) { 'COMPILE FAILED'; Select-String -Path "$Work\igor.log" -Pattern 'error' | Select-Object -First 20 | ForEach-Object { $_.Line }; exit 1 }
    'build ok'
}
New-Item -ItemType Directory -Force "$Work\out" | Out-Null
$env:BLENDER_USER_RESOURCES = "$Work\blender_user"          # nothing of this computer's own Blender is read or written
$env:GMBLENDER_ONLY = $Only; $env:GMBLENDER_OUT = "$Work\out"; $env:GMBLENDER_LEAN = '1'
$python = Get-ChildItem (Split-Path $Blender -Parent) -Recurse -Filter python.exe | Select-Object -First 1 -ExpandProperty FullName
$web = Start-Process $python -ArgumentList "-I `"$repo\tools\web\serve.py`" `"$Site`" $Port" -PassThru -WindowStyle Hidden
$until = (Get-Date).AddSeconds(60); $answer = $false
while (-not $answer -and -not $web.HasExited -and (Get-Date) -lt $until) {
    try { Invoke-WebRequest "http://127.0.0.1:$Port/index.html" -UseBasicParsing -TimeoutSec 5 | Out-Null; $answer = $true } catch { Start-Sleep -Milliseconds 250 }
}
if (-not $answer) { "THE SITE DOESN'T ANSWER"; if (-not $web.HasExited) { $web.Kill() }; exit 1 }
$srv = Start-Process $Blender -ArgumentList "--background --factory-startup --python `"$repo\tests\scenario.py`" -- 47800" -PassThru -WindowStyle Hidden -RedirectStandardOutput "$Work\server.log" -RedirectStandardError "$Work\server_err.log"
$profileDir = "$Work\edge"
if (Test-Path $profileDir) { Remove-Item -Recurse -Force $profileDir }
$exe = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
# the same drawing without a graphics card everywhere
$edge = Start-Process $exe -PassThru -ArgumentList "--headless=new --user-data-dir=`"$profileDir`" --no-first-run --mute-audio --use-angle=swiftshader --enable-unsafe-swiftshader --window-size=1300,740 --disable-background-timer-throttling --disable-renderer-backgrounding --enable-logging --log-file=`"$Work\console.log`" --remote-debugging-port=0 `"http://127.0.0.1:$Port/index.html?gmblender_test=1`""
if (-not $srv.WaitForExit($Seconds * 1000)) { $srv.Kill(); 'TIMEOUT' }
"exit code: $($srv.ExitCode)"
# only the Edge of this run: its processes carry this run's profile folder
Get-CimInstance Win32_Process -Filter "name='msedge.exe'" | Where-Object { $_.CommandLine -like "*$profileDir*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if (-not $web.HasExited) { $web.Kill() }
Start-Sleep 1
Remove-Item -Recurse -Force $profileDir -ErrorAction SilentlyContinue
Get-Content "$Work\server.log" | Where-Object { $_ -match '\S' -and $_ -notmatch '^Fra:|INFO|Saved:|Deprec|use_nodes|Time:|^[0-9:. ]*\|' } | Select-Object -Last 80
if (Test-Path "$Work\console.log") { Get-Content "$Work\console.log" | Where-Object { $_ -match 'CONSOLE' -and $_ -match 'rror|waiting|exception' } | Select-Object -Last 10 }
