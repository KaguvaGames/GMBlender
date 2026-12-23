param([switch]$Autotest, [switch]$Walk, [string]$LiveHost = "10.0.2.2", [string]$Code = "", [Parameter(Mandatory)][string]$Out, [string]$Android = "D:\Android")
# Builds the demo APK from a COPY of the project (never the repo folder).
#   powershell -ExecutionPolicy Bypass -File tools\windows\apk.ps1 -Out <folder> [-Autotest] [-Android <folder>]
# Output: <Out>\gmblender-<demo or autotest>-debugkey-<yyyyMMdd-HHmm>-<commit>.apk, a release build signed with Android's
# debug key (install it with: adb install -r <apk>). -Autotest: the game connects to Blender on the emulator's host.
# -Autotest -LiveHost <address> -Code <wrong,right>: Blender on another computer of the network (a real phone).
# -Walk: no Blender and no network; the saved scene and the little game check themselves and end ("RESULT: passed" in the log).
# The -Android folder holds jdk17, sdk and gm_user, a copy of GameMaker's user folder (licence + local_settings.json
# with the jdk / sdk / ndk paths), so the IDE's own settings stay untouched. Runtime 2024.14.4.268.
# Igor's release build stops at Gradle without a keystore: the script then removes the empty release signing from the
# generated Gradle project, signs with the debug key and runs assembleRelease itself.
$ErrorActionPreference = "Continue"  # PowerShell 5 turns a native tool's stderr into errors: failures are checked below
$repo = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$project = "$repo\source\GMBlender_gml"
$rt = "C:\ProgramData\GameMakerStudio2\Cache\runtimes\runtime-2024.14.4.268"
$igor = "$rt\bin\igor\windows\x64\Igor.exe"
$env:JAVA_HOME = "$Android\jdk17"; $env:ANDROID_HOME = "$Android\sdk"; $env:ANDROID_SDK_ROOT = "$Android\sdk"
$env:GRADLE_OPTS = "-Dorg.gradle.daemon=false"

$stamp = Get-Date -Format "yyyyMMdd-HHmm"
$commit = (git -C $repo rev-parse --short HEAD 2>$null)
if (-not $commit) { $commit = "nocommit" } else { $commit = $commit.Trim() }
if (git -C $repo status --porcelain 2>$null) { $commit += "-dirty" }
$src = "$Out\src_$stamp"
New-Item -ItemType Directory -Force $src | Out-Null
robocopy $project $src /E /NFL /NDL /NJH /NJS /NP | Out-Null
foreach ($l in 'arm64-v8a', 'x86_64') {
    if (-not (Test-Path "$src\extensions\GMglTF\AndroidSource\libs\$l\libGMglTF.so")) { throw "Missing libGMglTF.so for $l" }
}
# phones (arm64) and emulators (x86_64)
$opt = "$src\options\android\options_android.yy"
[IO.File]::WriteAllText($opt, [IO.File]::ReadAllText($opt).Replace('"option_android_arch_x86_64":false', '"option_android_arch_x86_64":true'))
$kind = 'demo'
if ($Autotest -or $Walk) {
    # the demo starts its test by itself when this file is inside (see demo_switch)
    $kind = $(if ($Walk) { 'walk' } else { 'autotest' })
    New-Item -ItemType Directory -Force "$src\datafiles" | Out-Null
    [IO.File]::WriteAllText("$src\datafiles\gmblender_test.txt", $(if ($Walk) { "GMBLENDER_SHOTS=saved" } else { "GMBLENDER_TEST=1;GMBLENDER_HOST=$LiveHost$(if ($Code) { ";GMBLENDER_CODE=$Code" })" }))
    $yyp = "$src\GMBlender.yyp"
    $inc = '{"$GMIncludedFile":"","%Name":"gmblender_test.txt","CopyToMask":-1,"filePath":"datafiles","name":"gmblender_test.txt","resourceType":"GMIncludedFile","resourceVersion":"2.0",},'
    [IO.File]::WriteAllText($yyp, [IO.File]::ReadAllText($yyp).Replace('"IncludedFiles":[', '"IncludedFiles":[' + "`n    " + $inc))
}
$pkg = "com.kaguva.gmblender"

$log = "$Out\igor_$stamp.log"
Start-Process -WindowStyle Hidden "$env:ANDROID_HOME\platform-tools\adb.exe" "start-server"; Start-Sleep 3
Push-Location $src   # Igor writes output\<Project> under the folder it starts from: keep it in the copy
& $igor -j=2 "--project=$src\GMBlender.yyp" "--user=$Android\gm_user" "--runtimePath=$rt" "--cache=$src\_cache" "--temp=$src\_temp" "--config=Default" "--tf=$src\GMBlender.apk" -- Android Package *> $log
Pop-Location
$proj = "$src\_cache\android\Default"
$gradle = "$proj\$pkg\build.gradle"
if (-not (Test-Path $gradle)) { throw "Igor made no Gradle project: see $log" }
$g = [IO.File]::ReadAllText($gradle)
$g = [regex]::Replace($g, "(?s)\tsigningConfigs \{.*?\n    \}\r?\n", "", 1)
$g = $g.Replace("signingConfig signingConfigs.release", "")
$g = $g.Replace("getIsDefault().set(true)", "getIsDefault().set(true)`n`t`t`tsigningConfig signingConfigs.debug$(if ($Autotest -or $Walk) { "`n`t`t`tdebuggable true" })")
[IO.File]::WriteAllText($gradle, $g)
Remove-Item "$proj\$pkg\build\outputs\apk\release\*.apk" -ErrorAction SilentlyContinue
& cmd /c "`"$proj\gradle\gradlew.bat`" --no-daemon -p `"$proj`" assembleRelease" *>> $log
$apk = Get-ChildItem "$proj\$pkg\build\outputs\apk\release\*.apk" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
if (-not $apk) { throw "No APK: see $log" }
$final = "$Out\gmblender-$kind-debugkey-$stamp-$commit.apk"
Copy-Item $apk $final
"APK: $final ($([math]::Round((Get-Item $final).Length/1MB, 1)) MB)"
"Log: $log"
