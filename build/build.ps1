# Build RuleForge (native WebView2 host + bundled Python server).
#
#   powershell -ExecutionPolicy Bypass -File build\build.ps1
#   powershell -ExecutionPolicy Bypass -File build\build.ps1 -WithNsisInstaller
#   powershell -ExecutionPolicy Bypass -File build\build.ps1 -Clean
#
param(
    [switch]$SkipZip,
    [switch]$WithNsisInstaller,
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = (Get-Command python).Source
$Vendor = Join-Path $Root 'vendor'
$Dist = Join-Path $Root 'dist'
$Work = Join-Path $Root 'build\work'
$Nsis = Join-Path $Root 'tools\nsis\nsis-3.13\makensis.exe'
$Csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$Wv2 = Join-Path $Vendor 'webview2sdk'
$Version = '2.7.4'
$AppDir = Join-Path $Dist 'RuleForge'
$ServerDir = Join-Path $Dist 'rfserver'

Write-Host "== RuleForge $Version build (native WebView2 host)" -ForegroundColor Cyan
Write-Host "   root:   $Root"
Write-Host "   python: $Python"

if (-not (Test-Path $Vendor)) {
    throw "vendor/ missing - run: $Python -m pip install --target vendor pyyaml zstandard pyinstaller"
}
foreach ($tool in @($Csc, (Join-Path $Wv2 'Microsoft.Web.WebView2.Core.dll'),
                    (Join-Path $Wv2 'Microsoft.Web.WebView2.WinForms.dll'),
                    (Join-Path $Wv2 'WebView2Loader.dll'))) {
    if (-not (Test-Path $tool)) { throw "missing build input: $tool" }
}

$env:PYTHONPATH = "$Root;$Vendor"
$env:PYTHONIOENCODING = 'utf-8'

if ($Clean) {
    foreach ($path in @($Dist, $Work)) {
        if (Test-Path $path) { Remove-Item -Recurse -Force $path }
    }
}

Write-Host "`n== 1/4 Python server (PyInstaller onedir)" -ForegroundColor Cyan
& $Python -m PyInstaller --noconfirm --distpath $Dist --workpath $Work (Join-Path $Root 'RuleForge.spec')
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }
if (-not (Test-Path (Join-Path $ServerDir 'rfserver.exe'))) { throw "rfserver.exe not produced" }

Write-Host "`n== 2/4 layout: app\ + assets\ + WebView2 dlls" -ForegroundColor Cyan
if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
New-Item -ItemType Directory -Path $AppDir -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $AppDir 'app') -Force | Out-Null
Copy-Item (Join-Path $ServerDir '*') (Join-Path $AppDir 'app') -Recurse -Force
Remove-Item -Recurse -Force $ServerDir
New-Item -ItemType Directory -Path (Join-Path $AppDir 'assets') -Force | Out-Null
Copy-Item (Join-Path $Root 'assets\ruleforge.ico') (Join-Path $AppDir 'assets\ruleforge.ico') -Force
foreach ($dll in @('Microsoft.Web.WebView2.Core.dll', 'Microsoft.Web.WebView2.WinForms.dll', 'WebView2Loader.dll')) {
    Copy-Item (Join-Path $Wv2 $dll) (Join-Path $AppDir $dll) -Force
}

Write-Host "`n== 3/4 native host (csc)" -ForegroundColor Cyan
$coreDll = Join-Path $Wv2 'Microsoft.Web.WebView2.Core.dll'
$wfDll = Join-Path $Wv2 'Microsoft.Web.WebView2.WinForms.dll'
& $Csc /nologo /target:winexe /platform:x64 /optimize+ /langversion:5 `
    "/out:$AppDir\RuleForge.exe" `
    "/win32icon:$Root\assets\ruleforge.ico" `
    "/r:System.dll" "/r:System.Core.dll" "/r:System.Drawing.dll" "/r:System.Windows.Forms.dll" `
    "/r:$coreDll" "/r:$wfDll" `
    (Join-Path $Root 'build\host.cs')
if ($LASTEXITCODE -ne 0) { throw "csc failed ($LASTEXITCODE)" }
Write-Host "   -> $AppDir\RuleForge.exe"

Write-Host "`n== 3b/4 uninstaller (csc)" -ForegroundColor Cyan
& $Csc /nologo /target:winexe /platform:x64 /optimize+ /langversion:5 `
    "/out:$AppDir\uninstall.exe" `
    "/win32icon:$Root\assets\ruleforge.ico" `
    "/win32manifest:$Root\build\uninstall.manifest" `
    "/r:System.dll" "/r:System.Drawing.dll" "/r:System.Windows.Forms.dll" `
    (Join-Path $Root 'build\uninstall.cs')
if ($LASTEXITCODE -ne 0) { throw "csc (uninstaller) failed ($LASTEXITCODE)" }
Write-Host "   -> $AppDir\uninstall.exe"

Copy-Item (Join-Path $Root 'build\install.ps1') (Join-Path $AppDir 'install.ps1') -Force
Copy-Item (Join-Path $Root 'build\README.txt') (Join-Path $AppDir 'README.txt') -Force
$installCmd = "@echo off`r`ncd /d `"%~dp0`"`r`necho Installing RuleForge (a UAC prompt asks for Program Files; declining installs for the current user only)...`r`npowershell -NoProfile -ExecutionPolicy Bypass -File `"%~dp0install.ps1`" -AllUsers %*`r`nif errorlevel 1 pause`r`n"
$uninstallCmd = "@echo off`r`ncd /d `"%~dp0`"`r`npowershell -NoProfile -ExecutionPolicy Bypass -File `"%~dp0install.ps1`" -Uninstall %*`r`nif errorlevel 1 pause`r`n"
[System.IO.File]::WriteAllText((Join-Path $AppDir 'install.cmd'), $installCmd, [System.Text.Encoding]::ASCII)
[System.IO.File]::WriteAllText((Join-Path $AppDir 'uninstall.cmd'), $uninstallCmd, [System.Text.Encoding]::ASCII)

Write-Host "`n== 4/4 package" -ForegroundColor Cyan
if (-not $SkipZip) {
    $zip = Join-Path $Dist "RuleForge_${Version}_x64-portable.zip"
    if (Test-Path $zip) { Remove-Item -Force $zip }
    Compress-Archive -Path (Join-Path $AppDir '*') -DestinationPath $zip -CompressionLevel Optimal
    Write-Host "   -> $zip"
}
if ($WithNsisInstaller) {
    if (-not (Test-Path $Nsis)) {
        Write-Warning "NSIS not found at $Nsis"
    } else {
        & $Nsis /V2 (Join-Path $Root 'build\installer.nsi')
        if ($LASTEXITCODE -ne 0) { throw "makensis failed ($LASTEXITCODE)" }
        Write-Host "   -> $(Join-Path $Dist "RuleForge_${Version}_x64-setup.exe")"
    }
}

Write-Host "`nBuild complete." -ForegroundColor Green
Get-ChildItem $Dist -File | ForEach-Object {
    Write-Host ("   {0,-45} {1,6:N1} MB" -f $_.Name, ($_.Length / 1MB))
}
