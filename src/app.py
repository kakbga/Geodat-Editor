"""RuleForge desktop entry point.

Starts the local HTTP API and opens the UI in an Edge app-mode window (a
frameless Chromium window with its own profile), falling back to the default
browser when Edge is unavailable.

It also carries its own installer, so installing never depends on a temp folder:

  RuleForge.exe              launch the editor
  RuleForge.exe --install    copy into %LOCALAPPDATA%\\Programs\\RuleForge + shortcuts
  RuleForge.exe --uninstall  remove shortcuts, registry entry and files
  RuleForge.exe --serve      only run the HTTP server (tests / debugging)
  RuleForge.exe --browser    open the default browser instead of an app window
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)


def _prepare_paths() -> None:
    for base in (HERE, PARENT):
        vendor = os.path.join(base, "vendor")
        if os.path.isdir(vendor) and vendor not in sys.path:
            sys.path.insert(0, vendor)
    if HERE not in sys.path:
        sys.path.insert(0, HERE)


_prepare_paths()

from version import APP_VERSION

APP_NAME = "RuleForge"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\RuleForge"
APP_KEY = r"Software\RuleForge"


# --------------------------------------------------------------------- helpers

def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> str:
    """Directory that holds the running application files."""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return HERE


def install_dir() -> str:
    override = os.environ.get("RULEFORGE_INSTALL_DIR")
    if override:
        return override
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, APP_NAME)


def appdata_dir() -> str:
    """Writable per-user data directory (logs, Edge profile).

    Honours RULEFORGE_HOME for portable use and falls back to TEMP when the
    profile directory is read-only (locked-down machines, test sandboxes).
    """
    candidates = [
        os.environ.get("RULEFORGE_HOME"),
        os.path.join(os.environ.get("APPDATA") or "", APP_NAME) if os.environ.get("APPDATA") else None,
        os.path.join(os.environ.get("LOCALAPPDATA") or "", APP_NAME) if os.environ.get("LOCALAPPDATA") else None,
        os.path.join(tempfile.gettempdir(), APP_NAME),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        try:
            os.makedirs(candidate, exist_ok=True)
            probe = os.path.join(candidate, ".write-test")
            with open(probe, "w", encoding="utf-8") as fh:
                fh.write("ok")
            os.remove(probe)
            return candidate
        except Exception:
            continue
    return tempfile.gettempdir()


def log(message: str) -> None:
    try:
        log_dir = os.path.join(appdata_dir(), "logs")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "app.log"), "a", encoding="utf-8") as fh:
            fh.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + message + "\n")
    except Exception:
        pass
    try:
        if sys.stdout is not None:
            print(message, flush=True)
    except Exception:
        pass


def log_exception(exc_type, exc_value, exc_tb) -> None:
    try:
        log_dir = os.path.join(appdata_dir(), "logs")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "error.log"), "a", encoding="utf-8") as fh:
            fh.write(time.strftime("[%Y-%m-%d %H:%M:%S] "))
            traceback.print_exception(exc_type, exc_value, exc_tb, file=fh)
    except Exception:
        pass


sys.excepthook = log_exception


def message(title: str, text: str, error: bool = False, silent: bool = False) -> None:
    log(f"{title}: {text}")
    if silent:
        return
    try:
        flags = 0x10 if error else 0x40  # MB_ICONERROR / MB_ICONINFORMATION
        ctypes.windll.user32.MessageBoxW(None, text, title, flags)
    except Exception:
        pass


def run_powershell(script: str, env_extra: dict[str, str]) -> bool:
    env = dict(os.environ)
    env.update(env_extra)
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True, text=True, timeout=60, env=env)
        if result.returncode != 0:
            log(f"powershell failed ({result.returncode}): {result.stderr.strip()[:400]}")
            return False
        return True
    except Exception:
        log_exception(*sys.exc_info())
        return False


def register_uninstall(install_path: str) -> bool:
    import winreg

    exe = os.path.join(install_path, f"{APP_NAME}.exe")
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
            winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, exe)
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, install_path)
            winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{exe}" --uninstall')
            winreg.SetValueEx(key, "QuietUninstallString", 0, winreg.REG_SZ,
                              f'"{exe}" --uninstall --silent')
            winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, APP_KEY) as key:
            winreg.SetValueEx(key, "InstallDir", 0, winreg.REG_SZ, install_path)
        return True
    except Exception:
        log_exception(*sys.exc_info())
        return False


def unregister_uninstall() -> bool:
    import winreg

    ok = True
    for path in (UNINSTALL_KEY, APP_KEY):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
        except FileNotFoundError:
            pass
        except Exception:
            log_exception(*sys.exc_info())
            ok = False
    return ok


def create_shortcuts(target_dir: str) -> bool:
    exe = os.path.join(target_dir, f"{APP_NAME}.exe")
    programs = os.path.join(os.environ.get("APPDATA") or "", "Microsoft", "Windows",
                            "Start Menu", "Programs", APP_NAME)
    script = r"""
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$exe = $env:RF_EXE
$programs = $env:RF_PROGRAMS
New-Item -ItemType Directory -Force -Path $programs | Out-Null
$lnk = $shell.CreateShortcut((Join-Path $programs 'RuleForge.lnk'))
$lnk.TargetPath = $exe
$lnk.WorkingDirectory = $env:RF_TARGET
$lnk.Description = 'RuleForge 规则文件编辑器'
$lnk.IconLocation = "$exe,0"
$lnk.Save()
$un = $shell.CreateShortcut((Join-Path $programs '卸载 RuleForge.lnk'))
$un.TargetPath = $exe
$un.Arguments = '--uninstall'
$un.WorkingDirectory = $env:RF_TARGET
$un.Save()
$desktop = [Environment]::GetFolderPath('Desktop')
if ($desktop) {
  $d = $shell.CreateShortcut((Join-Path $desktop 'RuleForge.lnk'))
  $d.TargetPath = $exe
  $d.WorkingDirectory = $env:RF_TARGET
  $d.IconLocation = "$exe,0"
  $d.Save()
}
"""
    return run_powershell(script, {
        "RF_EXE": exe,
        "RF_TARGET": target_dir,
        "RF_PROGRAMS": programs,
    })


def remove_shortcuts() -> None:
    script = r"""
