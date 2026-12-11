"""
Install / uninstall helpers for the Windows app (used by setup_wizard.py and desktop_app.py).
Created by Anish CodeLab
"""
import os
import shutil
import subprocess
import winreg

APP_NAME = "Government Schemes AI Agent"
APP_ID = "GovSchemesAI"
PUBLISHER = "Anish CodeLab"
VERSION = "1.0.0"
EXE_NAME = "GovSchemesAI.exe"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}"
NO_WINDOW = subprocess.CREATE_NO_WINDOW


def default_install_dir() -> str:
    return os.path.join(os.environ["LOCALAPPDATA"], "Programs", APP_ID)


def desktop_dir() -> str:
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
                         capture_output=True, text=True, creationflags=NO_WINDOW)
    return out.stdout.strip() or os.path.join(os.path.expanduser("~"), "Desktop")


def start_menu_dir() -> str:
    return os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs")


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def make_shortcut(link_path: str, target: str, icon: str, workdir: str) -> None:
    os.makedirs(os.path.dirname(link_path), exist_ok=True)
    script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(link_path)});"
              f"$s.TargetPath={_ps_quote(target)};$s.WorkingDirectory={_ps_quote(workdir)};"
              f"$s.IconLocation={_ps_quote(icon)};$s.Description={_ps_quote(APP_NAME + ' - Created by ' + PUBLISHER)};"
              "$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, creationflags=NO_WINDOW)


def folder_size_kb(path: str) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    return total // 1024


def register(install_dir: str, shortcuts: list[str]) -> None:
    exe = os.path.join(install_dir, EXE_NAME)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        for name, value in (("DisplayName", APP_NAME), ("DisplayVersion", VERSION), ("Publisher", PUBLISHER),
                            ("DisplayIcon", exe), ("InstallLocation", install_dir),
                            ("UninstallString", f'"{exe}" --uninstall'),
                            ("Shortcuts", "|".join(shortcuts))):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, folder_size_kb(install_dir))
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)


def registered_info() -> dict:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
            return {n: winreg.QueryValueEx(k, n)[0] for n in ("InstallLocation", "Shortcuts")}
    except OSError:
        return {}


def stop_running_app() -> None:
    subprocess.run(["taskkill", "/F", "/IM", EXE_NAME, "/FI", f"PID ne {os.getpid()}"],
                   capture_output=True, creationflags=NO_WINDOW)


def uninstall(install_dir: str, delete_later: bool) -> None:
    """Removes shortcuts, the 'Installed apps' entry and the program folder. Saved chats are kept."""
    info = registered_info()
    for link in filter(None, info.get("Shortcuts", "").split("|")):
        if os.path.exists(link):
            os.remove(link)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass
    if delete_later:   # the running exe cannot delete its own folder, so a helper does it after we exit
        subprocess.Popen(f'cmd /c timeout /t 3 /nobreak >nul & rmdir /s /q "{install_dir}"',
                         creationflags=NO_WINDOW, cwd=os.environ.get("TEMP", "C:\\"))
    else:
        shutil.rmtree(install_dir, ignore_errors=True)
