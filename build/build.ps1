# Build RuleForge (native WebView2 host + bundled Python server).
#
#   powershell -ExecutionPolicy Bypass -File build\build.ps1
#   powershell -ExecutionPolicy Bypass -File build\build.ps1 -WithNsisInstaller
#   powershell -ExecutionPolicy Bypass -File build\build.ps1 -Clean
#
# Build inputs can also come from the environment (used by CI):
#   RULEFORGE_VENDOR     package dir with PyInstaller/PyYAML/zstandard (default: .\vendor)
#   RULEFORGE_WEBVIEW2   dir with the three WebView2 DLLs        (default: %RULEFORGE_VENDOR%\webview2sdk)
#   RULEFORGE_MAKENSIS   path to makensis.exe                    (default: .\tools\nsis\nsis-3.13\makensis.exe)
#
# When vendor\ is missing the build uses whatever is installed in the running
# interpreter, so `pip install -r requirements-build.txt` is enough.
param(
    [switch]$SkipZip,
    [switch]$WithNsisInstaller,
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = (Get-Command python).Source
$Vendor = if ($env:RULEFORGE_VENDOR) { $env:RULEFORGE_VENDOR } else { Join-Path $Root 'vendor' }
$Dist = Join-Path $Root 'dist'
$Work = Join-Path $Root 'build\work'
$Csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$Wv2 = if ($env:RULEFORGE_WEBVIEW2) { $env:RULEFORGE_WEBVIEW2 } else { Join-Path $Vendor 'webview2sdk' }
$VersionPy = Join-Path $Root 'src\version.py'
$Version = '0.0.0'
if (Test-Path $VersionPy) {
    $match = Select-String -Path $VersionPy -Pattern 'APP_VERSION\s*=\s*"([^"]+)"' | Select-Object -First 1
    if ($match) { $Version = $match.Matches[0].Groups[1].Value }
}
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "bad version in src/version.py: $Version" }

# the PyInstaller version resource is generated, never edited by hand
$VersionInfo = Join-Path $Root 'build\version_info.txt'
$parts = $Version.Split('.')
$tuple = "($($parts[0]), $($parts[1]), $($parts[2]), 0)"
if (Test-Path $VersionInfo) {
    $info = Get-Content -LiteralPath $VersionInfo -Raw
    $info = [regex]::Replace($info, 'filevers=\([^)]*\)', "filevers=$tuple")
    $info = [regex]::Replace($info, 'prodvers=\([^)]*\)', "prodvers=$tuple")
    $info = [regex]::Replace($info, '"FileVersion", "[^"]*"', "`"FileVersion`", `"$Version`"")
    $info = [regex]::Replace($info, '"ProductVersion", "[^"]*"', "`"ProductVersion`", `"$Version`"")
    [System.IO.File]::WriteAllText($VersionInfo, $info, [System.Text.UTF8Encoding]::new($false))
}
$AppDir = Join-Path $Dist 'RuleForge'
$ServerDir = Join-Path $Dist 'rfserver'

function Find-Makensis {
    if ($env:RULEFORGE_MAKENSIS -and (Test-Path $env:RULEFORGE_MAKENSIS)) {
        return $env:RULEFORGE_MAKENSIS
    }
    $local = Join-Path $Root 'tools\nsis\nsis-3.13\makensis.exe'
    if (Test-Path $local) { return $local }
    $command = Get-Command makensis -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($base in @(${env:ProgramFiles(x86)}, $env:ProgramFiles)) {
        if (-not $base) { continue }
        $candidate = Join-Path $base 'NSIS\makensis.exe'
        if (Test-Path $candidate) { return $candidate }
    }
    return ''
}
$Nsis = Find-Makensis

Write-Host "== RuleForge $Version build (native WebView2 host)" -ForegroundColor Cyan
Write-Host "   root:   $Root"
Write-Host "   python: $Python"
Write-Host "   vendor: $Vendor"
Write-Host "   wv2:    $Wv2"

if (-not (Test-Path $Vendor)) {
    Write-Host "   vendor/ not present - using the packages installed in the interpreter" -ForegroundColor Yellow
}
foreach ($tool in @($Csc, (Join-Path $Wv2 'Microsoft.Web.WebView2.Core.dll'),
                    (Join-Path $Wv2 'Microsoft.Web.WebView2.WinForms.dll'),
                    (Join-Path $Wv2 'WebView2Loader.dll'))) {
    if (-not (Test-Path $tool)) {
        throw "missing build input: $tool (set RULEFORGE_WEBVIEW2 to the WebView2 SDK folder)"
    }
}

$env:PYTHONPATH = "$Root\src$([IO.Path]::PathSeparator)$Root$([IO.Path]::PathSeparator)$Vendor"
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
[System.IO.File]::WriteAllText((Join-Path $AppDir 'version.txt'), $Version, [System.Text.UTF8Encoding]::new($false))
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
    if (-not $Nsis) {
        throw "makensis not found - install NSIS or set RULEFORGE_MAKENSIS, or drop -WithNsisInstaller"
    } else {
        Write-Host "   makensis: $Nsis"
        & $Nsis /V2 "/DAPP_VERSION=$Version" (Join-Path $Root 'build\installer.nsi')
        if ($LASTEXITCODE -ne 0) { throw "makensis failed ($LASTEXITCODE)" }
        Write-Host "   -> $(Join-Path $Dist "RuleForge_${Version}_x64-setup.exe")"
    }
}

Write-Host "`nBuild complete." -ForegroundColor Green
Get-ChildItem $Dist -File | ForEach-Object {
    Write-Host ("   {0,-45} {1,6:N1} MB" -f $_.Name, ($_.Length / 1MB))
}