$programs = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\RuleForge'
if (Test-Path $programs) { Remove-Item -LiteralPath $programs -Recurse -Force }
$desktop = [Environment]::GetFolderPath('Desktop')
if ($desktop) {
  $lnk = Join-Path $desktop 'RuleForge.lnk'
  if (Test-Path $lnk) { Remove-Item -LiteralPath $lnk -Force }
}
"""
    run_powershell(script, {})


# -------------------------------------------------------------------- install

def do_install(silent: bool = False) -> int:
    src = app_dir()
    dst = install_dir()
    if not is_frozen():
        message(APP_NAME, "请使用打包后的 RuleForge.exe 进行安装。", error=True, silent=silent)
        return 2
    if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(dst)):
        message(APP_NAME, f"{APP_NAME} 已经安装在这个位置。", silent=silent)
        return 0
    try:
        os.makedirs(dst, exist_ok=True)
        shutil.copytree(src, dst, dirs_exist_ok=True)
    except Exception as exc:
        log("install copy failed: " + traceback.format_exc())
        message(APP_NAME, f"复制文件失败：{exc}\n\n目标目录：{dst}\n日志目录：{appdata_dir()}", error=True, silent=silent)
        return 1

    create_shortcuts(dst)
    register_uninstall(dst)

    if not silent:
        exe = os.path.join(dst, f"{APP_NAME}.exe")
        choice = ctypes.windll.user32.MessageBoxW(
            None,
            f"{APP_NAME} {APP_VERSION} 已安装到：\n{dst}\n\n现在启动吗？",
            APP_NAME, 0x44)  # MB_YESNO | MB_ICONINFORMATION
        if choice == 6:  # IDYES
            try:
                subprocess.Popen([exe])
            except Exception:
                log_exception(*sys.exc_info())
    return 0


def do_uninstall(silent: bool = False) -> int:
    target = app_dir() if is_frozen() else install_dir()
    if not silent:
        choice = ctypes.windll.user32.MessageBoxW(
            None,
            f"确定卸载 {APP_NAME}？\n\n将删除：{target}\n"
            f"以及开始菜单、桌面快捷方式和卸载注册项。\n规则文件不会被删除。",
            APP_NAME, 0x44 | 0x100)  # MB_YESNO | MB_DEFBUTTON2
        if choice != 6:
            return 0

    remove_shortcuts()
    unregister_uninstall()

    # delete the folder after this process exits (a running exe cannot delete itself)
    if os.path.isdir(target):
        subprocess.Popen(
            f'cmd /c ping -n 2 127.0.0.1 >nul & rmdir /s /q "{target}"',
            shell=True, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0x00000008))

    if not silent:
        message(APP_NAME, f"{APP_NAME} 已卸载。")
    return 0


# --------------------------------------------------------------------- window

def find_edge() -> str | None:
    candidates = [
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                     "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _visible_windows() -> list[tuple[int, str]]:
    """(hwnd, title) for every visible top-level window."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        result: list[tuple[int, str]] = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            result.append((int(hwnd), buffer.value))
            return True

        user32.EnumWindows(callback_type(callback), 0)
        return result
    except Exception:
        log_exception(*sys.exc_info())
        return []


