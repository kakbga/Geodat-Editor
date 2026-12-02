; RuleForge NSIS installer (machine-wide, needs administrator)
;
; Deliberately does NOT call WriteUninstaller: NSIS writes that stub through the
; %TEMP% folder, which fails on machines where the launcher inherited a
; read-only/sandboxed temp directory ("Error writing temporary file").  The app
; uninstalls itself instead via `RuleForge.exe --uninstall`, so the installer
; needs no temp writes of its own.
Unicode true
!include "MUI2.nsh"

!define APP_NAME "RuleForge"
!ifndef APP_VERSION
!define APP_VERSION "2.7.4"
!endif
!define APP_PUBLISHER "RuleForge"
!define APP_EXE "RuleForge.exe"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\RuleForge"

Name "${APP_NAME} ${APP_VERSION}"
BrandingText "RuleForge 规则文件编辑器"
OutFile "..\dist\RuleForge_${APP_VERSION}_x64-setup.exe"
InstallDir "$PROGRAMFILES64\RuleForge"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
SetCompressorDictSize 32

VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey "ProductName" "${APP_NAME}"
VIAddVersionKey "ProductVersion" "${APP_VERSION}"
VIAddVersionKey "FileDescription" "RuleForge 安装程序"
VIAddVersionKey "FileVersion" "${APP_VERSION}"
VIAddVersionKey "LegalCopyright" "${APP_PUBLISHER}"

!define MUI_ICON "..\assets\ruleforge.ico"
!define MUI_UNICON "..\assets\ruleforge.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "立即启动 RuleForge"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_LICENSE "..\build\license.txt"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH


; This stub is 32-bit: without SetRegView the HKLM writes land in WOW6432Node,
; while the (64-bit) uninstall.exe deletes the 64-bit view -> leftover ARP entry.
Function .onInit
  SetRegView 64
FunctionEnd

!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

Section "RuleForge" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File /r "..\dist\RuleForge\*.*"
  File "..\build\README.txt"

  SetShellVarContext all
  CreateDirectory "$SMPROGRAMS\RuleForge"
  CreateShortcut "$SMPROGRAMS\RuleForge\RuleForge.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortcut "$DESKTOP\RuleForge.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortcut "$SMPROGRAMS\RuleForge\卸载 RuleForge.lnk" "$INSTDIR\uninstall.exe"

  WriteRegStr HKLM "Software\RuleForge" "InstallDir" "$INSTDIR"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKLM "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\uninstall.exe,0"
  WriteRegStr HKLM "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoRepair" 1
  WriteRegDWORD HKLM "${UNINST_KEY}" "EstimatedSize" 24000
SectionEnd


