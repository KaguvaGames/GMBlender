# From SSH: runs run_windows.ps1 as a one-time scheduled task in the logged-in desktop session (a game started
# straight from SSH has no window) and prints its transcript. Same parameters as run_windows.ps1.
param([string]$Yyp = (Resolve-Path "$PSScriptRoot\..\..\source\GMBlender_gml\GMBlender.yyp").Path, [string]$Work = "$env:TEMP\gmblender", [string]$Server = '', [string]$Env = '', [string]$Prefix = 'gmblender_autotest_', [int]$Seconds = 300, [switch]$NoBuild)
New-Item -ItemType Directory -Force $Work | Out-Null
$log = "$Work\task.log"; $done = "$Work\task.done"; $cmd = "$Work\task.cmd"; $wrap = "$Work\task_wrap.ps1"; $task = 'gmx_gmblender'
Remove-Item $log, $done -ErrorAction SilentlyContinue
$nb = if ($NoBuild) { '-NoBuild' } else { '' }
Set-Content -Path $wrap -Encoding ascii -Value "Start-Transcript -Path `"$log`" -Force | Out-Null`r`n& '$PSScriptRoot\run_windows.ps1' -Yyp '$Yyp' -Work '$Work' -Server '$Server' -Env '$Env' -Prefix '$Prefix' -Seconds $Seconds $nb`r`nStop-Transcript | Out-Null`r`nSet-Content -Path `"$done`" -Value done"
Set-Content -Path $cmd -Encoding ascii -Value "@echo off`r`npowershell -NoProfile -ExecutionPolicy Bypass -File `"$wrap`""
schtasks /Create /TN $task /TR "`"$cmd`"" /SC ONCE /ST 00:00 /RU $env:USERNAME /IT /F | Out-Null
schtasks /Run /TN $task | Out-Null
$t0 = Get-Date
while (-not (Test-Path $done) -and ((Get-Date) - $t0).TotalSeconds -lt ($Seconds + 400)) { Start-Sleep -Seconds 1 }
schtasks /Delete /TN $task /F | Out-Null
if (Test-Path $log) { Get-Content $log | Where-Object { $_ -and $_ -notmatch '^\*\*\*|^(Start time|End time|Username|RunAs|Machine|Host App|Process ID|PS|Build|CLR|WSMan|Serial|Configuration Name|Windows PowerShell transcript|Transcript)' } } else { 'TIMEOUT: no output (is anyone logged on?)' }