def _is_app_window(title: str) -> bool:
    return bool(title) and (APP_NAME in title or title.startswith("127.0.0.1"))


def _window_alive(hwnd: int) -> bool:
    try:
        import ctypes
        user32 = ctypes.windll.user32
        return bool(user32.IsWindow(hwnd)) and bool(user32.IsWindowVisible(hwnd))
    except Exception:
        return False


def open_edge_app(url: str) -> bool:
    """Show the UI in an Edge app window and wait until that window is closed.

    Chromium's launcher often exits right after handing the window to an already
    running browser process (code 0).  Watching the process therefore produced a
    false "Edge failed" and pushed the UI into a browser tab, so instead we watch
    the window itself: snapshot existing windows, launch, then wait for a new
    window whose title is ours and follow it until it disappears.
    """
    edge = find_edge()
    if not edge:
        log("Edge not found")
        return False

    before = {hwnd for hwnd, title in _visible_windows() if _is_app_window(title)}
    profile = os.path.join(appdata_dir(), "browser-%d" % (int(time.time() * 1000) % 1000000))
    try:
        os.makedirs(profile, exist_ok=True)
    except Exception:
        log_exception(*sys.exc_info())
        return False

    try:
        proc = subprocess.Popen([
            edge,
            "--app=" + url,
            "--user-data-dir=" + profile,
            "--window-size=1280,860",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=Translate,msEdgeIdentitySignedOut",
            "--disable-sync",
        ])
    except Exception:
        log_exception(*sys.exc_info())
        return False

    hwnd = 0
    deadline = time.time() + 20
    while time.time() < deadline:
        for handle, title in _visible_windows():
            if handle not in before and _is_app_window(title):
                hwnd = handle
                break
        if hwnd:
            break
        time.sleep(0.4)

    if not hwnd:
        log("no app window appeared within 20s")
        try:
            if proc.poll() is None:
                proc.terminate()
        except Exception:
            pass
        return False

    log("app window opened")
    while _window_alive(hwnd):
        time.sleep(0.5)
    log("app window closed")
    try:
        if proc.poll() is None:
            proc.terminate()
    except Exception:
        pass
    try:
        shutil.rmtree(profile, ignore_errors=True)
    except Exception:
        pass
    return True


# ----------------------------------------------------------------------- main

def main(argv: list[str]) -> int:
    silent = "--silent" in argv
    if "--install" in argv:
        return do_install(silent)
    if "--uninstall" in argv:
        return do_uninstall(silent)

    from server import find_free_port, make_server

    serve_only = "--serve" in argv
    use_browser = "--browser" in argv
    preferred = 0
    for index, arg in enumerate(argv):
        if arg == "--port" and index + 1 < len(argv):
            try:
                preferred = int(argv[index + 1])
            except ValueError:
                preferred = 0

    port = find_free_port(preferred)
    server = make_server(port)
    thread = threading.Thread(target=server.serve_forever, name="ruleforge-http", daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/"
    log(f"{APP_NAME} {APP_VERSION} serving at {url}")

    try:
        if serve_only:
            while True:
                time.sleep(0.5)
        if use_browser:
            webbrowser.open(url)
            while True:
                time.sleep(0.5)
        if open_edge_app(url):
            return 0
        log("Edge unavailable, opening the default browser")
        webbrowser.open(url)
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        return 0
    finally:
        server.shutdown()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
