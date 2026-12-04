#!/usr/bin/env python3
"""
Lumen File Explorer
===================
A Tkinter file explorer with search, type filters, live photo / video preview,
animated gradients and safe (confirmed) deletion.

Run:
    python lumen_explorer.py            # starts in your home folder
    python lumen_explorer.py C:\\some\\dir

Optional extras (the app still runs without them):
    pip install pillow opencv-python send2trash pygame-ce pypdfium2
      Pillow        -> JPG/WEBP/BMP previews, animated GIFs, full-view lightbox
      opencv-python -> live (silent) video preview with play / pause / seek
      send2trash    -> deleted items go to the Recycle Bin instead of being erased
      pygame-ce     -> play music (MP3, WAV, OGG, FLAC) with pause, seek and volume
      pypdfium2     -> PDF page preview with Prev / Next

Keyboard:
    Ctrl+F search   Ctrl+L path bar   F5 refresh   Alt+Left/Right history
    Alt+Up / Backspace parent folder  Enter open   Delete delete   Space play/pause
"""

import os
import re
import sys
import math
import time
import random
import shutil
import fnmatch
import threading
import subprocess
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox, simpledialog

try:
    from PIL import Image, ImageTk, ImageOps, ImageSequence
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

try:
    from send2trash import send2trash
    HAS_TRASH = True
except ImportError:
    HAS_TRASH = False

try:
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame
    HAS_AUDIO = True
except ImportError:
    HAS_AUDIO = False

try:
    import pypdfium2 as pdfium
    HAS_PDF = True
except ImportError:
    HAS_PDF = False


# --------------------------------------------------------------------------- #
#  Look & feel
# --------------------------------------------------------------------------- #
APP_NAME = "Lumen File Explorer"
IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
UI = "Segoe UI" if IS_WIN else ("Helvetica Neue" if IS_MAC else "DejaVu Sans")
MONO = "Consolas" if IS_WIN else ("Menlo" if IS_MAC else "DejaVu Sans Mono")

C = dict(
    bg="#0d0e1c", panel="#151731", panel2="#1d2042", zebra="#181a39",
    line="#2c3066", fg="#eceeff", muted="#8a8fc4",
    danger="#ff4d6d", ok="#2ec4b6", warn="#ffb703",
)

THEMES = {
    "Aurora": dict(accent="#7c5cff", stops=["#7c5cff", "#22d3ee", "#3ddc97", "#a855f7"]),
    "Sunset": dict(accent="#ff6b4a", stops=["#ff5f6d", "#ffc371", "#ff7a59", "#c850c0"]),
    "Ocean":  dict(accent="#3b82f6", stops=["#0ea5e9", "#6366f1", "#06b6d4", "#2563eb"]),
    "Neon":   dict(accent="#f72585", stops=["#f72585", "#7209b7", "#4361ee", "#4cc9f0"]),
    "Forest": dict(accent="#16a34a", stops=["#134e5e", "#71b280", "#22c55e", "#0f766e"]),
}

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico"}
VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".wmv", ".m4v", ".flv", ".mpg", ".mpeg"}
AUDIO_EXT = {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"}
PLAYABLE_AUDIO = {".mp3", ".wav", ".ogg", ".flac"}          # what pygame can play in-app
ARCHIVE_EXT = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"}
TEXT_EXT = {".txt", ".py", ".md", ".json", ".csv", ".log", ".ini", ".cfg", ".yaml", ".yml",
            ".xml", ".html", ".css", ".js", ".ts", ".java", ".c", ".cpp", ".h", ".sh",
            ".bat", ".toml", ".sql", ".rst"}

# kind -> (glyph, colour)
TYPE_STYLE = {
    "dir":     ("▣", "#ffd166"),
    "image":   ("◩", "#06d6a0"),
    "video":   ("▶", "#ff5c8a"),
    "pdf":     ("◧", "#ff8a5b"),
    "py":      ("◆", "#4cc9f0"),
    "text":    ("▤", "#c9cbe8"),
    "audio":   ("♪", "#f9a8d4"),
    "archive": ("◫", "#b388ff"),
    "other":   ("○", "#9ea3d6"),
}

FILTERS = [
    ("All",     lambda e: True),
    ("Folders", lambda e: e["is_dir"]),
    (".txt",    lambda e: e["ext"] == ".txt"),
    (".py",     lambda e: e["ext"] == ".py"),
    (".pdf",    lambda e: e["ext"] == ".pdf"),
    ("Images",  lambda e: e["kind"] == "image"),
    ("Videos",  lambda e: e["kind"] == "video"),
    ("Music",   lambda e: e["kind"] == "audio"),
]
FILTER_MAP = dict(FILTERS)

SORT_KEYS = {
    "Name":     lambda e: (e.get("rel") or e["name"]).lower(),
    "Size":     lambda e: e["size"],
    "Modified": lambda e: e["mtime"],
    "Type":     lambda e: (e["ext"], e["name"].lower()),
}

# Next to the script, or next to LumenExplorer.exe when packaged with PyInstaller
APP_DIR = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
           else os.path.dirname(os.path.abspath(__file__)))
SAMPLE_DIR = os.path.join(APP_DIR, "Sample Media")
SPIN = "◐◓◑◒"
MAX_RECURSIVE = 5000
PY_KW = (r"\b(False|None|True|and|as|assert|async|await|break|class|continue|def|del|elif|"
         r"else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|"
         r"raise|return|try|while|with|yield|self)\b")


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #
def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(c):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in c)


def blend(a, b, t):
    a, b = hex_to_rgb(a), hex_to_rgb(b)
    return rgb_to_hex([a[i] + (b[i] - a[i]) * t for i in range(3)])


def cyclic_color(stops, t):
    """Smoothly interpolate around a closed loop of RGB stops (t wraps at 1)."""
    n = len(stops)
    x = (t % 1.0) * n
    i = int(x) % n
    f = x - int(x)
    f = (1 - math.cos(math.pi * f)) / 2
    a, b = stops[i], stops[(i + 1) % n]
    return rgb_to_hex([a[k] + (b[k] - a[k]) * f for k in range(3)])


def human_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def fmt_time(ts):
    return time.strftime("%d %b %Y %H:%M", time.localtime(ts))


def fmt_duration(sec):
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


def kind_of(ext, is_dir):
    if is_dir:
        return "dir"
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext == ".pdf":
        return "pdf"
    if ext == ".py":
        return "py"
    if ext in TEXT_EXT:
        return "text"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in ARCHIVE_EXT:
        return "archive"
    return "other"


def make_entry(path, de=None):
    try:
        if de is not None:
            st, is_dir, name = de.stat(), de.is_dir(), de.name
        else:
            st, is_dir, name = os.stat(path), os.path.isdir(path), os.path.basename(path)
    except OSError:
        return None
    ext = "" if is_dir else os.path.splitext(name)[1].lower()
    attrs = getattr(st, "st_file_attributes", 0)
    return {
        "name": name, "path": path, "is_dir": is_dir,
        "size": 0 if is_dir else st.st_size,
        "mtime": st.st_mtime, "ctime": st.st_ctime,
        "ext": ext, "kind": kind_of(ext, is_dir),
        "hidden": name.startswith(".") or bool(attrs & 2),
    }


def parse_query(q):
    return [t.strip().lower() for t in q.split(",") if t.strip()]


def match_terms(name, ext, terms):
    """Comma-separated terms, any may match: 'report', '.py', '*.pdf', 'img_20*'."""
    if not terms:
        return True
    n = name.lower()
    for t in terms:
        if "*" in t or "?" in t:
            if fnmatch.fnmatch(n, t):
                return True
        elif t.startswith(".") and len(t) > 1:
            if ext == t or n.endswith(t):
                return True
        elif t in n:
            return True
    return False


def known_folder(name):
    home = os.path.expanduser("~")
    cands = [os.path.join(home, name)]
    onedrive = os.environ.get("OneDrive")
    if onedrive:
        cands.insert(0, os.path.join(onedrive, name))
    for c in cands:
        if os.path.isdir(c):
            return c
    return None


def open_path(path):
    if IS_WIN:
        os.startfile(path)  # noqa: S606 - opening the user's chosen file is the feature
    elif IS_MAC:
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def load_photo(path, max_w, max_h):
    """Load an image scaled to fit (max_w, max_h). Returns (PhotoImage, (orig_w, orig_h))."""
    if HAS_PIL:
        with Image.open(path) as im:
            size = im.size
            im.draft("RGB", (max_w * 2, max_h * 2))       # fast JPEG decode
            img = ImageOps.exif_transpose(im).convert("RGBA")
        img.thumbnail((max(1, max_w), max(1, max_h)))
        return ImageTk.PhotoImage(img), size
    if os.path.splitext(path)[1].lower() not in (".png", ".gif"):
        raise RuntimeError("Install Pillow to preview this image type")
    photo = tk.PhotoImage(file=path)
    size = (photo.width(), photo.height())
    f = max(1, math.ceil(max(size[0] / max_w, size[1] / max_h)))
    return (photo.subsample(f) if f > 1 else photo), size


