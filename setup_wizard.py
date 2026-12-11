"""
Government Schemes of India – AI Agent : Windows Setup wizard
Created by Anish CodeLab

Built into GovSchemesAI-Setup.exe by build_app.ps1. It carries the whole app (payload.zip) inside it.
Silent install for testing:  GovSchemesAI-Setup.exe --silent [--dir PATH] [--desktop-dir PATH] [--startmenu-dir PATH]
"""
import os
import shutil
import subprocess
import sys
import threading
import zipfile

import win_install as wi

BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
PAYLOAD = os.path.join(BASE, "payload.zip")
ICON_ICO = os.path.join(BASE, "images", "icon.ico")
ICON_PNG = os.path.join(BASE, "images", "icon.png")
NAVY, SAFFRON, GREEN, BG = "#12306B", "#FF9933", "#138808", "#F5F7FB"


def safe_dir(path: str) -> str:
    """Always install into a folder of our own, so uninstall never removes anything else."""
    path = os.path.abspath(os.path.expandvars(path.strip()))
    if os.path.basename(path).lower() != wi.APP_ID.lower():
        path = os.path.join(path, wi.APP_ID)
    return path


def install(target: str, desktop: str | None, startmenu: str | None, progress=lambda f: None) -> str:
    if os.path.isdir(target) and os.listdir(target) and not os.path.exists(os.path.join(target, wi.EXE_NAME)):
        raise RuntimeError(f"The folder is not empty:\n{target}\nPlease choose another folder.")
    wi.stop_running_app()
    shutil.rmtree(target, ignore_errors=True)            # clean upgrade
    os.makedirs(target, exist_ok=True)
    with zipfile.ZipFile(PAYLOAD) as z:
        items = z.infolist()
        for n, item in enumerate(items, 1):
            z.extract(item, target)
            if n % 40 == 0 or n == len(items):
                progress(n / len(items))
    exe = os.path.join(target, wi.EXE_NAME)
    icon = os.path.join(target, "_internal", "images", "icon.ico")
    links = []
    for folder in filter(None, (desktop, startmenu)):
        link = os.path.join(folder, wi.APP_NAME + ".lnk")
        wi.make_shortcut(link, exe, icon, target)
        links.append(link)
    wi.register(target, links)
    return exe


def run_silent(args: list[str]) -> None:
    def opt(name, default):
        return args[args.index(name) + 1] if name in args else default
    exe = install(safe_dir(opt("--dir", wi.default_install_dir())),
                  opt("--desktop-dir", wi.desktop_dir()), opt("--startmenu-dir", wi.start_menu_dir()))
    print("Installed:", exe)


