import os
import sys
import json
import uuid
import shutil
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from types import SimpleNamespace
import studyflow_addons as addons
import studyflow_planner as planner
import studyflow_analytics as analytics
import studyflow_theme as theme
import studyflow_views as views
from studyflow_views import round_corners
from studyflow_planner import (parse_date, parse_time, normalize_time, task_schedule,
                               schedule_text, validate_schedule, parse_target)
from datetime import date, datetime, timedelta

# ───────────────────────── Tema ─────────────────────────
BG = "#FAF8FB"
WHITE = "#FFFFFF"
INK = "#2B2433"
MUTED = "#8A8294"
LINE = "#EDE7F1"
SIDEBAR = "#F3EDF7"
PINK = "#FDE4EE"
PINK_DARK = "#D6457F"
BLUE = "#E3EEFD"
BLUE_DARK = "#3B6FD4"
GREEN = "#E2F5EA"
GREEN_DARK = "#2E9B5F"
AMBER = "#FFF1D6"
AMBER_DARK = "#B7791F"
ORANGE = "#E8801A"
ORANGE_BG = "#FFEBD6"
RED = "#E5484D"
RED_BG = "#FDE8EA"
ROW = "#FCFAFD"
SUBJECT_FG = "#6B5B7B"
ON_ACCENT = "#FFFFFF"      # teks di atas tombol / warna aksen (selalu putih)

if sys.platform == "win32":
    FONT = "Segoe UI"
elif sys.platform == "darwin":
    FONT = "Helvetica Neue"
else:
    FONT = "DejaVu Sans"

# Warna beda-beda hanya dipakai untuk bar progres per mata kuliah.
SUBJECT_ACCENTS = [PINK_DARK, BLUE_DARK, GREEN_DARK, AMBER_DARK]
DEFAULT_SUBJECTS = ["General", "Mathematics", "Programming", "Digital Systems"]

# ───────────────────────── Konstanta task ─────────────────────────
PRIORITIES = ("High", "Medium", "Low")
PRIORITY_RANK = {"High": 0, "Medium": 1, "Low": 2}
# priority -> (warna latar lembut, warna solid)
PRIORITY_STYLE = {"High": (RED_BG, RED),
                  "Medium": (ORANGE_BG, ORANGE),
                  "Low": (BLUE, BLUE_DARK)}

DENSITY = 1.0   # 1.0 = Modern, <1 = Compact (lihat studyflow_theme.DENSITY)


def sp(n):
    """Skala jarak sesuai gaya antarmuka (Modern / Compact)."""
    return max(1, round(n * DENSITY))


def apply_palette(palette):
    """Ganti seluruh warna aplikasi saat berjalan: konstanta modul ini, THEME milik
    addons/planner/analytics (kamus yang sama), serta tabel turunan."""
    g = globals()
    for key in theme.COLOR_KEYS:
        g[key] = palette[key]
    addons.THEME.update(palette)
    PRIORITY_STYLE.update({"High": (g["RED_BG"], g["RED"]),
                           "Medium": (g["ORANGE_BG"], g["ORANGE"]),
                           "Low": (g["BLUE"], g["BLUE_DARK"])})
    SUBJECT_ACCENTS[:] = [g["PINK_DARK"], g["BLUE_DARK"], g["GREEN_DARK"], g["AMBER_DARK"]]


def clear_children(widget):
    """Hapus isi widget kecuali kanvas sudut membulat."""
    for w in widget.winfo_children():
        if not getattr(w, "_is_corner", False):
            w.destroy()
# Phase 3: scheduled_date/start_time/end_time (jadwal belajar, terpisah dari due_date).
# Phase 4: completion_date (tanggal task pertama kali diselesaikan).
TASK_FIELDS = ("id", "title", "subject", "description", "due_date", "priority", "done",
               "scheduled_date", "start_time", "end_time", "completion_date")

ALL_SUBJECTS = "All subjects"
ALL_PRIORITIES = "All priorities"
STATUS_OPTIONS = ("All status", "To do", "Done", "Overdue")
SORT_OPTIONS = ("Nearest deadline", "Farthest deadline", "Highest priority",
                "Lowest priority", "Name A–Z")

FILE_NAME = "studyflow_tasks.json"
SETTINGS_FILE = "studyflow_settings.json"   # batas harian & weekly goals (bukan data task)


# ───────────────────────── Tanggal ─────────────────────────
# parse_date kini didefinisikan di studyflow_planner (satu definisi untuk semua modul)
# dan diimpor di atas, jadi sf.parse_date tetap tersedia.


def is_overdue(task):
    """Aturan status satu-satunya ada di analytics.task_status (hindari duplikasi)."""
    return analytics.task_status(task) == "overdue"


def due_label(task):
    """Teks tanggal yang ramah + warnanya."""
    d = parse_date(task.get("due_date"))
    if d is None:
        return "No date", MUTED
    if task["done"]:
        return d.strftime("%a, %d %b"), MUTED
    diff = (d - date.today()).days
    if diff < 0:
        return f"Overdue · {-diff}d", RED
    if diff == 0:
        return "Today", ORANGE
    if diff == 1:
        return "Tomorrow", BLUE_DARK
    return d.strftime("%a, %d %b"), MUTED


# ───────────────────────── Normalisasi & validasi ─────────────────────────
def normalize_task(raw):
    """Ubah record (termasuk format lama) ke struktur terbaru.

    Mengembalikan (task, changed). Nilai lama tidak pernah dibuang: kunci lama
    "due" dipindah ke "due_date", kunci tak dikenal tetap dipertahankan.
    Record yang bukan dict dilewati (task None).
    """
    if not isinstance(raw, dict):
        return None, True
    t = dict(raw)
    changed = False

    legacy_due = t.pop("due", None)
    if legacy_due is not None:
        changed = True
    if "due_date" not in t or t["due_date"] is None:
        t["due_date"] = str(legacy_due) if legacy_due else ""
        changed = True
    t["due_date"] = str(t["due_date"]).strip()

    defaults = {"title": "Untitled", "subject": "General",
                "description": "", "priority": "Medium", "done": False}
    for key, value in defaults.items():
        if t.get(key) is None:
            t[key] = value
            changed = True
    t["title"] = str(t["title"]).strip() or "Untitled"
    t["subject"] = str(t["subject"]).strip() or "General"
    t["description"] = str(t["description"])
    t["done"] = bool(t["done"])

    if t["priority"] not in PRIORITIES:
        match = {p.lower(): p for p in PRIORITIES}.get(str(t["priority"]).strip().lower())
        t["priority"] = match or "Medium"
        changed = True

    if not t.get("id"):
        t["id"] = uuid.uuid4().hex
        changed = True

    if any(k not in raw for k in ("scheduled_date", "start_time", "end_time",
                                   "completion_date")):
        changed = True   # data lama: field baru ditambahkan (file asli di-backup dulu)

    # Phase 3: jadwal belajar (None = belum dijadwalkan). due_date tidak disentuh.
    sd = t.get("scheduled_date")
    parsed_sd = parse_date(sd) if sd else None
    t["scheduled_date"] = parsed_sd.isoformat() if parsed_sd else None
    changed = changed or t["scheduled_date"] != sd
    for key in ("start_time", "end_time"):
        value = normalize_time(t.get(key))
        changed = changed or value != t.get(key)
        t[key] = value

    # Phase 4: completion_date hanya bermakna untuk task selesai. Task lama yang sudah
    # selesai tanpa tanggal dibiarkan None (tanggalnya memang tidak diketahui).
    cd = t.get("completion_date")
    parsed_cd = parse_date(cd) if (cd and t["done"]) else None
    t["completion_date"] = parsed_cd.isoformat() if parsed_cd else None
    changed = changed or t["completion_date"] != cd

    ordered = {k: t[k] for k in TASK_FIELDS}
    ordered.update({k: v for k, v in t.items() if k not in ordered})
    return ordered, changed


