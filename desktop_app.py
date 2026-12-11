"""
Government Schemes of India – AI Agent : Desktop App
Created by Anish CodeLab

Opens the Streamlit website inside its own app window (no browser needed).
Run directly:   python desktop_app.py
Build an .exe:  see build_app.ps1
"""
import os
import socket
import subprocess
import sys
import time

APP_TITLE = "Government Schemes of India – AI Agent"
FROZEN = getattr(sys, "frozen", False)
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
APP_FILE = os.path.join(BASE_DIR, "app.py")
ICON = os.path.join(BASE_DIR, "images", "icon.ico")


def data_dir() -> str:
    """Saved chats live in the user's AppData folder, so they survive closing and updating the app."""
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(root, "GovSchemesAI")
    os.makedirs(path, exist_ok=True)
    return path


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(port: int, timeout: float = 60) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.25)
    return False


def run_server(port: int) -> None:
    """Runs Streamlit in this process (used by the child process the window starts)."""
    from streamlit.web import cli as stcli
    sys.argv = ["streamlit", "run", APP_FILE,
                "--server.port", str(port), "--server.address", "127.0.0.1",
                "--server.headless", "true", "--global.developmentMode", "false",
                "--browser.gatherUsageStats", "false", "--server.fileWatcherType", "none"]
    sys.exit(stcli.main())


def start_server(port: int) -> subprocess.Popen:
    env = dict(os.environ, HAQ_DB_PATH=os.path.join(data_dir(), "haq_memory.db"))
    cmd = [sys.executable] if FROZEN else [sys.executable, os.path.abspath(__file__)]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    return subprocess.Popen(cmd + ["--server", str(port)], env=env, cwd=BASE_DIR, creationflags=flags)


def splash_html() -> str:
    """Loading screen shown while the app starts."""
    import base64
    with open(os.path.join(BASE_DIR, "images", "icon.png"), "rb") as f:
        logo = base64.b64encode(f.read()).decode()
    return f"""<!DOCTYPE html><html><body style="margin:0;height:100vh;display:flex;flex-direction:column;
align-items:center;justify-content:center;background:#F5F7FB;font-family:'Segoe UI',sans-serif;color:#12306B">
<img src="data:image/png;base64,{logo}" style="width:170px;height:170px;border-radius:50%;
box-shadow:0 6px 24px rgba(18,48,107,.25)">
<div style="font-size:26px;font-weight:700;margin-top:26px">{APP_TITLE}</div>
<div style="margin-top:22px;width:220px;height:5px;border-radius:5px;background:#e3e7ee;overflow:hidden">
<div style="width:40%;height:100%;background:linear-gradient(90deg,#FF9933,#12306B,#138808);
animation:m 1.2s ease-in-out infinite alternate"></div></div>
<div style="margin-top:14px;color:#5a6476">Starting, please wait…</div>
<div style="position:fixed;bottom:22px;font-size:13px;color:#5a6476">Created by Anish CodeLab</div>
<style>@keyframes m{{from{{margin-left:0}}to{{margin-left:60%}}}}</style></body></html>"""


def run_uninstall(quiet: bool) -> None:
    import win_install as wi
    install_dir = os.path.dirname(sys.executable)
    registered = wi.registered_info().get("InstallLocation", "")
    if not FROZEN or not registered or os.path.normcase(os.path.abspath(registered)) != os.path.normcase(install_dir):
        print("This copy of the app is not installed, so there is nothing to uninstall.")
        return
    if not quiet:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        ok = messagebox.askyesno(f"Uninstall {wi.APP_NAME}",
                                 f"Remove {wi.APP_NAME} from this PC?\n\nSaved chats and profiles are kept.")
        if not ok:
            return
    wi.stop_running_app()
    wi.uninstall(install_dir, delete_later=True)
    if not quiet:
        messagebox.showinfo(wi.APP_NAME, f"{wi.APP_NAME} was removed from this PC.")


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] == "--server":
        run_server(int(sys.argv[2]))
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "--uninstall":
        run_uninstall(quiet="--quiet" in sys.argv)
        return

    import webview

    port = free_port()
    server = start_server(port)
    try:
        window = webview.create_window(APP_TITLE, html=splash_html(), width=1360, height=860,
                                       min_size=(900, 640), background_color="#F5F7FB")

        def open_app():
            if wait_for(port):
                window.load_url(f"http://127.0.0.1:{port}")
            else:
                window.load_html("<h2 style='font-family:Segoe UI;color:#b42318;padding:40px'>"
                                 "The app could not start. Please close it and open it again.</h2>")

        webview.start(open_app, icon=ICON)
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    main()
