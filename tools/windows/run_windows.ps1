# Builds the demo with Igor on Windows and runs it, with a Blender without a window beside it.
# Run it inside the logged-in desktop session (run_task.ps1 does that from SSH). Output: <Work>\out.
#   -Server "<program> <arguments>"   started before the game, stopped after it (its output: server.log)
#   -Env "A=1;B=2"                    environment of the game and of the server
param(
    [string]$Yyp = "$PSScriptRoot\..\..\source\GMBlender_gml\GMBlender.yyp",
    [string]$Work = "$env:TEMP\gmblender",
    [string]$Server = '',
    [string]$Env = '',
    [string]$Prefix = 'gmblender_autotest_',
    [int]$Seconds = 300,
    [switch]$NoBuild
)
$ErrorActionPreference = 'Continue'
$out = "$Work\out"; $bin = "$Work\bin"
New-Item -ItemType Directory -Force $Work, $out | Out-Null
Get-ChildItem $out -File -ErrorAction SilentlyContinue | Remove-Item -Force
$rtRoot = 'C:\ProgramData\GameMakerStudio2\Cache\runtimes'
$rt = (Get-ChildItem $rtRoot -Directory -Filter 'runtime-*' | Sort-Object { [version]($_.Name -replace 'runtime-', '') } -Descending | Select-Object -First 1).FullName
$runner = Join-Path $rt 'windows\x64\Runner.exe'
$name = [IO.Path]::GetFileNameWithoutExtension($Yyp)
if (-not $NoBuild) {
    $uf = Get-ChildItem "$env:APPDATA\GameMakerStudio2" -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'licence.plist') } | Select-Object -First 1
    # a stale Igor cache runs old GML: always start clean
    Remove-Item -Recurse -Force "$Work\cache", "$Work\temp", $bin, "$Work\game.zip" -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force $bin | Out-Null
    Push-Location $Work
    & (Join-Path $rt 'bin\igor\windows\x64\Igor.exe') -j=4 "--project=$Yyp" "--rp=$rt" "--uf=$($uf.FullName)" "--cache=$Work\cache" "--temp=$Work\temp" "--of=$bin\game.win" "--tf=$Work\game.zip" -r=VM -- windows PackageZip *> "$out\igor.log"
    Pop-Location
    if (-not (Test-Path "$Work\game.zip")) { 'COMPILE FAILED'; Select-String -Path "$out\igor.log" -Pattern 'error' | Select-Object -First 30 | ForEach-Object { $_.Line }; Get-Content "$out\igor.log" -Tail 15; exit 1 }
    'build ok'
    Expand-Archive "$Work\game.zip" -DestinationPath $bin -Force
}
foreach ($e in $Env -split ';') { if ($e) { $k, $v = $e -split '=', 2; Set-Item "env:$k" $v } }
$srv = $null
if ($Server) {
    $exe, $rest = $Server -split ' ', 2
    $srv = Start-Process -FilePath $exe -ArgumentList $rest -WorkingDirectory $Work -PassThru -WindowStyle $(if ($rest -match '--background') { 'Hidden' } else { 'Normal' }) -RedirectStandardOutput "$out\server.log" -RedirectStandardError "$out\server_err.log"
}
$save = Join-Path $env:LOCALAPPDATA $name
Get-ChildItem $save -Filter "$Prefix*" -ErrorAction SilentlyContinue | Remove-Item -Force
$p = Start-Process -FilePath $runner -ArgumentList "-game `"$bin\data.win`" -debugoutput `"$out\runner.log`"" -WorkingDirectory $bin -PassThru
if (-not $p.WaitForExit($Seconds * 1000)) { $p.Kill(); 'TIMEOUT' }
"exit code: $($p.ExitCode)"
if ($srv) { if (-not $srv.WaitForExit(8000)) { $srv.Kill() } }
Get-ChildItem $save -Filter "$Prefix*" -ErrorAction SilentlyContinue | Copy-Item -Destination $out
Select-String -Path "$out\runner.log" -Pattern 'ERROR|exception|unhandled' | ForEach-Object { $_.Line } | Select-Object -First 20
if (Test-Path "$out\${Prefix}log.txt") { Get-Content "$out\${Prefix}log.txt" }
if (Test-Path "$out\server_err.log") { '---- server errors'; Get-Content "$out\server_err.log" | Select-Object -First 30 }