def validate_task_input(title, subject, due, priority, description="",
                        scheduled_date="", start_time="", end_time=""):
    """Kembalikan (data, field_bermasalah, pesan). data None jika tidak valid."""
    title, subject = title.strip(), subject.strip()
    description = description.strip()
    if not title:
        return None, "title", "Task title can't be empty."
    if len(title) > 100:
        return None, "title", "Task title is too long (max 100 characters)."
    if not subject:
        return None, "subject", "Please choose or type a subject."
    if len(subject) > 40:
        return None, "subject", "Subject is too long (max 40 characters)."
    parsed = parse_date(due)
    if parsed is None:
        return None, "due_date", "Deadline must be a valid date: YYYY-MM-DD."
    if priority not in PRIORITIES:
        return None, "priority", "Priority must be High, Medium or Low."
    sched, field, message = validate_schedule(scheduled_date, start_time, end_time)
    if sched is None:
        return None, field, message
    return {"title": title, "subject": subject, "description": description,
            "due_date": parsed.isoformat(), "priority": priority, **sched}, None, None


# ───────────────────────── Filter & sorting ─────────────────────────
def _date_ord(task):
    d = parse_date(task.get("due_date"))
    return d.toordinal() if d else None


def sort_tasks(items, mode="Nearest deadline"):
    """Mengembalikan list BARU yang terurut; data asli tidak diubah."""
    def title(t):
        return t["title"].casefold()

    def dkey(t):
        o = _date_ord(t)
        return (o is None, o or 0)

    if mode == "Farthest deadline":
        key = lambda t: (_date_ord(t) is None, -(_date_ord(t) or 0), title(t))
    elif mode == "Highest priority":
        key = lambda t: (PRIORITY_RANK[t["priority"]], dkey(t), title(t))
    elif mode == "Lowest priority":
        key = lambda t: (-PRIORITY_RANK[t["priority"]], dkey(t), title(t))
    elif mode == "Name A–Z":
        key = lambda t: (title(t), dkey(t))
    else:
        key = lambda t: (dkey(t), PRIORITY_RANK[t["priority"]], title(t))
    return sorted(items, key=key)


def query_tasks(tasks, search="", subject=None, priority=None,
                status=None, sort="Nearest deadline"):
    """Satu-satunya tempat logika filter + sort. Semua filter digabung (AND)."""
    q = search.strip().casefold()
    out = []
    for t in tasks:
        if q and q not in t["title"].casefold() and q not in t["subject"].casefold():
            continue
        if subject and t["subject"] != subject:
            continue
        if priority and t["priority"] != priority:
            continue
        if status == "To do" and t["done"]:
            continue
        if status == "Done" and not t["done"]:
            continue
        if status == "Overdue" and not is_overdue(t):
            continue
        out.append(t)
    return sort_tasks(out, sort)


# ───────────────────────── Penyimpanan JSON ─────────────────────────
def _dir_writable(path):
    try:
        os.makedirs(path, exist_ok=True)
        return os.access(path, os.W_OK)
    except OSError:
        return False


def resolve_data_file():
    """Pakai file yang sudah ada (data lama menang); kalau belum ada, pilih
    folder aplikasi, lalu ~/.studyflow bila folder aplikasi tidak bisa ditulis."""
    app_dir = os.path.dirname(os.path.abspath(__file__))
    home_dir = os.path.join(os.path.expanduser("~"), ".studyflow")
    for p in (os.path.join(os.getcwd(), FILE_NAME), os.path.join(app_dir, FILE_NAME),
              os.path.join(home_dir, FILE_NAME)):
        if os.path.isfile(p):
            return p
    for d in (app_dir, home_dir):
        if _dir_writable(d):
            return os.path.join(d, FILE_NAME)
    return os.path.join(app_dir, FILE_NAME)