# --------------------------------------------------------------------------- #
#  Custom widgets
# --------------------------------------------------------------------------- #
class GradientBanner(tk.Canvas):
    """A canvas that paints a continuously flowing multi-stop gradient,
    optional drifting sparkles and a title."""

    def __init__(self, master, stops, height=90, n=96, title=None, subtitle=None,
                 particles=0, speed=0.0035):
        super().__init__(master, height=height, highlightthickness=0, bd=0, bg=stops[0])
        self.stops = [hex_to_rgb(s) for s in stops]
        self.n, self.speed, self.phase = n, speed, 0.0
        self.title, self.subtitle, self.n_particles = title, subtitle, particles
        self.rects, self.parts, self._bw = [], [], 0
        self.bind("<Configure>", self._build)
        self._job = self.after(40, self._tick)

    def set_stops(self, stops):
        self.stops = [hex_to_rgb(s) for s in stops]

    def _build(self, _=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2 or (w == self._bw and self.rects):
            return
        self._bw = w
        self.delete("all")
        self.rects, self.parts = [], []
        step = w / self.n
        for i in range(self.n):
            self.rects.append(self.create_rectangle(int(i * step), 0, int((i + 1) * step) + 1, h,
                                                    width=0, outline=""))
        for _ in range(self.n_particles):
            r = random.uniform(1.4, 3.4)
            self.parts.append([self.create_oval(0, 0, 0, 0, width=0, outline=""),
                               random.uniform(0, w), random.uniform(8, h - 8), r,
                               random.uniform(0.25, 1.0), random.uniform(0, 6.28)])
        if self.title:
            ty = h * 0.40
            self.create_text(31, ty + 2, text=self.title, anchor="w", fill="#140b2e",
                             font=(UI, 20, "bold"))
            self.create_text(29, ty, text=self.title, anchor="w", fill="#ffffff",
                             font=(UI, 20, "bold"))
        if self.subtitle:
            self.create_text(31, h * 0.74, text=self.subtitle, anchor="w", fill="#f6f4ff",
                             font=(UI, 10))
        self._paint()

    def _paint(self):
        n = max(len(self.rects), 1)
        for i, r in enumerate(self.rects):
            self.itemconfig(r, fill=cyclic_color(self.stops, i / n * 0.55 + self.phase))
        w = max(self._bw, 1)
        for p in self.parts:
            pid, x, y, r, v, ph = p
            x = x + v if x + v < w + 6 else -6
            p[1], p[5] = x, ph + 0.08
            yy = y + math.sin(p[5]) * 3
            self.coords(pid, x - r, yy - r, x + r, yy + r)
            base = cyclic_color(self.stops, x / w * 0.55 + self.phase)
            self.itemconfig(pid, fill=blend(base, "#ffffff", 0.55 + 0.3 * math.sin(p[5])))

    def _tick(self):
        try:
            self.phase = (self.phase + self.speed) % 1.0
            self._paint()
            self._job = self.after(40, self._tick)
        except tk.TclError:
            pass

    def destroy(self):
        try:
            self.after_cancel(self._job)
        except (tk.TclError, ValueError):
            pass
        super().destroy()


class HoverButton(tk.Label):
    """Flat label-button with hover / press feedback."""

    def __init__(self, master, text, command=None, bg=None, hover=None, fg=None,
                 font=None, padx=12, pady=6, anchor="center"):
        super().__init__(master, text=text, bg=bg, fg=fg or C["fg"], font=font or (UI, 10, "bold"),
                         padx=padx, pady=pady, cursor="hand2", anchor=anchor, bd=0)
        self.command, self._bg, self._hover = command, bg, hover or bg
        self.bind("<Enter>", lambda e: self.config(bg=self._hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))
        self.bind("<ButtonPress-1>", lambda e: self.config(bg=blend(self._hover, "#000000", 0.18)))
        self.bind("<ButtonRelease-1>", self._release)

    def _release(self, e):
        inside = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        self.config(bg=self._hover if inside else self._bg)
        if inside and self.command:
            self.command()

    def set_colors(self, bg, hover=None, fg=None):
        self._bg, self._hover = bg, hover or bg
        self.config(bg=bg, fg=fg or self.cget("fg"))


class Tooltip:
    def __init__(self, widget, text):
        self.w, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _):
        self.job = self.w.after(550, self._show)

    def _show(self):
        x = self.w.winfo_rootx() + 8
        y = self.w.winfo_rooty() + self.w.winfo_height() + 6
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg=C["panel2"], fg=C["fg"], font=(UI, 9),
                 padx=8, pady=4, highlightthickness=1, highlightbackground=C["line"]).pack()

    def _hide(self, _=None):
        if self.job:
            self.w.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class Lightbox(tk.Toplevel):
    """Full-view image viewer with arrow-key navigation and a slideshow."""

    BG = "#07070d"

    def __init__(self, app, items, index):
        super().__init__(app.root)
        self.app, self.items, self.i = app, items, index
        self.photo, self.slide_job, self.fx_job, self.resize_job = None, None, None, None
        self.configure(bg=self.BG)
        self.title("Full view")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = int(sw * 0.82), int(sh * 0.82)
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 3}")
        self.transient(app.root)

        self.strip = GradientBanner(self, app.T["stops"], height=4, n=40)
        self.strip.pack(fill="x")
        self.canvas = tk.Canvas(self, bg=self.BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

        bar = tk.Frame(self, bg="#0f1020", pady=8)
        bar.pack(fill="x")
        acc = app.T["accent"]
        mk = lambda t, cmd, bg="#1d2042": HoverButton(bar, t, cmd, bg=bg, hover=blend(bg, "#ffffff", .15))
        mk("◀  Prev", lambda: self.step(-1)).pack(side="left", padx=(14, 6))
        mk("Next  ▶", lambda: self.step(1)).pack(side="left", padx=6)
        self.slide_btn = mk("▷  Slideshow", self.toggle_slideshow, acc)
        self.slide_btn.pack(side="left", padx=6)
        mk("✕  Close", self.destroy).pack(side="right", padx=14)
        mk("Open", lambda: self.app.open_file(self.items[self.i]["path"])).pack(side="right", padx=6)
        self.cap = tk.Label(bar, bg="#0f1020", fg=C["fg"], font=(UI, 10))
        self.cap.pack(side="left", padx=16)

        for key, fn in (("<Left>", lambda e: self.step(-1)), ("<Right>", lambda e: self.step(1)),
                        ("<Escape>", lambda e: self.destroy()), ("<space>", lambda e: self.toggle_slideshow())):
            self.bind(key, fn)
        self.canvas.bind("<Configure>", self._on_resize)
        self.focus_set()
        self.after(80, self.show)

    def _on_resize(self, _):
        if self.resize_job:
            self.after_cancel(self.resize_job)
        self.resize_job = self.after(150, self.show)

    def show(self):
        e = self.items[self.i]
        c = self.canvas
        c.delete("all")
        cw, ch = max(c.winfo_width(), 200), max(c.winfo_height(), 200)
        try:
            self.photo, size = load_photo(e["path"], cw - 40, ch - 40)
        except Exception as ex:  # noqa: BLE001 - show any decode error to the user
            c.create_text(cw / 2, ch / 2, text=f"Can't display this image\n{ex}", fill=C["muted"],
                          font=(UI, 12), justify="center")
            self.cap.config(text=e["name"])
            return
        c.create_image(cw / 2, ch / 2, image=self.photo)
        self.cap.config(text=f"{e['name']}    ·    {self.i + 1} / {len(self.items)}    ·    "
                             f"{size[0]} × {size[1]} px")
        # cinematic wipe-in
        cover = c.create_rectangle(0, 0, cw, ch, fill=self.BG, outline="")

        def wipe(k=0):
            try:
                if k > 14:
                    c.delete(cover)
                    return
                t = 1 - (1 - k / 14) ** 3
                c.coords(cover, cw * t, 0, cw, ch)
                self.fx_job = self.after(16, lambda: wipe(k + 1))
            except tk.TclError:
                pass
        wipe()

    def step(self, d):
        self.i = (self.i + d) % len(self.items)
        self.show()

    def toggle_slideshow(self):
        if self.slide_job:
            self.after_cancel(self.slide_job)
            self.slide_job = None
            self.slide_btn.config(text="▷  Slideshow")
            return
        self.slide_btn.config(text="❚❚  Pause")

        def tick():
            self.step(1)
            self.slide_job = self.after(3000, tick)
        self.slide_job = self.after(1500, tick)

    def destroy(self):
        for j in (self.slide_job, self.fx_job, self.resize_job):
            if j:
                try:
                    self.after_cancel(j)
                except (tk.TclError, ValueError):
                    pass
        super().destroy()


# --------------------------------------------------------------------------- #
#  Main application
# --------------------------------------------------------------------------- #
class FileExplorer:
    def __init__(self, root, start_dir=None):
        self.root = root
        self.theme_name = "Aurora"
        self.T = THEMES[self.theme_name]
        self.S = root.winfo_fpixels("1i") / 96.0           # DPI scale

        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = min(self.px(1380), int(sw * 0.92)), min(self.px(860), int(sh * 0.80))   # leave room for the taskbar
        root.title(APP_NAME)
        root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 4)}")
        if IS_WIN:
            root.state("zoomed")          # open maximized: always fits the screen, above the taskbar
        root.minsize(min(self.px(1040), sw), min(self.px(620), sh))
        root.configure(bg=C["bg"])
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        # state
        self.cwd, self.history, self.hist_idx, self.recent = "", [], -1, []
        self.entries, self.shown = [], []
        self.filter_key, self.sort_desc, self._counts = "All", False, {}
        self.path_var, self.search_var = tk.StringVar(), tk.StringVar()
        self.sort_var, self.theme_var = tk.StringVar(value="Name"), tk.StringVar(value=self.theme_name)
        self.recursive_var, self.hidden_var = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
        self._search_job, self._search_gen, self._search_result = None, 0, None
        self._search_cache, self._truncated, self._spin_i = None, False, 0
        self._resize_job, self._last_lb_w, self._suppress_search = None, 0, False
        # preview state
        self._pv_job, self._fx_job, self._pv_resize_job = None, None, None
        self._cap, self._pv_photo, self._gif, self._vid_item = None, None, [], None
        self._playing, self._dragging, self._video_fps, self._video_frames = False, False, 25.0, 1
        # music state
        self._audio, self._audio_path, self._audio_len, self._audio_offset = False, None, 0.0, 0.0
        self._audio_ended, self._audio_len_result, self._mixer_ok = False, None, None
        self._bars, self._bar_h, self._a_items = [], [], ()
        # pdf state
        self._pdf, self._pdf_page, self._pdf_path = None, 0, None
        self._pv_path, self._pv_entry, self._pv_last_size = None, None, (0, 0)
        self._ph_args = None
        self._toast, self._toast_job, self._accent = None, None, []

        self.mono = tkfont.Font(family=MONO, size=10)
        self.mono_b = tkfont.Font(family=MONO, size=9, weight="bold")

        self._style()
        self._build()
        self._bind_keys()
        self._set_icon()
        default = SAMPLE_DIR if os.path.isdir(SAMPLE_DIR) else os.path.expanduser("~")
        self.navigate(start_dir or default)
        self._placeholder("✦", self.T["accent"], "Select a file to preview",
                          "Photos and videos play live right here")
        self._fade_in()

    def px(self, n):
        return int(n * self.S)

    # ------------------------------------------------------------ styling --
    def _style(self):
        s = ttk.Style(self.root)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("Dark.Vertical.TScrollbar", background=C["panel2"], troughcolor=C["panel"],
                    bordercolor=C["panel"], arrowcolor=C["muted"], lightcolor=C["panel2"],
                    darkcolor=C["panel2"], gripcount=0)
        s.map("Dark.Vertical.TScrollbar", background=[("active", C["line"])])
        s.configure("Dark.TCombobox", fieldbackground=C["panel2"], background=C["panel2"],
                    foreground=C["fg"], arrowcolor=C["fg"], bordercolor=C["line"],
                    lightcolor=C["panel2"], darkcolor=C["panel2"], padding=4)
        s.map("Dark.TCombobox",
              fieldbackground=[("readonly", C["panel2"])], foreground=[("readonly", C["fg"])],
              selectbackground=[("readonly", C["panel2"])], selectforeground=[("readonly", C["fg"])])
        self.root.option_add("*TCombobox*Listbox.background", C["panel2"])
        self.root.option_add("*TCombobox*Listbox.foreground", C["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", self.T["accent"])
        self.root.option_add("*TCombobox*Listbox.font", (UI, 10))

    def _accent_button(self, parent, text, cmd, **kw):
        b = HoverButton(parent, text, cmd, bg=self.T["accent"], hover=blend(self.T["accent"], "#ffffff", .18),
                        fg="#ffffff", **kw)
        self._accent.append(b)
        return b

    def _flat_button(self, parent, text, cmd, bg=None, **kw):
        bg = bg or C["panel2"]
        return HoverButton(parent, text, cmd, bg=bg, hover=blend(bg, "#ffffff", .10), **kw)

    def _check(self, parent, text, var, cmd):
        return tk.Checkbutton(parent, text=text, variable=var, command=cmd, bg=C["panel"], fg=C["fg"],
                              activebackground=C["panel"], activeforeground=C["fg"],
                              selectcolor=C["panel2"], font=(UI, 10), bd=0, highlightthickness=0,
                              cursor="hand2")

    # ------------------------------------------------------------- layout --
    def _build(self):
        r, T = self.root, self.T

        # animated header
        self.banner = GradientBanner(r, T["stops"], height="62p", n=110, title=APP_NAME,
                                     subtitle="Browse  ·  Search  ·  Filter  ·  Live photo, video & music preview",
                                     particles=26)
        self.banner.pack(fill="x")

        # status bar (packed early so it always keeps its space)
        status = tk.Frame(r, bg=C["panel"], padx=14, pady=6)
        status.pack(side="bottom", fill="x")
        self.bstrip = GradientBanner(r, T["stops"], height=3, n=50, speed=0.006)
        self.bstrip.pack(side="bottom", fill="x")
        self.status_lbl = tk.Label(status, text="", bg=C["panel"], fg=C["muted"], font=(UI, 9), anchor="w")
        self.status_lbl.pack(side="left")
        deps = (f"Pillow {'✓' if HAS_PIL else '✗'}    OpenCV video {'✓' if HAS_CV2 else '✗'}    "
                f"Music {'✓' if HAS_AUDIO else '✗'}    PDF {'✓' if HAS_PDF else '✗'}    "
                f"Recycle Bin {'✓' if HAS_TRASH else '✗'}")
        tk.Label(status, text=deps, bg=C["panel"], fg=C["muted"], font=(UI, 9)).pack(side="right")

        # toolbar
        bar = tk.Frame(r, bg=C["panel"], padx=14, pady=10)
        bar.pack(fill="x")
        for txt, cmd, tip in (("◀", self.go_back, "Back  (Alt+←)"), ("▶", self.go_forward, "Forward  (Alt+→)"),
                              ("▲", self.go_up, "Parent folder  (Alt+↑)"), ("↻", self.refresh, "Refresh  (F5)")):
            b = self._flat_button(bar, txt, cmd, font=(UI, 11, "bold"), padx=11, pady=4)
            b.pack(side="left", padx=(0, 6))
            Tooltip(b, tip)
        self.path_entry = tk.Entry(bar, textvariable=self.path_var, bg=C["panel2"], fg=C["fg"],
                                   insertbackground=C["fg"], relief="flat", font=(UI, 10), bd=0,
                                   highlightthickness=1, highlightbackground=C["line"],
                                   highlightcolor=T["accent"])
        self.path_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(6, 8))
        self.path_entry.bind("<Return>", lambda e: self.navigate(self.path_var.get()))
        self._accent_button(bar, "  Browse…  ", self.browse).pack(side="left")
        self._flat_button(bar, "+ New folder", self.new_folder).pack(side="left", padx=(6, 0))

        # search / options row
        row = tk.Frame(r, bg=C["panel"], padx=14)
        row.pack(fill="x")
        self.sbox = tk.Frame(row, bg=C["panel2"], highlightthickness=1, highlightbackground=C["line"])
        self.sbox.pack(side="left", fill="x", expand=True, pady=(0, 10))
        tk.Label(self.sbox, text="⌕", bg=C["panel2"], fg=C["muted"], font=(UI, 14)).pack(side="left", padx=(10, 4))
        self.search_entry = tk.Entry(self.sbox, textvariable=self.search_var, bg=C["panel2"], fg=C["fg"],
                                     insertbackground=C["fg"], relief="flat", font=(UI, 11), bd=0)
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=7)
        self.search_ph = tk.Label(self.sbox, text="Search by name or extension  —  e.g.  report,  .py,  *.pdf,  img_20*",
                                  bg=C["panel2"], fg=C["muted"], font=(UI, 10, "italic"), cursor="xterm")
        self.search_ph.place(x=self.px(36), rely=0.5, anchor="w")
        self.search_ph.bind("<Button-1>", lambda e: self.search_entry.focus_set())
        self._flat_button(self.sbox, "✕", self.clear_search, fg=C["muted"], padx=10, pady=2).pack(side="right")
        self.search_entry.bind("<FocusIn>", lambda e: self.sbox.config(highlightbackground=self.T["accent"]))
        self.search_entry.bind("<FocusOut>", lambda e: self.sbox.config(highlightbackground=C["line"]))
        self.search_var.trace_add("write", self._on_search_change)

        opts = tk.Frame(row, bg=C["panel"])
        opts.pack(side="left", padx=(12, 0), pady=(0, 10))
        self._check(opts, "Search subfolders", self.recursive_var, self.apply_filters).pack(side="left", padx=(0, 8))
        self._check(opts, "Show hidden", self.hidden_var, self.apply_filters).pack(side="left", padx=(0, 14))
        tk.Label(opts, text="Sort", bg=C["panel"], fg=C["muted"], font=(UI, 9, "bold")).pack(side="left")
        sort = ttk.Combobox(opts, textvariable=self.sort_var, values=list(SORT_KEYS), state="readonly",
                            width=9, style="Dark.TCombobox", font=(UI, 10))
        sort.pack(side="left", padx=(6, 4))
        sort.bind("<<ComboboxSelected>>", lambda e: (sort.selection_clear(), self.apply_filters()))
        self.dir_btn = self._flat_button(opts, "↑", self.toggle_sort_dir, padx=10, pady=3)
        self.dir_btn.pack(side="left", padx=(0, 14))
        Tooltip(self.dir_btn, "Ascending / descending")
        tk.Label(opts, text="Theme", bg=C["panel"], fg=C["muted"], font=(UI, 9, "bold")).pack(side="left")
        theme = ttk.Combobox(opts, textvariable=self.theme_var, values=list(THEMES), state="readonly",
                             width=8, style="Dark.TCombobox", font=(UI, 10))
        theme.pack(side="left", padx=(6, 0))
        theme.bind("<<ComboboxSelected>>", lambda e: (theme.selection_clear(), self.apply_theme(self.theme_var.get())))

        # filter chips
        chips = tk.Frame(r, bg=C["bg"], padx=14, pady=9)
        chips.pack(fill="x")
        tk.Label(chips, text="FILTER", bg=C["bg"], fg=C["muted"], font=(UI, 9, "bold")).pack(side="left", padx=(0, 10))
        self.chips = {}
        for key, _ in FILTERS:
            b = HoverButton(chips, key, lambda k=key: self.set_filter(k), bg=C["panel2"], hover=C["line"],
                            font=(UI, 10, "bold"), padx=14, pady=5)
            b.pack(side="left", padx=(0, 8))
            self.chips[key] = b

        # three-pane body
        body = tk.PanedWindow(r, orient="horizontal", bg=C["bg"], sashwidth=6, bd=0, sashrelief="flat")
        body.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        side = tk.Frame(body, bg=C["panel"])
        center = tk.Frame(body, bg=C["panel"])
        right = tk.Frame(body, bg=C["panel"])
        body.add(side, minsize=self.px(160), width=self.px(205), stretch="never")
        body.add(center, minsize=self.px(420), width=self.px(660), stretch="always")
        body.add(right, minsize=self.px(320), width=self.px(430), stretch="never")
        self._build_sidebar(side)
        self._build_list(center)
        self._build_preview(right)

    def _section(self, parent, text):
        tk.Label(parent, text=text, bg=C["panel"], fg=C["muted"], font=(UI, 8, "bold"),
                 anchor="w", padx=16).pack(fill="x", pady=(14, 4))

    def _side_btn(self, parent, text, path):
        b = HoverButton(parent, text, lambda: self.navigate(path), bg=C["panel"], hover=C["panel2"],
                        font=(UI, 10), padx=16, pady=5, anchor="w")
        b.pack(fill="x")
        Tooltip(b, path)
        return b

    def _build_sidebar(self, side):
        self._section(side, "QUICK ACCESS")
        if os.path.isdir(SAMPLE_DIR):
            self._side_btn(side, "★   Sample Media", SAMPLE_DIR)
        self._side_btn(side, "⌂   Home", os.path.expanduser("~"))
        for glyph, name in (("▭", "Desktop"), ("▤", "Documents"), ("↓", "Downloads"),
                            ("◩", "Pictures"), ("▶", "Videos"), ("♪", "Music")):
            p = known_folder(name)
            if p:
                self._side_btn(side, f"{glyph}   {name}", p)
        self._section(side, "DRIVES")
        if IS_WIN:
            for d in "CDEFGHIJKLMNOPQRSTUVWXYZ":
                if os.path.exists(f"{d}:\\"):
                    self._side_btn(side, f"◉   {d}:", f"{d}:\\")
        else:
            self._side_btn(side, "◉   /", "/")
        self._section(side, "RECENT")
        self.recent_frame = tk.Frame(side, bg=C["panel"])
        self.recent_frame.pack(fill="x")

    def _build_list(self, center):
        self.col_header = tk.Label(center, text="", bg=C["panel"], fg=C["muted"], font=self.mono_b,
                                   anchor="w", padx=8, pady=8)
        self.col_header.pack(fill="x")
        tk.Frame(center, bg=C["line"], height=1).pack(fill="x")
        wrap = tk.Frame(center, bg=C["panel"])
        wrap.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(wrap, orient="vertical", style="Dark.Vertical.TScrollbar")
        self.listbox = tk.Listbox(wrap, bg=C["panel"], fg=C["fg"], font=self.mono, bd=0,
                                  highlightthickness=0, activestyle="none", selectmode="extended",
                                  selectbackground=self.T["accent"], selectforeground="#ffffff",
                                  yscrollcommand=sb.set, exportselection=False)
        sb.config(command=self.listbox.yview)
        sb.pack(side="right", fill="y")
        self.listbox.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=4)
        self.empty_lbl = tk.Label(wrap, text="", bg=C["panel"], fg=C["muted"], font=(UI, 12), justify="center")

        lb = self.listbox
        lb.bind("<<ListboxSelect>>", self.on_select)
        lb.bind("<Double-Button-1>", lambda e: self.open_selected())
        lb.bind("<Return>", lambda e: self.open_selected())
        lb.bind("<Delete>", lambda e: self.delete_selected())
        lb.bind("<BackSpace>", lambda e: self.go_up())
        lb.bind("<space>", lambda e: self.toggle_play())
        lb.bind("<F2>", lambda e: self.rename_selected())
        lb.bind("<Left>", lambda e: self._pdf_key(-1))
        lb.bind("<Right>", lambda e: self._pdf_key(1))
        lb.bind("<Button-3>", self._context_menu)
        lb.bind("<Configure>", self._on_lb_configure)

        self.menu = tk.Menu(self.root, tearoff=0, bg=C["panel2"], fg=C["fg"], bd=0, font=(UI, 10),
                            activebackground=self.T["accent"], activeforeground="#ffffff")
        self.menu.add_command(label="Open", command=self.open_selected)
        self.menu.add_command(label="Show in folder", command=self.reveal_selected)
        self.menu.add_command(label="Full view", command=self.open_lightbox)
        self.menu.add_command(label="Rename…   F2", command=self.rename_selected)
        self.menu.add_command(label="Copy path", command=self.copy_path)
        self.menu.add_separator()
        self.menu.add_command(label="Delete…   Del", command=self.delete_selected, foreground=C["danger"])

    def _build_preview(self, right):
        self.pstrip = GradientBanner(right, self.T["stops"], height=4, n=50, speed=0.005)
        self.pstrip.pack(fill="x")
        tk.Label(right, text="PREVIEW", bg=C["panel"], fg=C["muted"], font=(UI, 8, "bold"),
                 anchor="w", padx=14).pack(fill="x", pady=(10, 0))
        self.pv_holder = tk.Frame(right, bg=C["panel2"], height=self.px(300))
        self.pv_holder.pack(fill="both", expand=True, padx=12, pady=(6, 8))
        self.pv_canvas = tk.Canvas(self.pv_holder, bg=C["panel2"], highlightthickness=0, bd=0, cursor="hand2")
        self.pv_canvas.pack(fill="both", expand=True)
        self.pv_canvas.bind("<Button-1>", self._pv_click)
        self.pv_canvas.bind("<Configure>", self._pv_on_resize)
        self.pv_canvas.bind("<MouseWheel>", lambda e: self._pdf_key(-1 if e.delta > 0 else 1))
        self.pv_text = tk.Text(self.pv_holder, bg=C["panel2"], fg=C["fg"], font=self.mono, relief="flat",
                               wrap="none", bd=0, padx=10, pady=8, insertbackground=C["fg"],
                               selectbackground=self.T["accent"])
        for tag, col in (("num", "#f4a261"), ("kw", "#c792ea"), ("fn", "#82aaff"),
                         ("str", "#c3e88d"), ("com", "#6b7099")):
            self.pv_text.tag_configure(tag, foreground=col)

        # video controls (shown only for videos)
        self.video_bar = tk.Frame(right, bg=C["panel"])
        self.play_btn = self._accent_button(self.video_bar, "❚❚", self.toggle_play, padx=12, pady=3)
        self.play_btn.pack(side="left")
        self.seek = tk.Scale(self.video_bar, from_=0, to=100, orient="horizontal", showvalue=0,
                             bg=self.T["accent"], troughcolor=C["line"], highlightthickness=0, bd=0,
                             sliderrelief="flat", activebackground=blend(self.T["accent"], "#ffffff", .3),
                             sliderlength=self.px(18), width=self.px(10))
        self.seek.pack(side="left", fill="x", expand=True, padx=10)
        self.seek.bind("<ButtonPress-1>", lambda e: setattr(self, "_dragging", True))
        self.seek.bind("<B1-Motion>", self._seek_user)
        self.seek.bind("<ButtonRelease-1>", self._seek_release)
        self.time_lbl = tk.Label(self.video_bar, text="0:00 / 0:00", bg=C["panel"], fg=C["muted"], font=(UI, 9))
        self.time_lbl.pack(side="left")
        # volume (shown only for music)
        self.vol_lbl = tk.Label(self.video_bar, text="Vol", bg=C["panel"], fg=C["muted"], font=(UI, 9, "bold"))
        self.vol = tk.Scale(self.video_bar, from_=0, to=100, orient="horizontal", showvalue=0, length=self.px(80),
                            bg=self.T["accent"], troughcolor=C["line"], highlightthickness=0, bd=0,
                            sliderrelief="flat", sliderlength=self.px(12), width=self.px(10),
                            command=self._set_volume)
        self.vol.set(70)

        # pdf page controls (shown only for PDFs)
        self.pdf_bar = tk.Frame(right, bg=C["panel"])
        self.pdf_prev = self._flat_button(self.pdf_bar, "◀  Prev", lambda: self.pdf_step(-1), padx=12, pady=3)
        self.pdf_prev.pack(side="left")
        self.pdf_lbl = tk.Label(self.pdf_bar, text="Page 1 / 1", bg=C["panel"], fg=C["fg"], font=(UI, 10, "bold"))
        self.pdf_lbl.pack(side="left", expand=True)
        self.pdf_next = self._flat_button(self.pdf_bar, "Next  ▶", lambda: self.pdf_step(1), padx=12, pady=3)
        self.pdf_next.pack(side="right")

        # details grid
        self.info = tk.Frame(right, bg=C["panel"], padx=14)
        self.info.pack(fill="x")
        self.info_vals = {}
        for i, key in enumerate(("Name", "Type", "Size", "Modified", "Created", "Location", "Details")):
            tk.Label(self.info, text=key.upper(), bg=C["panel"], fg=C["muted"], font=(UI, 8, "bold"),
                     anchor="w").grid(row=i, column=0, sticky="nw", pady=2, padx=(0, 12))
            v = tk.Label(self.info, text="—", bg=C["panel"], fg=C["fg"], anchor="w", justify="left",
                         font=(UI, 11, "bold") if key == "Name" else (UI, 10), wraplength=self.px(280))
            v.grid(row=i, column=1, sticky="w", pady=2)
            self.info_vals[key] = v
        self.info.columnconfigure(1, weight=1)
        right.bind("<Configure>", lambda e: [v.config(wraplength=max(120, e.width - self.px(120)))
                                             for v in self.info_vals.values()])

        # actions
        acts = tk.Frame(right, bg=C["panel"], padx=12, pady=12)
        acts.pack(fill="x")
        buttons = [
            (self._accent_button(acts, "Open", self.open_selected), 0, 0),
            (self._flat_button(acts, "Show in folder", self.reveal_selected), 0, 1),
            (self._flat_button(acts, "Rename", self.rename_selected), 0, 2),
            (self._flat_button(acts, "Copy path", self.copy_path), 1, 0),
            (self._flat_button(acts, "Full view", self.open_lightbox), 1, 1),
            (HoverButton(acts, "Delete", self.delete_selected, bg=C["danger"],
                         hover=blend(C["danger"], "#ffffff", .15), fg="#ffffff"), 1, 2),
        ]
        for b, rr, cc in buttons:
            b.grid(row=rr, column=cc, sticky="ew", padx=3, pady=3)
        for cc in range(3):
            acts.columnconfigure(cc, weight=1)

    # ------------------------------------------------------------ misc ui --
    def _bind_keys(self):
        r = self.root
        r.bind("<Control-f>", self._focus_search)
        r.bind("<Control-l>", self._focus_path)
        r.bind("<F5>", lambda e: self.refresh())
        r.bind("<Alt-Left>", lambda e: self.go_back())
        r.bind("<Alt-Right>", lambda e: self.go_forward())
        r.bind("<Alt-Up>", lambda e: self.go_up())
        self.search_entry.bind("<Escape>", lambda e: self.clear_search())
        self.search_entry.bind("<Down>", self._search_to_list)
        self.search_entry.bind("<Return>", self._search_to_list)

    def _focus_search(self, _=None):
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"

    def _focus_path(self, _=None):
        self.path_entry.focus_set()
        self.path_entry.select_range(0, "end")
        return "break"

    def _search_to_list(self, _=None):
        if self.shown:
            self.listbox.focus_set()
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(0)
            self.listbox.activate(0)
            self.on_select()
        return "break"

    def _set_icon(self):
        try:
            size, stops = 32, [hex_to_rgb(c) for c in self.T["stops"]]
            img = tk.PhotoImage(width=size, height=size)
            for y in range(size):
                row = []
                for x in range(size):
                    inside = (x - 15.5) ** 2 + (y - 15.5) ** 2 <= 15.5 ** 2
                    row.append(cyclic_color(stops, (x + y) / (2 * size) * 0.8) if inside else C["bg"])
                img.put("{" + " ".join(row) + "}", to=(0, y))
            self.root.iconphoto(True, img)
            self._icon = img
        except tk.TclError:
            pass

    def _fade_in(self, a=0.0):
        try:
            self.root.attributes("-alpha", a)
        except tk.TclError:
            return
        if a < 1:
            self.root.after(16, lambda: self._fade_in(min(1.0, a + 0.08)))

    def toast(self, msg, kind="info"):
        colors = {"info": self.T["accent"], "ok": C["ok"], "error": C["danger"], "warn": C["warn"]}
        if self._toast is not None:
            self._toast.destroy()
            if self._toast_job:
                self.root.after_cancel(self._toast_job)
        lbl = tk.Label(self.root, text=msg, bg=colors.get(kind, self.T["accent"]),
                       fg="#111111" if kind == "warn" else "#ffffff", font=(UI, 10, "bold"), padx=18, pady=9)
        self._toast = lbl

        def slide(k=0):
            if self._toast is not lbl:
                return
            y = -40 + int(26 * (1 - (1 - k / 10) ** 3)) if k <= 10 else -14
            lbl.place(relx=1.0, rely=1.0, x=-22, y=y - 20, anchor="se")
            if k < 10:
                self.root.after(16, lambda: slide(k + 1))
        slide()

        def hide():
            if self._toast is lbl:
                lbl.destroy()
                self._toast = None
        self._toast_job = self.root.after(2600, hide)

    def apply_theme(self, name):
        self.theme_name, self.T = name, THEMES[name]
        for g in (self.banner, self.bstrip, self.pstrip):
            g.set_stops(self.T["stops"])
        acc = self.T["accent"]
        for b in self._accent:
            b.set_colors(acc, blend(acc, "#ffffff", .18))
        self.listbox.config(selectbackground=acc)
        self.seek.config(bg=acc, activebackground=blend(acc, "#ffffff", .3))
        self.vol.config(bg=acc)
        self.menu.config(activebackground=acc)
        self.pv_text.config(selectbackground=acc)
        self.root.option_add("*TCombobox*Listbox.selectBackground", acc)
        self._paint_chips()
        if self._pv_entry is None:
            self._placeholder("✦", acc, "Select a file to preview", "Photos and videos play live right here")
        self.toast(f"Theme · {name}")

    def _paint_chips(self, counts=None):
        if counts is not None:
            self._counts = counts
        acc = self.T["accent"]
        for key, b in self.chips.items():
            n = self._counts.get(key)
            b.config(text=f"{key}  {n}" if n is not None else key)
            if key == self.filter_key:
                b.set_colors(acc, blend(acc, "#ffffff", .18), "#ffffff")
            else:
                b.set_colors(C["panel2"], C["line"], C["fg"])

    def _remember(self, path):
        if path in self.recent:
            self.recent.remove(path)
        self.recent.insert(0, path)
        del self.recent[7:]
        for w in self.recent_frame.winfo_children():
            w.destroy()
        for p in self.recent:
            label = os.path.basename(p.rstrip("\\/")) or p
            self._side_btn(self.recent_frame, f"◷   {label}", p)

    # --------------------------------------------------------- navigation --
    def navigate(self, path, push=True, select=None):
        path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
        if os.path.isfile(path):
            path, select = os.path.dirname(path), path
        if not os.path.isdir(path):
            self.toast("Folder not found", "error")
            self.path_var.set(self.cwd)
            return
        try:
            entries = self._scan(path)
        except OSError as ex:
            self.toast(f"Can't open folder: {ex.strerror or ex}", "error")
            self.path_var.set(self.cwd)
            return
        self.entries, self.cwd, self._search_cache = entries, path, None
        self.path_var.set(path)
        if push:
            self.history = self.history[:self.hist_idx + 1] + [path]
            self.hist_idx = len(self.history) - 1
        self._remember(path)
        self._suppress_search = True
        self.search_var.set("")
        self._suppress_search = False
        self.stop_preview()
        self._clear_info()
        self._placeholder("✦", self.T["accent"], "Select a file to preview",
                          "Photos and videos play live right here")
        self.apply_filters()
        if select:
            self._select_path(select)
        self.root.title(f"{os.path.basename(path.rstrip(chr(92) + '/')) or path}  —  {APP_NAME}")

    def _scan(self, path):
        out = []
        with os.scandir(path) as it:
            for de in it:
                e = make_entry(de.path, de)
                if e:
                    out.append(e)
        return out

    def browse(self):
        d = filedialog.askdirectory(initialdir=self.cwd or os.path.expanduser("~"), parent=self.root,
                                    title="Choose a folder")
        if d:
            self.navigate(d)

    def go_back(self):
        if self.hist_idx > 0:
            self.hist_idx -= 1
            self.navigate(self.history[self.hist_idx], push=False)

    def go_forward(self):
        if self.hist_idx < len(self.history) - 1:
            self.hist_idx += 1
            self.navigate(self.history[self.hist_idx], push=False)

    def go_up(self):
        parent = os.path.dirname(self.cwd)
        if parent and os.path.normcase(parent) != os.path.normcase(self.cwd):
            self.navigate(parent, select=self.cwd)

    def refresh(self, select=None):
        if not self.cwd:
            return
        keep = [select] if select else [e["path"] for e in self._selected_entries()]
        try:
            self.entries = self._scan(self.cwd)
        except OSError as ex:
            self.toast(f"Can't read folder: {ex.strerror or ex}", "error")
            return
        self._search_cache = None
        self.apply_filters()
        for p in keep[:1]:
            self._select_path(p)

    def _select_path(self, path):
        target = os.path.normcase(os.path.abspath(path))
        for i, e in enumerate(self.shown):
            if os.path.normcase(e["path"]) == target:
                lb = self.listbox
                lb.selection_clear(0, "end")
                lb.selection_set(i)
                lb.activate(i)
                lb.see(i)
                self.on_select()
                return True
        return False

    # ---------------------------------------------------- search & filter --
    def _on_search_change(self, *_):
        if self.search_var.get():
            self.search_ph.place_forget()
        else:
            self.search_ph.place(x=self.px(36), rely=0.5, anchor="w")
        if self._suppress_search:
            return
        if self._search_job:
            self.root.after_cancel(self._search_job)
        self._search_job = self.root.after(220, self.apply_filters)

    def clear_search(self):
        self.search_var.set("")
        self.search_entry.focus_set()

    def set_filter(self, key):
        self.filter_key = key
        self.apply_filters()

    def toggle_sort_dir(self):
        self.sort_desc = not self.sort_desc
        self.dir_btn.config(text="↓" if self.sort_desc else "↑")
        self.apply_filters()

    def apply_filters(self):
        self._search_job = None
        q = self.search_var.get().strip()
        self._search_gen += 1                     # cancels any running background search
        if self.recursive_var.get() and q:
            key = (self.cwd, q.lower(), self.hidden_var.get())
            if self._search_cache and self._search_cache[0] == key:
                self._finish_filter(self._search_cache[1], from_search=True)
            else:
                self._start_recursive(q, key)
            return
        self._truncated = False
        self._finish_filter(self.entries)

    def _start_recursive(self, q, key):
        gen, root_dir, show_hidden = self._search_gen, self.cwd, self.hidden_var.get()
        terms = parse_query(q)
        self._search_result = None

        def work():
            res, truncated = [], False
            for dp, dns, fns in os.walk(root_dir):
                if gen != self._search_gen:
                    return
                if not show_hidden:
                    dns[:] = [d for d in dns if not d.startswith(".")]
                for name in dns + fns:
                    ext = "" if name in dns else os.path.splitext(name)[1].lower()
                    if match_terms(name, ext, terms):
                        e = make_entry(os.path.join(dp, name))
                        if e:
                            e["rel"] = os.path.relpath(e["path"], root_dir)
                            res.append(e)
                if len(res) >= MAX_RECURSIVE:
                    truncated = True
                    break
            self._search_result = (gen, res, truncated, key)

        threading.Thread(target=work, daemon=True).start()
        self._poll_search(gen)

    def _poll_search(self, gen):
        if gen != self._search_gen:
            return
        res = self._search_result
        if res and res[0] == gen:
            _, entries, self._truncated, key = res
            self._search_cache = (key, entries)
            self._finish_filter(entries, from_search=True)
            return
        self._spin_i += 1
        self.status_lbl.config(text=f"{SPIN[self._spin_i % 4]}  Searching subfolders of {self.cwd} …")
        self.root.after(90, lambda: self._poll_search(gen))

    def _finish_filter(self, base, from_search=False):
        items = base if self.hidden_var.get() else [e for e in base if not e["hidden"]]
        if not from_search:
            terms = parse_query(self.search_var.get())
            items = [e for e in items if match_terms(e["name"], e["ext"], terms)]
        counts = {k: sum(1 for e in items if f(e)) for k, f in FILTERS}
        f = FILTER_MAP[self.filter_key]
        items = [e for e in items if f(e)]
        key = SORT_KEYS[self.sort_var.get()]
        dirs = sorted((e for e in items if e["is_dir"]), key=key, reverse=self.sort_desc)
        files = sorted((e for e in items if not e["is_dir"]), key=key, reverse=self.sort_desc)
        keep = {e["path"] for e in self._selected_entries()}
        self.shown = dirs + files
        self.render_list()
        for i, e in enumerate(self.shown):          # keep the selection across re-filters
            if e["path"] in keep:
                self.listbox.selection_set(i)
        self._paint_chips(counts)
        self._update_status()

    # -------------------------------------------------------------- list --
    def _name_width(self):
        w = self.listbox.winfo_width()
        cw = self.mono.measure("0") or 8
        cols = w // cw if w > 60 else 90
        return max(14, cols - 35)

    def render_list(self):
        lb = self.listbox
        lb.delete(0, "end")
        nw = self._name_width()
        self.col_header.config(text=f"   {'NAME':<{nw}} {'SIZE':>10}  MODIFIED")
        for i, e in enumerate(self.shown):
            icon, color = TYPE_STYLE[e["kind"]]
            name = e.get("rel") or e["name"]
            if len(name) > nw:
                name = name[:nw - 1] + "…"
            size = "folder" if e["is_dir"] else human_size(e["size"])
            lb.insert("end", f" {icon} {name:<{nw}} {size:>10}  {fmt_time(e['mtime'])}")
            lb.itemconfig(i, fg=blend(color, C["fg"], 0.35),
                          background=C["zebra"] if i % 2 else C["panel"])
        if self.shown:
            self.empty_lbl.place_forget()
        else:
            q = self.search_var.get().strip()
            msg = (f"No matches for “{q}”" if q else "This folder is empty")
            if self.filter_key != "All":
                msg += f"\n(filter: {self.filter_key})"
            self.empty_lbl.config(text="◌\n\n" + msg)
            self.empty_lbl.place(relx=0.5, rely=0.42, anchor="center")

    def _on_lb_configure(self, e):
        if abs(e.width - self._last_lb_w) < 8:
            return
        self._last_lb_w = e.width
        if self._resize_job:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(120, self._rerender_keep)

    def _rerender_keep(self):
        sel, top = self.listbox.curselection(), self.listbox.yview()[0]
        self.render_list()
        for i in sel:
            self.listbox.selection_set(i)
        self.listbox.yview_moveto(top)

    def _selected_entries(self):
        return [self.shown[i] for i in self.listbox.curselection() if i < len(self.shown)]

    def _current(self):
        sel = self._selected_entries()
        return sel[-1] if sel else None

    def _update_status(self):
        files = [e for e in self.shown if not e["is_dir"]]
        nd = len(self.shown) - len(files)
        txt = (f"{len(self.shown)} shown   ·   {nd} folders, {len(files)} files   ·   "
               f"{human_size(sum(e['size'] for e in files))}")
        sel = len(self.listbox.curselection())
        if sel:
            txt += f"   ·   {sel} selected"
        if self._truncated:
            txt += f"   ·   showing first {MAX_RECURSIVE:,} matches"
        self.status_lbl.config(text=txt)

    def _context_menu(self, e):
        if not self.shown:
            return
        i = self.listbox.nearest(e.y)
        if i < 0:
            return
        if i not in self.listbox.curselection():
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(i)
            self.listbox.activate(i)
            self.on_select()
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def on_select(self, _=None):
        items = self._selected_entries()
        self._update_status()
        if not items:
            return
        if len(items) > 1:
            self._show_multi(items)
            return
        if items[0]["path"] != self._pv_path:
            self.show_details(items[0])

    # ------------------------------------------------------------ details --
    def _set_info(self, key, val):
        self.info_vals[key].config(text=val)

    def _clear_info(self):
        for v in self.info_vals.values():
            v.config(text="—")

    def _show_multi(self, items):
        self.stop_preview()
        self._pv_path = None
        files = [e for e in items if not e["is_dir"]]
        self._placeholder("❖", self.T["accent"], f"{len(items)} items selected",
                          f"{len(items) - len(files)} folders  ·  {len(files)} files")
        self._clear_info()
        self._set_info("Name", f"{len(items)} items selected")
        self._set_info("Size", human_size(sum(e["size"] for e in files)) + "  (files only)")
        self._set_info("Location", self.cwd)

    def show_details(self, e):
        self.stop_preview()
        self._pv_path, self._pv_entry = e["path"], e
        kind = e["kind"]
        type_names = {"dir": "Folder", "image": "Image", "video": "Video", "pdf": "PDF document",
                      "py": "Python source", "text": "Text", "audio": "Audio", "archive": "Archive"}
        tname = type_names.get(kind, "File")
        self._set_info("Name", e["name"])
        self._set_info("Type", f"{tname}  ({e['ext']})" if e["ext"] else tname)
        self._set_info("Size", "—" if e["is_dir"] else f"{human_size(e['size'])}  ({e['size']:,} bytes)")
        self._set_info("Modified", fmt_time(e["mtime"]))
        self._set_info("Created", fmt_time(e["ctime"]))
        self._set_info("Location", os.path.dirname(e["path"]))
        self._set_info("Details", "—")
        try:
            if kind == "image":
                self._show_image(e)
            elif kind == "video":
                self._show_video(e)
            elif kind in ("text", "py"):
                self._show_text(e)
            elif kind == "audio":
                self._show_audio(e)
            elif kind == "pdf":
                self._show_pdf(e)
            elif kind == "dir":
                self._show_folder(e)
            else:
                g, col = TYPE_STYLE[kind]
                self._placeholder(g, col, tname, "No preview available  ·  press Open")
        except Exception as ex:  # noqa: BLE001 - any decode failure becomes a friendly message
            self.stop_preview(keep_entry=True)
            self._placeholder("!", C["danger"], "Preview unavailable", str(ex)[:160])

    # ------------------------------------------------------------ preview --
    def _pv_size(self, update=True):
        if update:
            self.pv_canvas.update_idletasks()
        w, h = self.pv_canvas.winfo_width(), self.pv_canvas.winfo_height()
        return (w if w > 50 else 380), (h if h > 50 else 300)

    def stop_preview(self, keep_entry=False):
        for attr in ("_pv_job", "_fx_job"):
            job = getattr(self, attr)
            if job:
                self.root.after_cancel(job)
                setattr(self, attr, None)
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        if self._audio:                                    # stop music and free the file
            try:
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
            except pygame.error:
                pass
            self._audio, self._audio_path = False, None
        if self._pdf is not None:                          # close the PDF so Windows releases it
            try:
                self._pdf.close()
            except Exception:  # noqa: BLE001 - closing must never break the UI
                pass
            self._pdf, self._pdf_path = None, None
        self.pdf_bar.pack_forget()
        self.vol_lbl.pack_forget()
        self.vol.pack_forget()
        self._playing, self._gif, self._vid_item, self._pv_photo = False, [], None, None
        self._ph_args = None
        self.video_bar.pack_forget()
        self.pv_text.pack_forget()
        self.pv_canvas.pack(fill="both", expand=True)
        self.pv_canvas.delete("all")
        if not keep_entry:
            self._pv_path, self._pv_entry = None, None

    def _placeholder(self, glyph, color, title, sub=""):
        if self._pv_job:                                  # stop any previous pulse loop
            self.root.after_cancel(self._pv_job)
            self._pv_job = None
        self._ph_args = (glyph, color, title, sub)        # remembered so resizes re-centre it
        c = self.pv_canvas
        c.delete("all")
        w, h = self._pv_size()
        cx, cy = w / 2, h / 2 - 22
        for i in range(10, 0, -1):                       # soft glow
            r = 30 + i * 9
            c.create_oval(cx - r, cy - r, cx + r, cy + r, outline="",
                          fill=blend(C["panel2"], color, 0.04 + (10 - i) * 0.02))
        ring = c.create_oval(cx - 60, cy - 60, cx + 60, cy + 60, outline=color, width=2)
        c.create_text(cx, cy, text=glyph, fill=color, font=(UI, 34, "bold"))
        c.create_text(cx, cy + 98, text=title, fill=C["fg"], font=(UI, 12, "bold"), width=w - 40,
                      justify="center")
        if sub:
            c.create_text(cx, cy + 122, text=sub, fill=C["muted"], font=(UI, 9), width=w - 40,
                          justify="center", anchor="n")

        def pulse(t=0.0):
            try:
                r = 62 + 9 * math.sin(t)
                c.coords(ring, cx - r, cy - r, cx + r, cy + r)
                c.itemconfig(ring, outline=blend(C["panel2"], color, 0.55 + 0.45 * math.sin(t)))
                self._pv_job = self.root.after(45, lambda: pulse(t + 0.14))
            except tk.TclError:
                pass
        pulse()

    def _reveal(self, x0, y0, x1, y1):
        c = self.pv_canvas
        cover = c.create_rectangle(x0, y0, x1, y1, fill=C["panel2"], outline="")

        def step(k=0):
            try:
                if k > 12:
                    c.delete(cover)
                    self._fx_job = None
                    return
                t = 1 - (1 - k / 12) ** 3
                c.coords(cover, x0 + (x1 - x0) * t, y0, x1, y1)
                self._fx_job = self.root.after(16, lambda: step(k + 1))
            except tk.TclError:
                pass
        step()

    def _show_image(self, e):
        w, h = self._pv_size()
        bw, bh = w - 24, h - 44
        c = self.pv_canvas
        anim = []
        if HAS_PIL:
            with Image.open(e["path"]) as im:
                size, nframes = im.size, getattr(im, "n_frames", 1)
                if nframes > 1:
                    for i, fr in enumerate(ImageSequence.Iterator(im)):
                        if i >= 150:
                            break
                        f = fr.convert("RGBA")
                        f.thumbnail((bw, bh))
                        anim.append((ImageTk.PhotoImage(f), int(fr.info.get("duration", 80) or 80)))
        if anim:
            photo = anim[0][0]
            self._gif = anim
        else:
            photo, size = load_photo(e["path"], bw, bh)
        self._pv_photo = photo
        cy = (h - 22) / 2
        item = c.create_image(w / 2, cy, image=photo)
        c.create_text(w / 2, h - 12, text="Click to open full view  ⤢", fill=C["muted"], font=(UI, 9))
        details = f"{size[0]} × {size[1]} px"
        if anim:
            details += f"  ·  animated, {len(anim)} frames"
        self._set_info("Details", details)
        pw, ph = photo.width(), photo.height()
        self._reveal(w / 2 - pw / 2, cy - ph / 2, w / 2 + pw / 2, cy + ph / 2)
        if anim:
            def loop(i=0):
                if not self._gif:
                    return
                ph_, dur = self._gif[i % len(self._gif)]
                c.itemconfig(item, image=ph_)
                self._pv_job = self.root.after(max(20, dur), lambda: loop(i + 1))
            loop()

    def _show_video(self, e):
        col = TYPE_STYLE["video"][1]
        if not (HAS_CV2 and HAS_PIL):
            self._placeholder("▶", col, "Video file",
                              "Live preview needs:  python -m pip install opencv-python pillow\n"
                              "Press Open to play it now")
            return
        cap = cv2.VideoCapture(e["path"])
        if not cap.isOpened():
            cap.release()
            self._placeholder("▶", col, "Can't decode this video", "Press Open to use your default player")
            return
        self._cap = cap
        fps = cap.get(cv2.CAP_PROP_FPS)
        fps = fps if 1 <= fps <= 120 else 25.0
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        vw, vh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self._video_fps, self._video_frames = fps, max(frames, 1)
        self._set_info("Details", f"{vw} × {vh} px  ·  {fmt_duration(frames / fps)}  ·  {fps:.0f} fps"
                                  f"  ·  silent preview")
        self.seek.config(to=max(frames - 1, 1))
        self.seek.set(0)
        self.video_bar.pack(fill="x", padx=12, pady=(0, 8), before=self.info)
        self._playing = True
        self.play_btn.config(text="❚❚")
        self._video_loop()

    def _video_loop(self):
        cap = self._cap
        if cap is None:
            return
        t0 = time.perf_counter()
        if self._playing:
            ok, frame = cap.read()
            if not ok:                                  # loop back to the start
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
            if ok:
                self._draw_frame(frame)
                self._update_time()
            else:
                self._playing = False
        if self._playing:
            delay = int(1000 / self._video_fps - (time.perf_counter() - t0) * 1000)
        else:
            delay = 120
        self._pv_job = self.root.after(max(5, delay), self._video_loop)

    def _draw_frame(self, frame):
        cw, ch = self._pv_size(update=False)
        fh, fw = frame.shape[:2]
        s = min(cw / fw, ch / fh)
        nw, nh = max(1, int(fw * s)), max(1, int(fh * s))
        frame = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        c = self.pv_canvas
        if self._vid_item is None:
            c.delete("all")
            self._vid_item = c.create_image(cw / 2, ch / 2, image=photo)
            txt = c.create_text(20, 18, text="●  LIVE PREVIEW", fill="#ffffff", font=(UI, 8, "bold"),
                                anchor="nw", tags="badge")
            x0, y0, x1, y1 = c.bbox(txt)
            c.tag_lower(c.create_rectangle(x0 - 8, y0 - 4, x1 + 8, y1 + 4, fill=self.T["accent"],
                                           outline="", tags="badge"), txt)
        else:
            c.coords(self._vid_item, cw / 2, ch / 2)
            c.itemconfig(self._vid_item, image=photo)
        self._pv_photo = photo

    def _update_time(self):
        if self._cap is None:
            return
        pos = int(self._cap.get(cv2.CAP_PROP_POS_FRAMES))
        if not self._dragging:
            self.seek.set(pos)
        self.time_lbl.config(text=f"{fmt_duration(pos / self._video_fps)} / "
                                  f"{fmt_duration(self._video_frames / self._video_fps)}")

    def toggle_play(self):
        if self._audio:
            m = pygame.mixer.music
            if self._playing:
                m.pause()
                self._playing = False
            else:
                if self._audio_ended:                      # finished: start again from the top
                    m.play()
                    self._audio_offset, self._audio_ended = 0.0, False
                else:
                    m.unpause()
                self._playing = True
            self.play_btn.config(text="❚❚" if self._playing else "▶")
            return
        if self._cap is None:
            return
        self._playing = not self._playing
        self.play_btn.config(text="❚❚" if self._playing else "▶")

    def _seek_user(self, _=None):
        if self._audio:                                    # while dragging, just preview the time
            if self._audio_len:
                pos = self.seek.get() / 1000 * self._audio_len
                self.time_lbl.config(text=f"{fmt_duration(pos)} / {fmt_duration(self._audio_len)}")
            return
        if self._cap is None:
            return
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, int(self.seek.get()))
        ok, frame = self._cap.read()
        if ok:
            self._draw_frame(frame)
            self._update_time()

    def _seek_release(self, e):
        if self._audio:
            self._seek_audio(self.seek.get() / 1000 * self._audio_len if self._audio_len else 0)
        else:
            self._seek_user(e)
        self._dragging = False

    # ------------------------------------------------------------- music --
    def _ensure_mixer(self):
        if self._mixer_ok is None:
            try:
                pygame.mixer.init()
                self._mixer_ok = True
            except pygame.error:                           # e.g. no sound device
                self._mixer_ok = False
        return self._mixer_ok

    def _set_volume(self, _=None):
        if self._audio:
            pygame.mixer.music.set_volume(self.vol.get() / 100)

    @staticmethod
    def _audio_length(path):
        if path.lower().endswith(".wav"):
            import wave
            with wave.open(path, "rb") as w:
                return w.getnframes() / w.getframerate()
        return pygame.mixer.Sound(path).get_length()

    def _show_audio(self, e):
        g, col = TYPE_STYLE["audio"]
        if not HAS_AUDIO:
            self._placeholder(g, col, "Music file", "Music playback needs:  python -m pip install pygame-ce\n"
                                                    "Press Open to play it now")
            return
        if e["ext"] not in PLAYABLE_AUDIO:
            self._placeholder(g, col, "Music file", f"{e['ext']} can't play here (MP3, WAV, OGG and FLAC can)\n"
                                                    "Press Open to use your default player")
            return
        if not self._ensure_mixer():
            self._placeholder(g, col, "No sound device found", "Press Open to use your default player")
            return
        m = pygame.mixer.music
        m.load(e["path"])
        m.set_volume(self.vol.get() / 100)
        m.play()
        self._audio, self._audio_path, self._playing = True, e["path"], True
        self._audio_len, self._audio_offset, self._audio_ended = 0.0, 0.0, False
        self.play_btn.config(text="❚❚")
        self.seek.config(to=1000)
        self.seek.set(0)
        self.video_bar.pack(fill="x", padx=12, pady=(0, 8), before=self.info)
        self.vol_lbl.pack(side="left", padx=(12, 4))
        self.vol.pack(side="left")
        self._set_info("Details", "Playing  ·  reading length…")

        c = self.pv_canvas
        c.delete("all")
        self._bars = [c.create_rectangle(0, 0, 0, 0, width=0, outline="") for _ in range(32)]
        self._bar_h = [0.06] * len(self._bars)
        self._a_items = (c.create_text(0, 0, text="♪", fill=col, font=(UI, 30, "bold")),
                         c.create_text(0, 0, text=e["name"], fill=C["fg"], font=(UI, 12, "bold")),
                         c.create_text(0, 0, text="Now playing", fill=C["muted"], font=(UI, 9)))

        path = e["path"]
        self._audio_len_result = None

        def work():                                       # length can take a moment: do it off-screen
            try:
                n = self._audio_length(path)
            except Exception:  # noqa: BLE001 - unknown length just shows --:--
                n = 0.0
            self._audio_len_result = (path, n)
        threading.Thread(target=work, daemon=True).start()
        self._audio_loop()

    def _audio_pos(self):
        gp = pygame.mixer.music.get_pos()
        return self._audio_offset + (gp / 1000 if gp >= 0 else 0)

    def _seek_audio(self, sec):
        m = pygame.mixer.music
        try:
            m.play(start=sec)
        except pygame.error:
            self.toast("Can't jump inside this file type", "warn")
            return
        self._audio_offset, self._audio_ended = sec, False
        if not self._playing:
            m.pause()

    def _audio_loop(self, t=0):
        if not self._audio:
            return
        m = pygame.mixer.music
        r = self._audio_len_result
        if r and r[0] == self._audio_path and not self._audio_len and r[1]:
            self._audio_len = r[1]
            self._set_info("Details", f"{fmt_duration(self._audio_len)} long")
        if self._playing and not m.get_busy():           # reached the end of the song
            self._playing, self._audio_ended, self._audio_offset = False, True, 0.0
            self.play_btn.config(text="▶")
        pos = 0.0 if self._audio_ended else min(self._audio_pos(), self._audio_len or 1e9)
        if self._audio_len and not self._dragging:
            self.seek.set(int(pos / self._audio_len * 1000))
        if not self._dragging:
            total = fmt_duration(self._audio_len) if self._audio_len else "--:--"
            self.time_lbl.config(text=f"{fmt_duration(pos)} / {total}")

        # animated equaliser bars (decorative: they move while music plays)
        c = self.pv_canvas
        w, h = self._pv_size(update=False)
        n, cx = len(self._bars), w / 2
        bw = max(3, min(14, (w - 60) / n - 4))
        x0, base, maxh = cx - (n * (bw + 4) - 4) / 2, h * 0.64, h * 0.36
        stops = [hex_to_rgb(s) for s in self.T["stops"]]
        for i, b in enumerate(self._bars):
            if self._playing:
                target = 0.12 + 0.88 * abs(math.sin(t * 0.33 + i * 0.55)) * random.uniform(0.45, 1.0)
            else:
                target = 0.05
            self._bar_h[i] += (target - self._bar_h[i]) * 0.35
            bh = max(4, self._bar_h[i] * maxh)
            x = x0 + i * (bw + 4)
            c.coords(b, x, base - bh, x + bw, base)
            c.itemconfig(b, fill=cyclic_color(stops, i / n * 0.8 + t * 0.01))
        glyph, title, sub = self._a_items
        c.coords(glyph, cx, h * 0.16)
        c.coords(title, cx, h * 0.76)
        c.coords(sub, cx, h * 0.84)
        c.itemconfig(sub, text="Now playing" if self._playing else ("Finished" if self._audio_ended else "Paused"))
        self._pv_job = self.root.after(50, lambda: self._audio_loop(t + 1))

    def _show_text(self, e):
        with open(e["path"], "r", encoding="utf-8", errors="replace") as f:
            data = f.read(200_000)
        if "\x00" in data[:4096]:
            g, col = TYPE_STYLE["text"]
            self._placeholder(g, col, "Binary file", "This doesn't look like readable text")
            return
        self.pv_canvas.pack_forget()
        t = self.pv_text
        t.config(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", data)
        if e["ext"] == ".py":
            content = t.get("1.0", "end")[:120_000]
            for tag, pat in (("num", r"\b\d+(\.\d+)?\b"), ("kw", PY_KW),
                             ("fn", r"(?<=def )\w+|(?<=class )\w+"),
                             ("str", r"(\"[^\"\n]*\"|'[^'\n]*')"), ("com", r"#[^\n]*")):
                for m in re.finditer(pat, content):
                    t.tag_add(tag, f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        t.config(state="disabled")
        t.pack(fill="both", expand=True)
        lines = data.count("\n") + 1
        more = "  ·  first 200 KB shown" if e["size"] > 200_000 else ""
        self._set_info("Details", f"{lines:,} lines{more}")

    def _show_pdf(self, e):
        if HAS_PDF and HAS_PIL:
            try:
                doc = pdfium.PdfDocument(e["path"])
            except Exception:  # noqa: BLE001 - locked/damaged PDF: fall back to the info card
                doc = None
            if doc is not None:
                self._pdf, self._pdf_path, self._pdf_page = doc, e["path"], 0
                n = len(doc)
                self._set_info("Details", f"{n} page{'s' if n != 1 else ''}  ·  scroll or ◀ ▶ to turn pages")
                self.pdf_bar.pack(fill="x", padx=12, pady=(0, 8), before=self.info)
                self._render_pdf_page()
                return
        self._show_pdf_card(e)

    def _render_pdf_page(self):
        doc = self._pdf
        if doc is None:
            return
        n = len(doc)
        c = self.pv_canvas
        w, h = self._pv_size()
        page = doc[self._pdf_page]
        try:
            pw, ph = page.get_size()
            s = max(0.05, min((w - 32) / pw, (h - 44) / ph))
            img = page.render(scale=s).to_pil()
        finally:
            page.close()
        photo = ImageTk.PhotoImage(img)
        self._pv_photo = photo
        c.delete("all")
        cy = (h - 22) / 2
        iw, ih = photo.width(), photo.height()
        c.create_rectangle(w / 2 - iw / 2 + 6, cy - ih / 2 + 6, w / 2 + iw / 2 + 6, cy + ih / 2 + 6,
                           fill=blend(C["panel2"], "#000000", .45), outline="")          # soft shadow
        c.create_image(w / 2, cy, image=photo)
        c.create_text(w / 2, h - 12, text="Click to open in your PDF reader  ⤢", fill=C["muted"], font=(UI, 9))
        self.pdf_lbl.config(text=f"Page {self._pdf_page + 1} / {n}")
        self._reveal(w / 2 - iw / 2, cy - ih / 2, w / 2 + iw / 2, cy + ih / 2)

    def pdf_step(self, d):
        if self._pdf is None:
            return
        new = max(0, min(len(self._pdf) - 1, self._pdf_page + d))
        if new != self._pdf_page:
            self._pdf_page = new
            if self._fx_job:
                self.root.after_cancel(self._fx_job)
                self._fx_job = None
            self._render_pdf_page()

    def _pdf_key(self, d):
        if self._pdf is None:
            return None
        self.pdf_step(d)
        return "break"

    def _show_pdf_card(self, e):
        g, col = TYPE_STYLE["pdf"]
        sub = "Press Open to view in your PDF reader"
        if HAS_PIL and not HAS_PDF:
            sub = "Page preview needs:  python -m pip install pypdfium2\n" + sub
        if e["size"] <= 30 * 1024 * 1024:
            with open(e["path"], "rb") as f:
                pages = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", f.read()))
            if pages:
                self._set_info("Details", f"≈ {pages} page{'s' if pages != 1 else ''}")
                sub = f"≈ {pages} pages  ·  " + sub
        self._placeholder(g, col, "PDF document", sub)

    def _show_folder(self, e):
        g, col = TYPE_STYLE["dir"]
        try:
            with os.scandir(e["path"]) as it:
                n = sum(1 for _ in it)
            sub = f"{n:,} item{'s' if n != 1 else ''} inside  ·  double-click to open"
            self._set_info("Details", f"{n:,} items")
        except OSError:
            sub = "Access denied"
        self._placeholder(g, col, e["name"], sub)

    def _pv_click(self, _):
        e = self._pv_entry
        if not e:
            return
        if e["kind"] == "image":
            self.open_lightbox()
        elif e["kind"] in ("video", "audio"):
            self.toggle_play()
        elif e["kind"] == "pdf":
            self.open_file(e["path"])
        elif e["kind"] == "dir":
            self.navigate(e["path"])

    def _pv_on_resize(self, ev):
        lw, lh = self._pv_last_size
        if abs(ev.width - lw) < 24 and abs(ev.height - lh) < 24:
            return
        self._pv_last_size = (ev.width, ev.height)
        e = self._pv_entry
        if e and e["kind"] in ("video", "audio", "text", "py"):
            return
        if e and e["kind"] == "pdf" and self._pdf is not None:   # keep the page, just redraw it
            if self._pv_resize_job:
                self.root.after_cancel(self._pv_resize_job)
            self._pv_resize_job = self.root.after(220, self._render_pdf_page)
            return
        if not e and not self._ph_args:
            return
        if self._pv_resize_job:
            self.root.after_cancel(self._pv_resize_job)

        def redo():
            self._pv_resize_job = None
            if e is None:
                if self._pv_entry is None and self._ph_args:
                    self._placeholder(*self._ph_args)
            elif self._pv_entry is e:
                self.show_details(e)
        self._pv_resize_job = self.root.after(220, redo)

    # ------------------------------------------------------------ actions --
    def open_file(self, path):
        try:
            open_path(path)
            self.toast(f"Opening {os.path.basename(path)}")
        except OSError as ex:
            messagebox.showerror("Can't open", str(ex), parent=self.root)

    def open_selected(self):
        e = self._current()
        if not e:
            self.toast("Select a file or folder first", "warn")
        elif e["is_dir"]:
            self.navigate(e["path"])
        else:
            self.open_file(e["path"])

    def reveal_selected(self):
        e = self._current()
        if not e:
            self.toast("Select a file or folder first", "warn")
            return
        try:
            if IS_WIN:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(e["path"])])
            elif IS_MAC:
                subprocess.Popen(["open", "-R", e["path"]])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(e["path"])])
        except OSError as ex:
            messagebox.showerror("Can't open folder", str(ex), parent=self.root)

    def copy_path(self):
        e = self._current()
        if not e:
            self.toast("Select a file or folder first", "warn")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(e["path"])
        self.toast("Path copied to clipboard", "ok")

    def open_lightbox(self):
        e = self._current()
        if not e or e["kind"] != "image":
            self.toast("Select an image to open full view", "warn")
            return
        imgs = [x for x in self.shown if x["kind"] == "image"]
        Lightbox(self, imgs, imgs.index(e))

    def new_folder(self):
        name = simpledialog.askstring("New folder", "Folder name:", initialvalue="New folder", parent=self.root)
        if not name or not name.strip():
            return
        name = name.strip()
        if any(ch in name for ch in '\\/:*?"<>|'):
            messagebox.showerror("Invalid name", 'A name can\'t contain  \\ / : * ? " < > |', parent=self.root)
            return
        path = os.path.join(self.cwd, name)
        try:
            os.mkdir(path)
        except OSError as ex:
            messagebox.showerror("Can't create folder", ex.strerror or str(ex), parent=self.root)
            return
        self.refresh(select=path)
        self.toast(f"Created “{name}”", "ok")

    def rename_selected(self):
        e = self._current()
        if not e:
            self.toast("Select a file or folder first", "warn")
            return
        new = simpledialog.askstring("Rename", f"New name for “{e['name']}”:", initialvalue=e["name"],
                                     parent=self.root)
        if not new or new.strip() == e["name"]:
            return
        new = new.strip()
        if any(ch in new for ch in '\\/:*?"<>|'):
            messagebox.showerror("Invalid name", 'A name can\'t contain  \\ / : * ? " < > |', parent=self.root)
            return
        dst = os.path.join(os.path.dirname(e["path"]), new)
        if os.path.exists(dst):
            messagebox.showerror("Name in use", f"“{new}” already exists here.", parent=self.root)
            return
        self.stop_preview()                     # release any open handle (Windows file locks)
        try:
            os.rename(e["path"], dst)
        except OSError as ex:
            messagebox.showerror("Can't rename", ex.strerror or str(ex), parent=self.root)
            return
        self.refresh(select=dst)
        self.toast(f"Renamed to “{new}”", "ok")

    def delete_selected(self):
        items = self._selected_entries()
        if not items:
            self.toast("Select a file or folder first", "warn")
            return
        if len(items) == 1:
            e = items[0]
            what = (f"the folder “{e['name']}” and everything inside it" if e["is_dir"]
                    else f"“{e['name']}”  ({human_size(e['size'])})")
            msg = f"Are you sure you want to delete {what}?"
        else:
            names = "\n".join("   •  " + e["name"] for e in items[:6])
            if len(items) > 6:
                names += f"\n   …  and {len(items) - 6} more"
            msg = f"Are you sure you want to delete these {len(items)} items?\n\n{names}"
        msg += "\n\n" + ("They will be moved to the Recycle Bin." if HAS_TRASH
                         else "⚠  This permanently deletes them and cannot be undone.")
        if not messagebox.askyesno("Confirm delete", msg, icon="warning", default="no", parent=self.root):
            self.toast("Delete cancelled")
            return
        self.stop_preview()
        self._clear_info()
        done, errors = 0, []
        for e in items:
            try:
                if HAS_TRASH:
                    send2trash(e["path"])
                elif e["is_dir"]:
                    shutil.rmtree(e["path"])
                else:
                    os.remove(e["path"])
                done += 1
            except Exception as ex:  # noqa: BLE001 - report every failure to the user
                errors.append(f"{e['name']}: {ex}")
        self.refresh()
        self._placeholder("✦", self.T["accent"], "Select a file to preview", "Photos and videos play live right here")
        if errors:
            messagebox.showerror("Some items could not be deleted", "\n".join(errors[:10]), parent=self.root)
        if done:
            self.toast(f"Deleted {done} item{'s' if done != 1 else ''}"
                       + ("  ·  in Recycle Bin" if HAS_TRASH else ""), "ok")

    def _on_close(self):
        self.stop_preview()
        if HAS_AUDIO and self._mixer_ok:
            pygame.mixer.quit()
        self.root.destroy()


def main():
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001 - older Windows: just run unscaled
            pass
    root = tk.Tk()
    try:
        root.attributes("-alpha", 0.0)
    except tk.TclError:
        pass
    FileExplorer(root, sys.argv[1] if len(sys.argv) > 1 else None)
    root.mainloop()


if __name__ == "__main__":
    main()
