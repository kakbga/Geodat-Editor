param(
    [switch]$Uninstall,
    [switch]$Silent,
    [switch]$AllUsers,
    [string]$Target = ''
)

$ErrorActionPreference = 'Stop'

$Source = $PSScriptRoot
$AppName = 'RuleForge'
$versionFile = Join-Path $Source 'version.txt'
$AppVersion = if (Test-Path $versionFile) { (Get-Content -LiteralPath $versionFile -Raw).Trim() } else { '0.0.0' }
$LogFile = Join-Path $Source 'install-log.txt'

function Log([string]$text) {
    try {
        Add-Content -LiteralPath $LogFile -Value ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $text) -Encoding UTF8
    } catch { }
    Write-Host $text
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$Elevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if ($Target) {
    $installRoot = $Target
} elseif ($Uninstall) {
    $guess = Join-Path $Source 'RuleForge.exe'
    if (Test-Path -LiteralPath $guess) { $installRoot = $Source }
    else { $installRoot = Join-Path $env:LOCALAPPDATA 'Programs\RuleForge' }
    $reg = Get-ItemProperty 'HKCU:\Software\RuleForge' -ErrorAction SilentlyContinue
    if ($reg -and $reg.InstallDir) { $installRoot = $reg.InstallDir }
} elseif ($AllUsers) {
    $installRoot = Join-Path $env:ProgramFiles $AppName
} else {
    $installRoot = Join-Path $env:LOCALAPPDATA ('Programs\' + $AppName)
}

$TargetExe = Join-Path $installRoot 'RuleForge.exe'
$StartMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\$AppName"
$DesktopLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) "$AppName.lnk"
$UninstKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\RuleForge'
$AppKey = 'HKCU:\Software\RuleForge'

Log "start Uninstall=$Uninstall Silent=$Silent AllUsers=$AllUsers elevated=$Elevated"
Log "source=$Source"
Log "target=$installRoot"

function Show-Message([string]$text, [string]$title = 'RuleForge') {
    Log ("message: " + ($text -replace "`r?`n", ' '))
    if ($Silent) { return }
    try {
        Add-Type -AssemblyName System.Windows.Forms | Out-Null
        [System.Windows.Forms.MessageBox]::Show($text, $title) | Out-Null
    } catch { }
}

function Remove-Shortcuts {
    if (Test-Path -LiteralPath $StartMenu) { Remove-Item -LiteralPath $StartMenu -Recurse -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $DesktopLnk) { Remove-Item -LiteralPath $DesktopLnk -Force -ErrorAction SilentlyContinue }
    Log 'shortcuts removed'
}

function Remove-Registry {
    # HKCU is not affected by WOW64 redirection, but HKLM is: older 32-bit
    # installers wrote to the WOW6432Node view, so clean both.
    $keys = @(
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\RuleForge',
        'HKCU:\Software\RuleForge',
        'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\RuleForge',
        'HKLM:\Software\RuleForge',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\RuleForge',
        'HKLM:\SOFTWARE\WOW6432Node\RuleForge'
    )
    foreach ($key in $keys) {
        if (Test-Path $key) {
            Remove-Item -Path $key -Recurse -Force -ErrorAction SilentlyContinue
            Log ("removed " + $key)
        }
    }
    Log 'registry removed'
}

function Start-Elevated([string[]]$extra) {
    $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"") + $extra
    try {
        $proc = Start-Process -FilePath 'powershell.exe' -ArgumentList $argList -Verb RunAs -PassThru -Wait
        return $proc.ExitCode
    } catch {
        Log ("elevation declined/failed: " + $_.Exception.Message)
        return $null
    }
}

if ($Uninstall) {
    Log 'uninstalling'
    $needsAdmin = $installRoot.StartsWith($env:ProgramFiles, 'OrdinalIgnoreCase') -and -not $Elevated
    if ($needsAdmin) {
        Log 'requesting admin for uninstall'
        $code = Start-Elevated @('-Uninstall', '-Silent', '-Target', "`"$installRoot`"")
        if ($null -ne $code) { exit $code }
        Show-Message "卸载 $installRoot 需要管理员权限。"
        exit 2
    }
    Get-Process -Name 'RuleForge','rfserver' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Remove-Shortcuts
    Remove-Registry
    if (Test-Path -LiteralPath $installRoot) {
        $inside = $Source.TrimEnd('\').StartsWith($installRoot.TrimEnd('\'), 'OrdinalIgnoreCase')
        if ($inside) {
            Start-Process -FilePath 'cmd.exe' -ArgumentList "/c ping -n 3 127.0.0.1 >nul & rmdir /s /q `"$installRoot`"" -WindowStyle Hidden
            Log 'scheduled folder removal'
        } else {
            Remove-Item -LiteralPath $installRoot -Recurse -Force -ErrorAction SilentlyContinue
            Log 'folder removed'
        }
    }
    if (-not $Silent) { Show-Message "RuleForge 已卸载。" }
    exit 0
}

if (-not (Test-Path -LiteralPath (Join-Path $Source 'RuleForge.exe'))) {
    Show-Message "找不到 RuleForge.exe。请先把压缩包完整解压，再运行 install.cmd。"
    exit 1
}