class TaskStore:
    """Satu-satunya sumber data task. Semua halaman membaca dari sini dan semua
    perubahan lewat add/update/delete/toggle (otomatis disimpan)."""

    def __init__(self, path=None):
        self.path = path or resolve_data_file()
        self.tasks = []
        self.load_warning = None
        self.save_blocked = False
        self._needs_backup = False
        self.load()

    # ── baca ──
    def load(self):
        if not os.path.isfile(self.path):
            return  # pertama kali dipakai: mulai kosong, tanpa data contoh
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, list):
                raise ValueError("The top-level JSON value must be a list of tasks.")
        except OSError as exc:
            # Tidak bisa dibaca: jangan sentuh file, dan jangan izinkan menimpanya.
            self.save_blocked = True
            self.load_warning = (f"Could not read your task file:\n{self.path}\n\n{exc}\n\n"
                                 "Changes will not be saved until this is fixed.")
            return
        except ValueError as exc:
            self._quarantine(exc)
            return

        tasks, changed = [], False
        for item in raw:
            task, item_changed = normalize_task(item)
            changed = changed or item_changed
            if task is not None:
                tasks.append(task)
        self.tasks = tasks
        # Data lama dimigrasi di memori; file asli di-backup sebelum simpan pertama.
        self._needs_backup = changed

    def _quarantine(self, exc):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = f"{self.path}.corrupt-{stamp}"
        try:
            os.replace(self.path, backup)
            self.load_warning = (f"Your task file could not be read ({exc}).\n\n"
                                 f"It was kept untouched as:\n{backup}\n\n"
                                 "StudyFlow started with an empty list.")
        except OSError:
            self.save_blocked = True
            self.load_warning = (f"Your task file is unreadable ({exc}) and could not be "
                                 f"backed up:\n{self.path}\n\n"
                                 "Changes will not be saved so nothing gets overwritten.")

    # ── tulis ──
    def save(self):
        """Simpan atomik. Mengembalikan pesan error, atau None kalau berhasil."""
        if self.save_blocked:
            return "Saving is disabled to protect your existing file (see the startup warning)."
        try:
            folder = os.path.dirname(self.path) or "."
            os.makedirs(folder, exist_ok=True)
            if self._needs_backup and os.path.isfile(self.path):
                bak = self.path + ".bak"
                if not os.path.exists(bak):
                    shutil.copy2(self.path, bak)
                self._needs_backup = False
            fd, tmp = tempfile.mkstemp(dir=folder, prefix=".studyflow-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(self.tasks, f, ensure_ascii=False, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self.path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        except OSError as exc:
            return f"{exc}\n\nFile: {self.path}"
        return None

    # ── CRUD (semua mengembalikan error simpan atau None) ──
    def find(self, task_id):
        return next((t for t in self.tasks if t["id"] == task_id), None)

    def add(self, data):
        task, _ = normalize_task({**data, "done": False})
        self.tasks.append(task)
        return self.save()

    @staticmethod
    def _set_done(task, done):
        """Satu-satunya tempat completion_date diatur.
        selesai -> simpan tanggal hari ini; kembali pending -> hapus tanggal;
        sudah selesai & hanya diedit -> tanggal tidak berubah."""
        done = bool(done)
        if done and not task.get("done"):
            task["completion_date"] = date.today().isoformat()
        elif not done:
            task["completion_date"] = None
        task["done"] = done

    def update(self, task_id, data):
        task = self.find(task_id)
        if task is None:
            return "That task no longer exists."
        data = dict(data)
        if "done" in data:
            self._set_done(task, data.pop("done"))
        data.pop("completion_date", None)   # hanya boleh berubah lewat _set_done
        task.update(data)
        return self.save()

    def delete(self, task_id):
        task = self.find(task_id)
        if task is None:
            return "That task no longer exists."
        self.tasks.remove(task)
        return self.save()

    def toggle(self, task_id):
        task = self.find(task_id)
        if task is None:
            return "That task no longer exists."
        self._set_done(task, not task["done"])
        return self.save()

    def subjects(self):
        return sorted({t["subject"] for t in self.tasks}, key=str.casefold)


# ───────────────────────── Pengaturan (batas harian & weekly goals) ─────────────────────────
DEFAULT_SETTINGS = {"daily_limit_hours": planner.DEFAULT_DAILY_LIMIT_HOURS,
                    "goal_weekly_tasks": None, "goal_weekly_hours": None,
                    **theme.DEFAULT_APPEARANCE, "user_name": ""}
_SETTING_RULES = {"daily_limit_hours": (False, 24), "goal_weekly_tasks": (True, 500),
                  "goal_weekly_hours": (False, 168)}


def normalize_settings(raw):
    """Nilai tidak valid / negatif diabaikan (kembali ke default). 0 atau null = nonaktif."""
    out = dict(DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return out
    for key, (integer, maximum) in _SETTING_RULES.items():
        if key not in raw:
            continue
        if raw[key] is None:
            out[key] = None
            continue
        value, err = parse_target(str(raw[key]), integer=integer, maximum=maximum)
        if err is None:
            out[key] = value
    out.update(theme.normalize_appearance(raw))
    name = raw.get("user_name")
    if isinstance(name, str):
        out["user_name"] = " ".join(name.split())[:30]
    return out


class SettingsStore:
    """Konfigurasi kecil di file JSON terpisah (di folder yang sama dengan file task).
    Bukan database task baru: task tetap hanya di studyflow_tasks.json."""

    def __init__(self, path):
        self.path = path
        self.data = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                self.data = normalize_settings(json.load(f))
        except (OSError, ValueError):
            self.data = dict(DEFAULT_SETTINGS)

    def save(self):
        try:
            folder = os.path.dirname(self.path) or "."
            os.makedirs(folder, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=folder, prefix=".studyflow-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self.path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        except OSError as exc:
            return f"{exc}\n\nFile: {self.path}"
        return None

    def update(self, **values):
        self.data = normalize_settings({**self.data, **values})
        return self.save()

    @property
    def daily_limit_minutes(self):
        h = self.data["daily_limit_hours"]
        return round(h * 60) if h else None

    @property
    def goal_tasks(self):
        return self.data["goal_weekly_tasks"]

    @property
    def goal_hours(self):
        return self.data["goal_weekly_hours"]

    @property
    def theme_color(self):
        return self.data["theme_color"]

    @property
    def appearance_mode(self):
        return self.data["appearance_mode"]

    @property
    def interface_style(self):
        return self.data["interface_style"]

    @property
    def user_name(self):
        return self.data["user_name"]


def short(text, limit=90):
    line = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    return line if len(line) <= limit else line[:limit - 1].rstrip() + "…"


def subject_accent(subject):
    return SUBJECT_ACCENTS[sum(ord(c) for c in subject) % len(SUBJECT_ACCENTS)]


def shade(hex_color, factor):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * factor))) for v in (r, g, b))


# ───────────────────────── Widget kecil ─────────────────────────
def make_button(parent, text, command, bg=None, fg=None, padx=16, pady=8, size=9):
    """Tombol berbasis Label supaya warnanya konsisten di semua OS + efek hover."""
    bg, fg = bg or INK, fg or ON_ACCENT   # diambil saat dipanggil agar ikut tema aktif
    lbl = tk.Label(parent, text=text, bg=bg, fg=fg, padx=padx, pady=pady,
                   font=(FONT, size, "bold"), cursor="hand2")
    hover = shade(bg, 0.93)
    lbl.bind("<Enter>", lambda e: lbl.configure(bg=hover))
    lbl.bind("<Leave>", lambda e: lbl.configure(bg=bg))
    lbl.bind("<Button-1>", lambda e: command())
    return lbl


def chip(parent, text, bg, fg, size=8):
    return tk.Label(parent, text=text, bg=bg, fg=fg, padx=8, pady=2,
                    font=(FONT, size, "bold"))


def progress_bar(parent, value, total, color, track=None, height=10, bg=None):
    track, bg = track or LINE, bg or WHITE
    cv = tk.Canvas(parent, height=height, bg=bg, highlightthickness=0, bd=0)
    pct = (value / total) if total else 0

    def draw(_event=None):
        cv.delete("all")
        w = cv.winfo_width()
        r = height / 2
        if w <= height:
            return
        cv.create_line(r, r, w - r, r, width=height, fill=track, capstyle="round")
        if pct > 0:
            x2 = max(r + 0.1, r + (w - 2 * r) * pct)
            cv.create_line(r, r, x2, r, width=height, fill=color, capstyle="round")

    cv.bind("<Configure>", draw)
    return cv