class Wizard:
    def __init__(self):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.root = root = tk.Tk()
        root.title(f"{wi.APP_NAME} Setup")
        root.iconbitmap(ICON_ICO)
        root.geometry("620x470")
        root.resizable(False, False)
        root.configure(bg=BG)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TCheckbutton", background=BG, font=("Segoe UI", 10))
        style.configure("Bar.Horizontal.TProgressbar", troughcolor="#e3e7ee", background=NAVY, thickness=10)

        head = tk.Frame(root, bg="white")
        head.pack(fill="x")
        self.logo = tk.PhotoImage(file=ICON_PNG).subsample(7)
        tk.Label(head, image=self.logo, bg="white").pack(side="left", padx=18, pady=12)
        box = tk.Frame(head, bg="white")
        box.pack(side="left")
        tk.Label(box, text=wi.APP_NAME, font=("Segoe UI", 16, "bold"), fg=NAVY, bg="white").pack(anchor="w")
        tk.Label(box, text=f"Version {wi.VERSION}  ·  Setup", font=("Segoe UI", 10), fg="#5a6476",
                 bg="white").pack(anchor="w")
        bar = tk.Frame(root, height=4)
        bar.pack(fill="x")
        for c in (SAFFRON, "white", GREEN):
            tk.Frame(bar, bg=c, height=4).pack(side="left", fill="x", expand=True)

        self.body = tk.Frame(root, bg=BG)
        self.body.pack(fill="both", expand=True, padx=28, pady=18)
        foot = tk.Frame(root, bg=BG)
        foot.pack(fill="x", side="bottom", padx=28, pady=(0, 14))
        tk.Label(foot, text="Created by Anish CodeLab", font=("Segoe UI", 9, "bold"), fg=NAVY,
                 bg=BG).pack(side="left")
        self.buttons = tk.Frame(foot, bg=BG)
        self.buttons.pack(side="right")
        self.page_welcome()

    # ---------- helpers
    def clear(self):
        for w in (*self.body.winfo_children(), *self.buttons.winfo_children()):
            w.destroy()

    def button(self, text, cmd, primary=True):
        b = self.tk.Button(self.buttons, text=text, command=cmd, font=("Segoe UI", 10, "bold"), width=12,
                           relief="flat", cursor="hand2", bg=NAVY if primary else "#e3e7ee",
                           fg="white" if primary else NAVY, activebackground="#0d2350", activeforeground="white")
        b.pack(side="left", padx=(8, 0), ipady=4)
        return b

    def text(self, s, size=10, bold=False, color="#26303f", pady=(0, 8)):
        self.tk.Label(self.body, text=s, font=("Segoe UI", size, "bold" if bold else "normal"), fg=color, bg=BG,
                      justify="left", wraplength=560).pack(anchor="w", pady=pady)

    # ---------- pages
    def page_welcome(self):
        tk = self.tk
        self.clear()
        self.text("Welcome! This will install the app on your computer.", 12, True, NAVY)
        self.text("Find every central government scheme you are entitled to, chat in English, Hindi or "
                  "Hinglish, and the app remembers you every time you open it.", pady=(0, 14))
        self.text("Install folder", 10, True, pady=(0, 4))
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x", pady=(0, 12))
        self.dir_var = tk.StringVar(value=wi.default_install_dir())
        tk.Entry(row, textvariable=self.dir_var, font=("Segoe UI", 10), relief="solid", bd=1).pack(
            side="left", fill="x", expand=True, ipady=4)
        tk.Button(row, text="Browse…", command=self.browse, font=("Segoe UI", 9), relief="flat",
                  bg="#e3e7ee", fg=NAVY, cursor="hand2").pack(side="left", padx=(8, 0), ipady=3, ipadx=6)
        self.desk_var, self.menu_var = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        self.ttk.Checkbutton(self.body, text="Create a Desktop shortcut", variable=self.desk_var).pack(anchor="w")
        self.ttk.Checkbutton(self.body, text="Add to the Start menu", variable=self.menu_var).pack(anchor="w")
        self.text("Needs about 260 MB of space. No administrator rights needed.", 9, color="#5a6476", pady=(12, 0))
        self.button("Cancel", self.root.destroy, primary=False)
        self.button("Install", self.start_install)

    def browse(self):
        from tkinter import filedialog
        d = filedialog.askdirectory(initialdir=os.path.dirname(self.dir_var.get()))
        if d:
            self.dir_var.set(safe_dir(d))

    def start_install(self):
        target = safe_dir(self.dir_var.get())
        desktop = wi.desktop_dir() if self.desk_var.get() else None
        menu = wi.start_menu_dir() if self.menu_var.get() else None
        self.clear()
        self.text("Installing…", 12, True, NAVY)
        self.status = self.tk.StringVar(value="Copying app files")
        self.tk.Label(self.body, textvariable=self.status, font=("Segoe UI", 10), bg=BG, fg="#5a6476").pack(anchor="w")
        self.bar = self.ttk.Progressbar(self.body, style="Bar.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(fill="x", pady=16)

        def work():
            try:
                exe = install(target, desktop, menu, lambda f: self.root.after(0, self.bar.configure, {"value": f * 100}))
                self.root.after(0, self.page_done, exe)
            except Exception as e:
                self.root.after(0, self.page_error, str(e))
        threading.Thread(target=work, daemon=True).start()

    def page_done(self, exe):
        self.clear()
        self.text("Installation complete ✔", 13, True, GREEN)
        self.text(f"{wi.APP_NAME} is ready. Open it any time from the Desktop or the Start menu.")
        self.text("To remove it later: Settings › Apps › Installed apps.", 9, color="#5a6476")
        self.launch_var = self.tk.BooleanVar(value=True)
        self.ttk.Checkbutton(self.body, text="Open the app now", variable=self.launch_var).pack(anchor="w", pady=8)

        def finish():
            if self.launch_var.get():
                subprocess.Popen([exe], cwd=os.path.dirname(exe))
            self.root.destroy()
        self.button("Finish", finish)

    def page_error(self, msg):
        self.clear()
        self.text("Setup could not finish", 13, True, "#b42318")
        self.text(msg)
        self.button("Back", self.page_welcome, primary=False)
        self.button("Close", self.root.destroy)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    if "--silent" in sys.argv:
        run_silent(sys.argv)
    else:
        Wizard().run()