# machine-wide install needs admin: ask for it, and fall back to per-user if refused
if ($AllUsers -and -not $Elevated -and -not $Target) {
    Log 'requesting admin for Program Files install'
    $code = Start-Elevated @('-AllUsers', '-Silent')
    if ($null -ne $code -and $code -eq 0) {
        if (-not $Silent) { Show-Message "RuleForge 已安装到 $env:ProgramFiles\RuleForge" }
        exit 0
    }
    Log 'falling back to per-user install'
    $installRoot = Join-Path $env:LOCALAPPDATA ('Programs\' + $AppName)
    $TargetExe = Join-Path $installRoot 'RuleForge.exe'
    Log "fallback target=$installRoot"
}

Log 'copying files'
try {
    if (Test-Path -LiteralPath $installRoot) { Remove-Item -LiteralPath $installRoot -Recurse -Force -ErrorAction Stop }
    New-Item -ItemType Directory -Path $installRoot -Force | Out-Null
    Copy-Item -Path (Join-Path $Source '*') -Destination $installRoot -Recurse -Force -ErrorAction Stop
    Log 'files copied'
} catch {
    Log ("copy failed: " + $_.Exception.Message)
    Show-Message "复制文件失败：`n$($_.Exception.Message)`n`n目标目录：$installRoot"
    exit 1
}

Log 'creating shortcuts'
try {
    $shell = New-Object -ComObject WScript.Shell
    New-Item -ItemType Directory -Path $StartMenu -Force | Out-Null
    $lnk = $shell.CreateShortcut((Join-Path $StartMenu "$AppName.lnk"))
    $lnk.TargetPath = $TargetExe
    $lnk.WorkingDirectory = $installRoot
    $lnk.Description = 'RuleForge 规则文件编辑器'
    $lnk.IconLocation = "$TargetExe,0"
    $lnk.Save()
    $un = $shell.CreateShortcut((Join-Path $StartMenu "卸载 $AppName.lnk"))
    $un.TargetPath = 'powershell.exe'
    $un.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$installRoot\install.ps1`" -Uninstall"
    $un.WorkingDirectory = $installRoot
    $un.IconLocation = "$TargetExe,0"
    $un.Save()
    $desk = $shell.CreateShortcut($DesktopLnk)
    $desk.TargetPath = $TargetExe
    $desk.WorkingDirectory = $installRoot
    $desk.IconLocation = "$TargetExe,0"
    $desk.Save()
    Log 'shortcuts created'
} catch {
    Log ("shortcut failed: " + $_.Exception.Message)
}

Log 'writing registry'
$regRoot = if ($Elevated -and (Test-Path -LiteralPath (Join-Path $installRoot 'uninstall.exe'))) { 'HKLM:' } elseif ($Elevated -and $installRoot.StartsWith($env:ProgramFiles, 'OrdinalIgnoreCase')) { 'HKLM:' } else { 'HKCU:' }
$regUninst = $regRoot + '\Software\Microsoft\Windows\CurrentVersion\Uninstall\RuleForge'
$regApp = $regRoot + '\Software\RuleForge'
$uninstallExe = Join-Path $installRoot 'uninstall.exe'
if (Test-Path -LiteralPath $uninstallExe) {
    $uninstallCmd = '"' + $uninstallExe + '"'
    $quietCmd = '"' + $uninstallExe + '" /S'
} else {
    $uninstallCmd = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $installRoot 'install.ps1') + '" -Uninstall'
    $quietCmd = $uninstallCmd + ' -Silent'
}
try {
    New-Item -Path $regUninst -Force | Out-Null
    Set-ItemProperty -Path $regUninst -Name DisplayName -Value $AppName
    Set-ItemProperty -Path $regUninst -Name DisplayVersion -Value $AppVersion
    Set-ItemProperty -Path $regUninst -Name Publisher -Value $AppName
    Set-ItemProperty -Path $regUninst -Name DisplayIcon -Value $TargetExe
    Set-ItemProperty -Path $regUninst -Name InstallLocation -Value $installRoot
    Set-ItemProperty -Path $regUninst -Name UninstallString -Value $uninstallCmd
    Set-ItemProperty -Path $regUninst -Name QuietUninstallString -Value $quietCmd
    New-ItemProperty -Path $regUninst -Name NoModify -Value 1 -PropertyType DWord -Force | Out-Null
    New-ItemProperty -Path $regUninst -Name NoRepair -Value 1 -PropertyType DWord -Force | Out-Null
    New-Item -Path $regApp -Force | Out-Null
    Set-ItemProperty -Path $regApp -Name InstallDir -Value $installRoot
    Log 'registry written'
} catch {
    Log ("registry failed: " + $_.Exception.Message)
}

if (-not $Silent) {
    try {
        Add-Type -AssemblyName System.Windows.Forms | Out-Null
        $answer = [System.Windows.Forms.MessageBox]::Show(
            "RuleForge $AppVersion 已安装到：`n$installRoot`n`n桌面和开始菜单都有快捷方式。`n现在启动吗？",
            'RuleForge', 'YesNo', 'Information')
        if ($answer -eq 'Yes') { Start-Process -FilePath $TargetExe -WorkingDirectory $installRoot }
    } catch { }
}
Log 'done'
exit 0