class ScrollFrame(tk.Frame):
    def __init__(self, parent, bg=None):
        bg = bg or BG
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            self.win, width=e.width))
        self.bind_all("<MouseWheel>", self._wheel, add="+")
        self.bind_all("<Button-4>", self._wheel, add="+")
        self.bind_all("<Button-5>", self._wheel, add="+")

    def _wheel(self, e):
        try:
            if not self.winfo_exists():
                return
            if e.widget.winfo_toplevel() is not self.winfo_toplevel():
                return
        except (AttributeError, tk.TclError, KeyError):
            return
        if self.canvas.yview() == (0.0, 1.0):
            return
        if e.num == 4:
            step = -1
        elif e.num == 5:
            step = 1
        elif sys.platform == "darwin":
            step = -e.delta
        else:
            step = -(e.delta // 120)
        self.canvas.yview_scroll(step, "units")


# ───────────────────────── Dialog tambah/edit ─────────────────────────
class TaskDialog(tk.Toplevel):
    def __init__(self, master, task=None, due=None, subjects=(), on_save=None,
                 confirm=None):
        super().__init__(master)
        self.task = task
        self.on_save = on_save
        self.confirm = confirm
        self.title("Edit task" if task else "New task")
        self.configure(bg=WHITE, padx=28, pady=24)
        self.resizable(False, False)
        self.transient(master)

        tk.Label(self, text="Edit task" if task else "Add a new task", bg=WHITE,
                 fg=INK, font=(FONT, 15, "bold")).pack(anchor="w")
        tk.Label(self, text="Small steps count. Keep it short and clear.", bg=WHITE,
                 fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(2, 16))

        self.title_var = tk.StringVar(value=task["title"] if task else "")
        self.subject_var = tk.StringVar(value=task["subject"] if task else "")
        self.due_var = tk.StringVar(
            value=task["due_date"] if task else (due or date.today()).isoformat())
        self.priority_var = tk.StringVar(value=task["priority"] if task else "Medium")
        self.sdate_var = tk.StringVar(value=(task.get("scheduled_date") or "") if task else "")
        self.start_var = tk.StringVar(value=(task.get("start_time") or "") if task else "")
        self.end_var = tk.StringVar(value=(task.get("end_time") or "") if task else "")
        self.duration_var = tk.StringVar()
        self.error_var = tk.StringVar()

        self._label("Title")
        self.title_entry = self._entry(self.title_var, 44)

        self._label("Description (optional)")
        self.desc = tk.Text(self, height=3, width=44, wrap="word", font=(FONT, 10),
                            relief="flat", bg=ROW, fg=INK, insertbackground=INK,
                            highlightthickness=1, highlightbackground=LINE,
                            highlightcolor=PINK_DARK, padx=8, pady=7)
        self.desc.pack(fill="x", pady=(0, 12))
        if task:
            self.desc.insert("1.0", task["description"])
        self.desc.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus(), "break")[1])

        row = tk.Frame(self, bg=WHITE)
        row.pack(fill="x", pady=(0, 12))
        left = tk.Frame(row, bg=WHITE)
        left.pack(side="left", fill="x", expand=True, padx=(0, 14))
        tk.Label(left, text="SUBJECT", bg=WHITE, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w", pady=(0, 4))
        values = sorted(set(DEFAULT_SUBJECTS) | set(subjects), key=str.casefold)
        self.subject_combo = ttk.Combobox(left, textvariable=self.subject_var,
                                          values=values, font=(FONT, 10))
        self.subject_combo.pack(fill="x", ipady=4)

        right = tk.Frame(row, bg=WHITE)
        right.pack(side="left")
        tk.Label(right, text="PRIORITY", bg=WHITE, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w", pady=(0, 4))
        seg = tk.Frame(right, bg=WHITE)
        seg.pack(anchor="w")
        self.priority_btns = {}
        for p in PRIORITIES:
            b = tk.Label(seg, text=p, padx=12, pady=6, cursor="hand2",
                         font=(FONT, 9, "bold"))
            b.pack(side="left", padx=(0, 4))
            b.bind("<Button-1>", lambda e, v=p: self._set_priority(v))
            self.priority_btns[p] = b
        self._paint_priority()

        self._label("Deadline (YYYY-MM-DD)")
        self.due_entry = self._entry(self.due_var, 44, pady=(0, 6))
        quick = tk.Frame(self, bg=WHITE)
        quick.pack(anchor="w", pady=(0, 10))
        for text, days in [("Today", 0), ("Tomorrow", 1), ("Next week", 7)]:
            make_button(quick, text, lambda d=days: self.due_var.set(
                (date.today() + timedelta(days=d)).isoformat()),
                bg=SIDEBAR, fg=INK, padx=10, pady=5, size=8).pack(side="left", padx=(0, 6))
        make_button(quick, "📅 Pick date", self._open_calendar,
                    bg=PINK, fg=PINK_DARK, padx=10, pady=5, size=8).pack(side="left")

        # Jadwal belajar (opsional) — terpisah dari deadline
        self._label("Study schedule (optional)")
        sched = tk.Frame(self, bg=WHITE)
        sched.pack(fill="x", pady=(0, 4))
        self.sdate_entry = self._small_entry(sched, "DATE", self.sdate_var, 12)
        self.start_entry = self._small_entry(sched, "START (24H)", self.start_var, 8)
        self.end_entry = self._small_entry(sched, "END (24H)", self.end_var, 8)
        sbtn = tk.Frame(sched, bg=WHITE)
        sbtn.pack(side="left", anchor="s")
        make_button(sbtn, "📅", self._open_sched_calendar, bg=PINK, fg=PINK_DARK,
                    padx=9, pady=6, size=8).pack(side="left", padx=(0, 4))
        make_button(sbtn, "Clear", self._clear_schedule, bg=SIDEBAR, fg=INK,
                    padx=9, pady=6, size=8).pack(side="left")
        tk.Label(self, textvariable=self.duration_var, bg=WHITE, fg=BLUE_DARK, anchor="w",
                 font=(FONT, 9, "bold")).pack(fill="x", pady=(0, 4))
        for var in (self.start_var, self.end_var):
            var.trace_add("write", lambda *a: self._update_duration())
        self._update_duration()

        tk.Label(self, textvariable=self.error_var, bg=WHITE, fg=RED, anchor="w",
                 justify="left", wraplength=380,
                 font=(FONT, 9, "bold")).pack(fill="x", pady=(0, 8))

        btns = tk.Frame(self, bg=WHITE)
        btns.pack(anchor="e")
        make_button(btns, "Cancel", self.destroy, bg=SIDEBAR, fg=INK).pack(
            side="left", padx=(0, 8))
        make_button(btns, "Save changes" if task else "Save task", self.submit,
                    bg=PINK_DARK).pack(side="left")

        for w in (self.title_entry, self.due_entry, self.subject_combo,
                  self.sdate_entry, self.start_entry, self.end_entry):
            w.bind("<Return>", lambda e: self.submit())
        self.bind("<Control-Return>", lambda e: self.submit())
        self.bind("<Escape>", lambda e: self.destroy())

        self.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
        y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.title_entry.focus_set()
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass

    def _label(self, text):
        tk.Label(self, text=text.upper(), bg=WHITE, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w", pady=(0, 4))

    def _entry(self, var, width, pady=(0, 12)):
        e = tk.Entry(self, textvariable=var, font=(FONT, 10), relief="flat",
                     bg=ROW, fg=INK, insertbackground=INK, width=width,
                     highlightthickness=1, highlightbackground=LINE,
                     highlightcolor=PINK_DARK)
        e.pack(fill="x", pady=pady, ipady=7)
        return e

    def _small_entry(self, parent, caption, var, width):
        box = tk.Frame(parent, bg=WHITE)
        box.pack(side="left", padx=(0, 10))
        tk.Label(box, text=caption, bg=WHITE, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w", pady=(0, 4))
        e = tk.Entry(box, textvariable=var, font=(FONT, 10), relief="flat", bg=ROW,
                     fg=INK, insertbackground=INK, width=width, highlightthickness=1,
                     highlightbackground=LINE, highlightcolor=PINK_DARK)
        e.pack(ipady=7)
        return e

    def _update_duration(self):
        mins = planner.duration_minutes(self.start_var.get(), self.end_var.get())
        self.duration_var.set(f"Duration: {planner.format_duration(mins)}" if mins else "")

    def _clear_schedule(self):
        for var in (self.sdate_var, self.start_var, self.end_var):
            var.set("")

    def _open_sched_calendar(self):
        addons.DatePickerDialog(
            self, parse_date(self.sdate_var.get()) or parse_date(self.due_var.get()),
            on_pick=lambda iso: self.sdate_var.set(iso), font_name=FONT,
            title="Pick study date")

    def _set_priority(self, value):
        self.priority_var.set(value)
        self._paint_priority()

    def _paint_priority(self):
        for p, b in self.priority_btns.items():
            if p == self.priority_var.get():
                b.configure(bg=PRIORITY_STYLE[p][1], fg=ON_ACCENT)
            else:
                b.configure(bg=ROW, fg=MUTED)

    def _open_calendar(self):
        addons.DatePickerDialog(
            self, parse_date(self.due_var.get()),
            on_pick=lambda iso: self.due_var.set(iso), font_name=FONT)

    def submit(self):
        data, field, message = validate_task_input(
            self.title_var.get(), self.subject_var.get(), self.due_var.get(),
            self.priority_var.get(), self.desc.get("1.0", "end-1c"),
            self.sdate_var.get(), self.start_var.get(), self.end_var.get())
        if data is None:
            self.error_var.set(message)
            {"title": self.title_entry, "subject": self.subject_combo,
             "due_date": self.due_entry, "scheduled_date": self.sdate_entry,
             "start_time": self.start_entry, "end_time": self.end_entry
             }.get(field, self.title_entry).focus_set()
            return
        if self.confirm and not self.confirm(self.task, data, self):
            return   # pengguna memilih kembali setelah melihat peringatan jadwal
        self.destroy()
        if self.on_save:
            self.on_save(self.task, data)


# ───────────────────────── Aplikasi ─────────────────────────
class StudyFlow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("StudyFlow | Study Planner")
        self.geometry("1240x780")
        self.minsize(1080, 680)
        self.font_name = FONT
        self.make_button = make_button
        self.current_page = "Dashboard"
        self.store = TaskStore()
        self.settings = SettingsStore(
            os.path.join(os.path.dirname(self.store.path) or ".", SETTINGS_FILE))
        self._apply_appearance()          # warna & kepadatan dari pengaturan tersimpan
        self.configure(bg=BG)
        ui = SimpleNamespace(button=make_button, chip=chip, bar=progress_bar,
                             accent=subject_accent, priority_style=PRIORITY_STYLE)
        self.planner = planner.PlannerView(self, FONT, ui)
        self.progress = analytics.ProgressView(self, FONT, ui)
        self.dashboard = views.DashboardView(self, FONT, ui)
        self.settings_view = views.SettingsView(self, FONT, ui)
        self.about_view = views.AboutView(self, FONT, ui)

        # State filter/sort My Tasks (dibuat sekali, dipakai ulang)
        self.f_search = tk.StringVar()
        self.f_subject = tk.StringVar(value=ALL_SUBJECTS)
        self.f_priority = tk.StringVar(value=ALL_PRIORITIES)
        self.f_status = tk.StringVar(value=STATUS_OPTIONS[0])
        self.f_sort = tk.StringVar(value=SORT_OPTIONS[0])
        self.f_search.trace_add("write", lambda *a: self._on_filter_change())
        self.pomodoro = addons.PomodoroController(self, font_name=FONT)
        self.bind("<Control-n>", self._shortcut_add)
        self.bind("<Control-N>", self._shortcut_add)
        self.bind("<Control-f>", self._shortcut_search)
        self.bind("<Control-F>", self._shortcut_search)
        for key, page in [("1", "Dashboard"), ("2", "My Tasks"),
                     ("3", "Weekly Planner"), ("4", "Progress"),
                     ("5", "Focus Timer"), ("6", "Settings"), ("7", "About")]:
            self.bind(f"<Control-Key-{key}>", lambda e, p=page: self.navigate(p))
        self._styles()
        self._layout()
        self.show_dashboard()
        if self.store.load_warning:
            self.after(250, lambda: messagebox.showwarning(
                "StudyFlow data", self.store.load_warning, parent=self))

    @property
    def tasks(self):
        return self.store.tasks

    # ── setup ──
    def sp(self, n):
        return sp(n)

    # ── tema & tampilan ──
    def _apply_appearance(self):
        """Terapkan warna tema + kepadatan dari pengaturan (belum menggambar apa pun)."""
        global DENSITY
        st = self.settings
        prefers_dark = theme.system_prefers_dark() if st.appearance_mode == "Auto" else False
        apply_palette(theme.build_palette(st.theme_color, st.appearance_mode, prefers_dark))
        DENSITY = theme.DENSITY[st.interface_style]

    def set_appearance(self, **values):
        """Simpan pengaturan tampilan/profil lalu bangun ulang UI seketika."""
        error = self.settings.update(**values)
        if error:
            messagebox.showerror("StudyFlow settings",
                                 f"Could not save your settings.\n\n{error}", parent=self)
        self.rebuild_ui()

    def rebuild_ui(self):
        self._apply_appearance()
        for w in self.winfo_children():
            if not isinstance(w, tk.Toplevel):     # dialog yang sedang terbuka dibiarkan
                w.destroy()
        self.configure(bg=BG)
        self._styles()
        self._layout()
        self._render()

    def _styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Vertical.TScrollbar", background=LINE, troughcolor=BG,
                        bordercolor=BG, arrowcolor=MUTED, relief="flat")
        style.map("Vertical.TScrollbar", background=[("active", shade(LINE, 0.9))])
        style.configure("TCombobox", fieldbackground=ROW, background=WHITE,
                        foreground=INK, bordercolor=LINE, lightcolor=LINE,
                        darkcolor=LINE, arrowcolor=MUTED, padding=4)
        style.map("TCombobox",
                  fieldbackground=[("readonly", ROW)],
                  selectbackground=[("readonly", ROW)],
                  selectforeground=[("readonly", INK)],
                  foreground=[("readonly", INK)],
                  bordercolor=[("focus", PINK_DARK)])
        self.option_add("*TCombobox*Listbox.font", (FONT, 10))
        self.option_add("*TCombobox*Listbox.background", WHITE)
        self.option_add("*TCombobox*Listbox.foreground", INK)
        self.option_add("*TCombobox*Listbox.selectBackground", PINK)
        self.option_add("*TCombobox*Listbox.selectForeground", INK)

    def _nav_item(self, name, icon):
        btn = tk.Label(self.sidebar, text=f"  {icon}   {name}", bg=SIDEBAR, fg=INK,
                       font=(FONT, 10, "bold"), anchor="w", padx=14, pady=sp(10),
                       cursor="hand2")
        btn.pack(fill="x", padx=12, pady=1)
        btn.bind("<Button-1>", lambda e, n=name: self.navigate(n))
        btn.bind("<Enter>", lambda e, n=name, b=btn: b.configure(
            bg=PINK if n == self.current_page else LINE))
        btn.bind("<Leave>", lambda e, n=name, b=btn: b.configure(
            bg=PINK if n == self.current_page else SIDEBAR))
        self.nav[name] = btn

    def _layout(self):
        self.sidebar = tk.Frame(self, bg=SIDEBAR, width=220)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        logo = tk.Frame(self.sidebar, bg=SIDEBAR)
        logo.pack(fill="x", padx=22, pady=(sp(26), sp(22)))
        tk.Label(logo, text="✿", bg=SIDEBAR, fg=PINK_DARK,
                 font=(FONT, 20)).pack(side="left")
        box = tk.Frame(logo, bg=SIDEBAR)
        box.pack(side="left", padx=8)
        tk.Label(box, text="StudyFlow", bg=SIDEBAR, fg=INK,
                 font=(FONT, 14, "bold")).pack(anchor="w")
        tk.Label(box, text="Study planner", bg=SIDEBAR, fg=MUTED,
                 font=(FONT, 8)).pack(anchor="w")

        self.nav = {}
        for name, icon in [("Dashboard", "▦"), ("My Tasks", "☑"),
                           ("Weekly Planner", "▤"), ("Progress", "◔"),
                           ("Focus Timer", "◷")]:
            self._nav_item(name, icon)
        tk.Frame(self.sidebar, bg=LINE, height=1).pack(fill="x", padx=24, pady=sp(10))
        for name, icon in [("Settings", "⚙"), ("About", "ⓘ")]:
            self._nav_item(name, icon)

        self.side_card = tk.Frame(self.sidebar, bg=WHITE, padx=14, pady=sp(12))
        self.side_card.pack(side="bottom", fill="x", padx=14, pady=sp(18))
        round_corners(self.side_card, outer=SIDEBAR, radius=14, fill=WHITE)

        main = tk.Frame(self, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        self.scroll = ScrollFrame(main)
        self.scroll.pack(fill="both", expand=True)
        self.content = tk.Frame(self.scroll.inner, bg=BG)
        self.content.pack(fill="both", expand=True, padx=sp(32), pady=sp(24))

    # ── navigasi ──
    def navigate(self, page):
        self.current_page = page
        self.scroll.canvas.yview_moveto(0)
        self._render()

    def refresh(self):
        """Gambar ulang halaman aktif dari store; dipanggil setelah data berubah."""
        y = self.scroll.canvas.yview()[0]
        self._render()
        self.update_idletasks()
        self.scroll.canvas.yview_moveto(y)

    def _render(self):
        {"Dashboard": self.show_dashboard, "My Tasks": self.show_tasks,
         "Weekly Planner": self.show_planner, "Progress": self.show_progress,
         "Focus Timer": self.show_timer, "Settings": self.show_settings,
         "About": self.show_about}[self.current_page]()

    def clear(self):
        for w in self.content.winfo_children():
            w.destroy()
        for name, btn in self.nav.items():
            active = name == self.current_page
            btn.configure(bg=PINK if active else SIDEBAR,
                          fg=PINK_DARK if active else INK)
        self._sidebar_progress()

    def _sidebar_progress(self):
        clear_children(self.side_card)
        total = len(self.tasks)
        done = sum(t["done"] for t in self.tasks)
        pct = round(done / total * 100) if total else 0
        msg = ("Let's get started!" if not total else
               "You're doing great!" if pct >= 60 else "Keep going!")
        cat = tk.Canvas(self.side_card, width=150, height=96, bg=WHITE,
                        highlightthickness=0, bd=0)
        cat.pack()
        views.draw_cat(cat, 150, 96)
        tk.Label(self.side_card, text=msg, bg=WHITE, fg=INK,
                 font=(FONT, 10, "bold")).pack(pady=(4, 0))
        tk.Label(self.side_card, text=f"{pct}% of tasks done", bg=WHITE, fg=MUTED,
                 font=(FONT, 8)).pack(pady=(0, 6))
        progress_bar(self.side_card, done, total, PINK_DARK, height=8).pack(fill="x")

    # ── komponen UI ──
    def heading(self, title, subtitle, action=None, icon=None):
        """Header halaman: judul + sapaan di kiri; aksi, search, lonceng, avatar di kanan."""
        return views.build_topbar(self, self.content, title, subtitle, action, icon)

    def panel(self, parent, bg=None, padx=20, pady=18):
        bg = bg or WHITE
        card = tk.Frame(parent, bg=bg, padx=sp(padx), pady=sp(pady),
                        highlightbackground=LINE, highlightthickness=1)
        round_corners(card, outer=parent.cget("bg"), radius=12, fill=bg)
        return card

    def stat_card(self, parent, label, value, bg, accent):
        card = tk.Frame(parent, bg=bg, padx=sp(18), pady=sp(16),
                        highlightbackground=LINE, highlightthickness=1)
        tk.Label(card, text=label.upper(), bg=bg, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w")
        tk.Label(card, text=str(value), bg=bg, fg=accent,
                 font=(FONT, 25, "bold")).pack(anchor="w", pady=(6, 0))
        round_corners(card, outer=parent.cget("bg"), radius=12, fill=bg)
        return card

    def empty_state(self, parent, icon, text, hint=None, bg=WHITE):
        box = tk.Frame(parent, bg=bg)
        box.pack(fill="x", pady=26)
        tk.Label(box, text=icon, bg=bg, fg=LINE, font=(FONT, 30)).pack()
        tk.Label(box, text=text, bg=bg, fg=MUTED, font=(FONT, 10)).pack(pady=(6, 0))
        if hint:
            tk.Label(box, text=hint, bg=bg, fg=MUTED, font=(FONT, 9)).pack(pady=(2, 0))

    def task_row(self, parent, task, bg=ROW, actions=True):
        row = tk.Frame(parent, bg=bg, padx=12, pady=sp(10))
        row.pack(fill="x", pady=3)
        done = task["done"]
        pbg, pfg = PRIORITY_STYLE[task["priority"]]

        tk.Frame(row, bg=LINE if done else pfg, width=4).pack(
            side="left", fill="y", padx=(0, 10))

        check = tk.Label(row, text="✔" if done else "○", bg=bg, cursor="hand2",
                         fg=GREEN_DARK if done else PINK_DARK, font=(FONT, 15, "bold"))
        check.pack(side="left")
        check.bind("<Button-1>", lambda e: self.toggle(task))

        if actions:
            dele = tk.Label(row, text="✕", bg=bg, fg=MUTED, cursor="hand2",
                            font=(FONT, 10))
            dele.pack(side="right", padx=(8, 0))
            dele.bind("<Button-1>", lambda e: self.delete_task(task))
            dele.bind("<Enter>", lambda e: dele.configure(fg=RED))
            dele.bind("<Leave>", lambda e: dele.configure(fg=MUTED))
            edit = tk.Label(row, text="✎", bg=bg, fg=MUTED, cursor="hand2",
                            font=(FONT, 11))
            edit.pack(side="right", padx=(8, 0))
            edit.bind("<Button-1>", lambda e: self.edit_task(task))
            edit.bind("<Enter>", lambda e: edit.configure(fg=BLUE_DARK))
            edit.bind("<Leave>", lambda e: edit.configure(fg=MUTED))

        text, color = due_label(task)
        tk.Label(row, text=text, bg=bg, fg=color,
                 font=(FONT, 9, "bold" if color != MUTED else "normal")
                 ).pack(side="right")

        mid = tk.Frame(row, bg=bg)
        mid.pack(side="left", fill="x", expand=True, padx=(10, 8))
        line = tk.Frame(mid, bg=bg)
        line.pack(fill="x")
        title_lbl = tk.Label(line, text=task["title"], bg=bg, fg=MUTED if done else INK,
                             cursor="hand2",
                             font=(FONT, 10, "bold overstrike" if done else "bold"))
        title_lbl.pack(side="left", padx=(0, 8))
        title_lbl.bind("<Button-1>", lambda e, t=task: self.view_task(t))
        chip(line, task["subject"], SIDEBAR, SUBJECT_FG).pack(side="left", padx=(0, 4))
        chip(line, task["priority"], pbg, pfg).pack(side="left")
        if task["description"].strip():
            tk.Label(mid, text=short(task["description"]), bg=bg, fg=MUTED,
                     font=(FONT, 9), anchor="w").pack(fill="x", pady=(3, 0))
        sched = schedule_text(task)
        if sched:
            tk.Label(mid, text=f"▤ Study: {sched}", bg=bg, fg=BLUE_DARK,
                     font=(FONT, 9), anchor="w").pack(fill="x", pady=(3, 0))
        return row

    # ── aksi data (semua lewat store lalu refresh semua halaman) ──
    def _after_change(self, error):
        if error:
            messagebox.showerror("Could not save", error, parent=self)
        self.refresh()

    def toggle(self, task):
        self._after_change(self.store.toggle(task["id"]))

    def add_task(self, due=None):
        TaskDialog(self, due=due, subjects=self.store.subjects(),
                   on_save=self._store_task, confirm=self._confirm_schedule)

    def edit_task(self, task):
        TaskDialog(self, task=task, subjects=self.store.subjects(),
                   on_save=self._store_task, confirm=self._confirm_schedule)

    def _store_task(self, task, data):
        if task is None:
            self._after_change(self.store.add(data))
        else:
            self._after_change(self.store.update(task["id"], data))

    # ── aksi jadwal belajar (Phase 3). Tidak pernah menyentuh due_date. ──
    def _confirm_schedule(self, task, data, parent=None):
        """Tampilkan peringatan (konflik / batas harian / lewat deadline) sebelum menyimpan.
        Hanya peringatan: pengguna tetap boleh melanjutkan. True = lanjut simpan."""
        if data.get("scheduled_date") is None:
            return True
        keys = planner.SCHEDULE_KEYS
        due = data.get("due_date", task.get("due_date") if task else None)
        if task and all(task.get(k) == data.get(k) for k in keys) \
                and due == task.get("due_date"):
            return True   # jadwal & deadline tidak berubah: jangan ganggu lagi
        warnings = planner.schedule_warnings(
            self.tasks, data.get("title") or (task["title"] if task else "this task"),
            due, data, task_id=task["id"] if task else None,
            limit_minutes=self.settings.daily_limit_minutes,
            task_done=bool(task and task["done"]))
        if not warnings:
            return True
        return messagebox.askyesno(
            "Schedule warning", "\n\n".join(warnings) + "\n\nSave this schedule anyway?",
            icon="warning", default="no", parent=parent or self)

    def add_schedule(self, day=None):
        if not self.tasks:
            messagebox.showinfo("Add schedule",
                                "Create a task first (+ Add task or Ctrl+N), "
                                "then plan when to work on it.", parent=self)
            return
        planner.ScheduleDialog(self, self.tasks, day=day, font_name=FONT,
                               on_save=self._store_schedule, confirm=self._confirm_schedule)

    def edit_schedule(self, task, day=None):
        planner.ScheduleDialog(self, self.tasks, task=task, day=day, font_name=FONT,
                               on_save=self._store_schedule, confirm=self._confirm_schedule)

    def _store_schedule(self, task, data):
        self._after_change(self.store.update(task["id"], {k: data[k] for k in planner.SCHEDULE_KEYS}))

    def remove_schedule(self, task):
        if messagebox.askyesno("Delete schedule",
                               f'Remove the study schedule of "{task["title"]}"?\n'
                               "The task and its deadline are kept.",
                               icon="warning", default="no", parent=self):
            self._after_change(self.store.update(task["id"], {k: None for k in planner.SCHEDULE_KEYS}))

    def edit_daily_limit(self):
        st = self.settings

        def submit(values):
            hours, err = parse_target(values["hours"], maximum=24, label="Daily limit")
            if err:
                return err
            err = st.update(daily_limit_hours=hours)
            self.refresh()
            return err

        limit = st.data["daily_limit_hours"]
        addons.NumberSettingsDialog(
            self, "Daily study limit",
            "You'll get a warning when planned study time in a day goes above this limit. "
            "Nothing is blocked or removed. Leave empty or enter 0 to turn it off.",
            [{"key": "hours", "label": "Maximum planned hours per day",
              "hint": "Hours, e.g. 8 or 6.5", "value": f"{limit:g}" if limit else ""}],
            submit, font_name=FONT)

    def delete_task(self, task):
        if messagebox.askyesno("Delete task",
                               f'Delete "{task["title"]}"?\nThis can\'t be undone.',
                               icon="warning", default="no", parent=self):
            self._after_change(self.store.delete(task["id"]))

    # ── halaman: Dashboard ──
    def show_dashboard(self):
        self.current_page = "Dashboard"
        self.clear()
        self.dashboard.render()

    def show_settings(self):
        self.current_page = "Settings"
        self.clear()
        self.settings_view.render()

    def show_about(self):
        self.current_page = "About"
        self.clear()
        self.about_view.render()

    # ── halaman: My Tasks ──
    def show_tasks(self):
        self.current_page = "My Tasks"
        self.clear()
        self.heading("My Tasks", "Everything you need to get done, in one place.",
                     self.add_task)

        subjects = self.store.subjects()
        if self.f_subject.get() not in [ALL_SUBJECTS] + subjects:
            self.f_subject.set(ALL_SUBJECTS)  # subject yang dipilih sudah tidak ada

        bar = self.panel(self.content, pady=14)
        bar.pack(fill="x", pady=(0, 14))
        grid = tk.Frame(bar, bg=WHITE)
        grid.pack(fill="x")
        for i, weight in enumerate((3, 2, 2, 2, 2)):
            grid.columnconfigure(i, weight=weight, uniform="filters")

        def label(col, text):
            tk.Label(grid, text=text.upper(), bg=WHITE, fg=MUTED,
                     font=(FONT, 8, "bold")).grid(row=0, column=col, sticky="w",
                                                  padx=(0, 10), pady=(0, 4))

        def combo(col, var, values):
            cb = ttk.Combobox(grid, textvariable=var, values=list(values),
                              state="readonly", font=(FONT, 10))
            cb.grid(row=1, column=col, sticky="ew", padx=(0, 10), ipady=3)
            cb.bind("<<ComboboxSelected>>", self._on_filter_change)

        label(0, "Search title or subject")
        self.search_entry = tk.Entry(
         grid, textvariable=self.f_search, font=(FONT, 10), relief="flat",
         bg=ROW, fg=INK, insertbackground=INK, highlightthickness=1,
         highlightbackground=LINE, highlightcolor=PINK_DARK)
        self.search_entry.grid(row=1, column=0, sticky="ew", padx=(0, 10), ipady=6)
        label(1, "Subject")
        combo(1, self.f_subject, [ALL_SUBJECTS] + subjects)
        label(2, "Priority")
        combo(2, self.f_priority, [ALL_PRIORITIES] + list(PRIORITIES))
        label(3, "Status")
        combo(3, self.f_status, STATUS_OPTIONS)
        label(4, "Sort by")
        combo(4, self.f_sort, SORT_OPTIONS)

        meta = tk.Frame(bar, bg=WHITE)
        meta.pack(fill="x", pady=(12, 0))
        self.count_label = tk.Label(meta, text="", bg=WHITE, fg=MUTED, font=(FONT, 9))
        self.count_label.pack(side="left")
        actions_bar = tk.Frame(meta, bg=WHITE)
        actions_bar.pack(side="right")
        for label_txt, color, cmd in [
         ("Export CSV", GREEN_DARK, self.export_csv),
         ("Import JSON", BLUE_DARK, self.import_json),
         ("Clear completed", RED, self.clear_completed),
         ("Reset filters", MUTED, self.reset_filters),
     ]:
         btn = tk.Label(actions_bar, text=label_txt, bg=WHITE, fg=color,
                        font=(FONT, 9, "bold"), cursor="hand2")
         btn.pack(side="left", padx=(14, 0))
         btn.bind("<Button-1>", lambda e, fn=cmd: fn())

        self.task_list = self.panel(self.content)
        self.task_list.pack(fill="x")
        self._render_task_list()

    def reset_filters(self):
        self.f_subject.set(ALL_SUBJECTS)
        self.f_priority.set(ALL_PRIORITIES)
        self.f_status.set(STATUS_OPTIONS[0])
        self.f_sort.set(SORT_OPTIONS[0])
        self.f_search.set("")
        self._on_filter_change()

    def _on_filter_change(self, event=None):
        if event is not None:
            try:
                event.widget.selection_clear()
            except (AttributeError, tk.TclError):
                pass
        self._render_task_list()

    def _filters_active(self):
        return (self.f_search.get().strip() or self.f_subject.get() != ALL_SUBJECTS
                or self.f_priority.get() != ALL_PRIORITIES
                or self.f_status.get() != STATUS_OPTIONS[0])

    def _render_task_list(self):
        if self.current_page != "My Tasks":
            return
        try:
            if not self.task_list.winfo_exists():
                return
        except (AttributeError, tk.TclError):
            return
        clear_children(self.task_list)
        subject = self.f_subject.get()
        priority = self.f_priority.get()
        status = self.f_status.get()
        items = query_tasks(
            self.tasks, self.f_search.get(),
            None if subject == ALL_SUBJECTS else subject,
            None if priority == ALL_PRIORITIES else priority,
            None if status == STATUS_OPTIONS[0] else status,
            self.f_sort.get())
        self.count_label.configure(
            text=f"Showing {len(items)} of {len(self.tasks)} tasks")
        if not items:
            if self.tasks and self._filters_active():
                self.empty_state(self.task_list, "✿", "No tasks match your filters.",
                                 "Try changing the filters or press “Reset filters”.")
            else:
                self.empty_state(self.task_list, "✿", "No tasks yet.",
                                 "Use “+ Add task” to create your first one.")
            return
        for t in items:
            self.task_row(self.task_list, t)

    # ── halaman: Weekly Planner ──
    def show_planner(self):
        self.current_page = "Weekly Planner"
        self.clear()
        self.planner.render()

    # ── halaman: Progress & Analytics ──
    def show_progress(self):
        self.current_page = "Progress"
        self.clear()
        self.progress.render()

    def _shortcut_add(self, _event=None):
        if any(isinstance(w, tk.Toplevel) for w in self.winfo_children()):
            return
        self.add_task()

    def _shortcut_search(self, _event=None):
        if self.current_page != "My Tasks":
            self.navigate("My Tasks")
        if hasattr(self, "search_entry") and self.search_entry.winfo_exists():
            self.search_entry.focus_set()
            self.search_entry.select_range(0, "end")

    def view_task(self, task):
        due_text, due_color = due_label(task)
        addons.TaskDetailDialog(
            self, task, due_text, due_color, PRIORITY_STYLE,
            on_edit=self.edit_task, on_toggle=self.toggle, font_name=FONT,
            schedule_text=schedule_text(task),
            completed_text=task.get("completion_date") if task["done"] else None)

    def export_csv(self):
        if not self.tasks:
            messagebox.showinfo("Export CSV", "Belum ada tugas untuk diekspor.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="Export tasks to CSV",
            defaultextension=".csv", initialfile="studyflow_tasks.csv",
            filetypes=[("CSV files", "*.csv")])
        if not path:
            return
        err = addons.export_tasks_csv(self.tasks, path)
        if err:
            messagebox.showerror("Export failed", err, parent=self)
        else:
            messagebox.showinfo("Export berhasil", f"Tugas disimpan ke:\n{path}", parent=self)

    def import_json(self):
        path = filedialog.askopenfilename(
            parent=self, title="Import tasks from JSON",
            filetypes=[("JSON files", "*.json")])
        if not path:
            return
        added, err = addons.import_tasks_json(self.store, path, normalize_task)
        if err:
            messagebox.showerror("Import failed", err, parent=self)
            return
        self.refresh()
        messagebox.showinfo("Import selesai",
                            f"{added} tugas baru berhasil diimpor.", parent=self)

    def clear_completed(self):
        done_count = sum(1 for t in self.tasks if t["done"])
        if done_count == 0:
            messagebox.showinfo("Clear completed",
                                "Tidak ada tugas selesai untuk dihapus.", parent=self)
            return
        if messagebox.askyesno("Clear completed",
                               f"Hapus {done_count} tugas yang sudah selesai?\n"
                               "Tindakan ini tidak dapat dibatalkan.",
                               icon="warning", default="no", parent=self):
            _, err = addons.clear_completed_tasks(self.store)
            self._after_change(err)

    def show_timer(self):
        self.current_page = "Focus Timer"
        self.clear()
        self.pomodoro.render()

if __name__ == "__main__":
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    StudyFlow().mainloop()