import os
import sys
import json
import uuid
import shutil
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import studyflow_addons as addons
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
TASK_FIELDS = ("id", "title", "subject", "description", "due_date", "priority", "done")

ALL_SUBJECTS = "All subjects"
ALL_PRIORITIES = "All priorities"
STATUS_OPTIONS = ("All status", "To do", "Done", "Overdue")
SORT_OPTIONS = ("Nearest deadline", "Farthest deadline", "Highest priority",
                "Lowest priority", "Name A–Z")

FILE_NAME = "studyflow_tasks.json"


# ───────────────────────── Tanggal ─────────────────────────
def parse_date(text):
    try:
        return datetime.strptime(str(text).strip(), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def is_overdue(task):
    d = parse_date(task.get("due_date"))
    return (not task["done"]) and d is not None and d < date.today()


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

    ordered = {k: t[k] for k in TASK_FIELDS}
    ordered.update({k: v for k, v in t.items() if k not in ordered})
    return ordered, changed


def validate_task_input(title, subject, due, priority, description=""):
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
    return {"title": title, "subject": subject, "description": description,
            "due_date": parsed.isoformat(), "priority": priority}, None, None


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

    def update(self, task_id, data):
        task = self.find(task_id)
        if task is None:
            return "That task no longer exists."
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
        task["done"] = not task["done"]
        return self.save()

    def subjects(self):
        return sorted({t["subject"] for t in self.tasks}, key=str.casefold)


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
def make_button(parent, text, command, bg=INK, fg=WHITE, padx=16, pady=8, size=9):
    """Tombol berbasis Label supaya warnanya konsisten di semua OS + efek hover."""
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


def progress_bar(parent, value, total, color, track=LINE, height=10, bg=WHITE):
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
    def __init__(self, parent, bg=BG):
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
    def __init__(self, master, task=None, due=None, subjects=(), on_save=None):
        super().__init__(master)
        self.task = task
        self.on_save = on_save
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
        self.error_var = tk.StringVar()

        self._label("Title")
        self.title_entry = self._entry(self.title_var, 44)

        self._label("Description (optional)")
        self.desc = tk.Text(self, height=4, width=44, wrap="word", font=(FONT, 10),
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
            
        tk.Label(self, textvariable=self.error_var, bg=WHITE, fg=RED, anchor="w",
                 justify="left", wraplength=380,
                 font=(FONT, 9, "bold")).pack(fill="x", pady=(0, 8))

        btns = tk.Frame(self, bg=WHITE)
        btns.pack(anchor="e")
        make_button(btns, "Cancel", self.destroy, bg=SIDEBAR, fg=INK).pack(
            side="left", padx=(0, 8))
        make_button(btns, "Save changes" if task else "Save task", self.submit,
                    bg=PINK_DARK).pack(side="left")

        for w in (self.title_entry, self.due_entry, self.subject_combo):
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

    def _set_priority(self, value):
        self.priority_var.set(value)
        self._paint_priority()

    def _paint_priority(self):
        for p, b in self.priority_btns.items():
            if p == self.priority_var.get():
                b.configure(bg=PRIORITY_STYLE[p][1], fg=WHITE)
            else:
                b.configure(bg=ROW, fg=MUTED)

    def _open_calendar(self):
        addons.DatePickerDialog(
            self, parse_date(self.due_var.get()),
            on_pick=lambda iso: self.due_var.set(iso), font_name=FONT)

    def submit(self):
        data, field, message = validate_task_input(
            self.title_var.get(), self.subject_var.get(), self.due_var.get(),
            self.priority_var.get(), self.desc.get("1.0", "end-1c"))
        if data is None:
            self.error_var.set(message)
            {"title": self.title_entry, "subject": self.subject_combo,
             "due_date": self.due_entry}.get(field, self.title_entry).focus_set()
            return
        self.destroy()
        if self.on_save:
            self.on_save(self.task, data)


# ───────────────────────── Aplikasi ─────────────────────────
class StudyFlow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("StudyFlow | Study Planner")
        self.geometry("1180x760")
        self.minsize(1000, 660)
        self.configure(bg=BG)
        self.current_page = "Dashboard"
        self.week_offset = 0
        self.store = TaskStore()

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
                     ("5", "Focus Timer")]:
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
    def _styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Vertical.TScrollbar", background=LINE, troughcolor=BG,
                        bordercolor=BG, arrowcolor=MUTED, relief="flat")
        style.map("Vertical.TScrollbar", background=[("active", "#D9CFE1")])
        style.configure("TCombobox", fieldbackground=ROW, background=WHITE,
                        foreground=INK, bordercolor=LINE, lightcolor=LINE,
                        darkcolor=LINE, arrowcolor=MUTED, padding=4)
        style.map("TCombobox",
                  fieldbackground=[("readonly", ROW)],
                  selectbackground=[("readonly", ROW)],
                  selectforeground=[("readonly", INK)],
                  bordercolor=[("focus", PINK_DARK)])
        self.option_add("*TCombobox*Listbox.font", (FONT, 10))
        self.option_add("*TCombobox*Listbox.selectBackground", PINK)
        self.option_add("*TCombobox*Listbox.selectForeground", INK)

    def _layout(self):
        self.sidebar = tk.Frame(self, bg=SIDEBAR, width=220)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        logo = tk.Frame(self.sidebar, bg=SIDEBAR)
        logo.pack(fill="x", padx=22, pady=(28, 26))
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
            btn = tk.Label(self.sidebar, text=f"  {icon}   {name}", bg=SIDEBAR, fg=INK,
                           font=(FONT, 10, "bold"), anchor="w", padx=14, pady=11,
                           cursor="hand2")
            btn.pack(fill="x", padx=12, pady=2)
            btn.bind("<Button-1>", lambda e, n=name: self.navigate(n))
            btn.bind("<Enter>", lambda e, n=name, b=btn: b.configure(
                bg=PINK if n == self.current_page else LINE))
            btn.bind("<Leave>", lambda e, n=name, b=btn: b.configure(
                bg=PINK if n == self.current_page else SIDEBAR))
            self.nav[name] = btn

        self.side_card = tk.Frame(self.sidebar, bg=WHITE, padx=16, pady=14,
                                  highlightbackground=LINE, highlightthickness=1)
        self.side_card.pack(side="bottom", fill="x", padx=14, pady=20)

        main = tk.Frame(self, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        self.scroll = ScrollFrame(main)
        self.scroll.pack(fill="both", expand=True)
        self.content = tk.Frame(self.scroll.inner, bg=BG)
        self.content.pack(fill="both", expand=True, padx=36, pady=28)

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
      "Focus Timer": self.show_timer
      }[self.current_page]()

    def clear(self):
        for w in self.content.winfo_children():
            w.destroy()
        for name, btn in self.nav.items():
            active = name == self.current_page
            btn.configure(bg=PINK if active else SIDEBAR,
                          fg=PINK_DARK if active else INK)
        self._sidebar_progress()

    def _sidebar_progress(self):
        for w in self.side_card.winfo_children():
            w.destroy()
        total = len(self.tasks)
        done = sum(t["done"] for t in self.tasks)
        pct = round(done / total * 100) if total else 0
        tk.Label(self.side_card, text="Overall progress", bg=WHITE, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w")
        tk.Label(self.side_card, text=f"{pct}%", bg=WHITE, fg=INK,
                 font=(FONT, 18, "bold")).pack(anchor="w", pady=(2, 6))
        progress_bar(self.side_card, done, total, PINK_DARK, height=8).pack(fill="x")

    # ── komponen UI ──
    def heading(self, title, subtitle, action=None):
        top = tk.Frame(self.content, bg=BG)
        top.pack(fill="x", pady=(0, 22))
        left = tk.Frame(top, bg=BG)
        left.pack(side="left")
        tk.Label(left, text=title, bg=BG, fg=INK,
                 font=(FONT, 22, "bold")).pack(anchor="w")
        tk.Label(left, text=subtitle, bg=BG, fg=MUTED,
                 font=(FONT, 10)).pack(anchor="w", pady=(4, 0))
        if action:
            make_button(top, "+  Add task", action, bg=PINK_DARK, padx=18,
                        pady=10).pack(side="right")

    def panel(self, parent, bg=WHITE, padx=20, pady=18):
        return tk.Frame(parent, bg=bg, padx=padx, pady=pady,
                        highlightbackground=LINE, highlightthickness=1)

    def stat_card(self, parent, label, value, bg, accent):
        card = tk.Frame(parent, bg=bg, padx=18, pady=16,
                        highlightbackground=LINE, highlightthickness=1)
        tk.Label(card, text=label.upper(), bg=bg, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w")
        tk.Label(card, text=str(value), bg=bg, fg=accent,
                 font=(FONT, 25, "bold")).pack(anchor="w", pady=(6, 0))
        return card

    def empty_state(self, parent, icon, text, hint=None, bg=WHITE):
        box = tk.Frame(parent, bg=bg)
        box.pack(fill="x", pady=26)
        tk.Label(box, text=icon, bg=bg, fg=LINE, font=(FONT, 30)).pack()
        tk.Label(box, text=text, bg=bg, fg=MUTED, font=(FONT, 10)).pack(pady=(6, 0))
        if hint:
            tk.Label(box, text=hint, bg=bg, fg=MUTED, font=(FONT, 9)).pack(pady=(2, 0))

    def task_row(self, parent, task, bg=ROW, actions=True):
        row = tk.Frame(parent, bg=bg, padx=12, pady=10)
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
                   on_save=self._store_task)

    def edit_task(self, task):
        TaskDialog(self, task=task, subjects=self.store.subjects(),
                   on_save=self._store_task)

    def _store_task(self, task, data):
        if task is None:
            self._after_change(self.store.add(data))
        else:
            self._after_change(self.store.update(task["id"], data))

    def delete_task(self, task):
        if messagebox.askyesno("Delete task",
                               f'Delete "{task["title"]}"?\nThis can\'t be undone.',
                               icon="warning", default="no", parent=self):
            self._after_change(self.store.delete(task["id"]))

    # ── halaman: Dashboard ──
    def show_dashboard(self):
        self.current_page = "Dashboard"
        self.clear()
        hour = datetime.now().hour
        greet = ("Good morning" if hour < 12 else
                 "Good afternoon" if hour < 17 else "Good evening")
        today = date.today()
        self.heading(greet, f"{today.strftime('%A, %d %B %Y')}  ·  "
                            "here’s what’s on your study list.", self.add_task)

        total = len(self.tasks)
        done = sum(t["done"] for t in self.tasks)
        overdue = sum(is_overdue(t) for t in self.tasks)
        stats = tk.Frame(self.content, bg=BG)
        stats.pack(fill="x", pady=(0, 20))
        cards = [("All tasks", total, WHITE, INK), ("Completed", done, GREEN, GREEN_DARK),
                 ("To do", total - done, BLUE, BLUE_DARK),
                 ("Overdue", overdue, RED_BG, RED)]
        for i, (label, value, color, accent) in enumerate(cards):
            stats.columnconfigure(i, weight=1, uniform="stat")
            self.stat_card(stats, label, value, color, accent).grid(
                row=0, column=i, sticky="nsew", padx=(0, 12 if i < 3 else 0))

        lower = tk.Frame(self.content, bg=BG)
        lower.pack(fill="both", expand=True)
        lower.columnconfigure(0, weight=1)
        focus = self.panel(lower)
        focus.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        tk.Label(focus, text="Up next", bg=WHITE, fg=INK,
                 font=(FONT, 13, "bold")).pack(anchor="w", pady=(0, 10))

        upcoming = sort_tasks([t for t in self.tasks if not t["done"]],
                              "Nearest deadline")
        if not self.tasks:
            self.empty_state(focus, "✿", "No tasks yet.", "Use “+ Add task” to create your first one.")
        elif not upcoming:
            self.empty_state(focus, "☺", "All caught up. Enjoy your breathing room!")
        for task in upcoming[:5]:
            self.task_row(focus, task, actions=False)
        if len(upcoming) > 5:
            more = tk.Label(focus, text=f"+ {len(upcoming) - 5} more in My Tasks",
                            bg=WHITE, fg=BLUE_DARK, font=(FONT, 9, "bold"),
                            cursor="hand2")
            more.pack(anchor="w", pady=(8, 0))
            more.bind("<Button-1>", lambda e: self.navigate("My Tasks"))

        side = tk.Frame(lower, bg=BG)
        side.grid(row=0, column=1, sticky="ns")
        remind = self.panel(side, bg=BLUE, padx=20, pady=18)
        remind.pack(fill="x")
        tk.Label(remind, text="A gentle reminder", bg=BLUE, fg=BLUE_DARK,
                 font=(FONT, 11, "bold")).pack(anchor="w")
        tk.Label(remind, text="You don't have to do\neverything at once.\n\n"
                              "Pick one thing,\nthen take it step by step.",
                 bg=BLUE, fg=INK, justify="left", font=(FONT, 10),
                 pady=12).pack(anchor="w")

        todays = [t for t in self.tasks if t.get("due_date") == today.isoformat()]
        tcard = self.panel(side, pady=16)
        tcard.pack(fill="x", pady=(14, 0))
        tk.Label(tcard, text="Due today", bg=WHITE, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w")
        td_done = sum(t["done"] for t in todays)
        tk.Label(tcard, text=f"{td_done}/{len(todays)} done" if todays else "Nothing due",
                 bg=WHITE, fg=INK, font=(FONT, 15, "bold")).pack(anchor="w", pady=(2, 8))
        progress_bar(tcard, td_done, len(todays), GREEN_DARK).pack(fill="x")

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
        for w in self.task_list.winfo_children():
            w.destroy()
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
        start = date.today() - timedelta(days=date.today().weekday()) \
            + timedelta(weeks=self.week_offset)
        end = start + timedelta(days=6)
        self.heading("Weekly Planner",
                     f"{start.strftime('%d %b')} – {end.strftime('%d %b %Y')}")

        nav = tk.Frame(self.content, bg=BG)
        nav.pack(fill="x", pady=(0, 14))
        make_button(nav, "‹  Prev", lambda: self._shift_week(-1), bg=WHITE, fg=INK
                    ).pack(side="left", padx=(0, 6))
        make_button(nav, "This week", lambda: self._shift_week(0), bg=PINK, fg=PINK_DARK
                    ).pack(side="left", padx=(0, 6))
        make_button(nav, "Next  ›", lambda: self._shift_week(1), bg=WHITE, fg=INK
                    ).pack(side="left")

        grid = tk.Frame(self.content, bg=BG)
        grid.pack(fill="both", expand=True)
        for i in range(7):
            day = start + timedelta(days=i)
            grid.columnconfigure(i, weight=1, uniform="day")
            is_today = day == date.today()
            col = tk.Frame(grid, bg=PINK if is_today else WHITE, padx=8, pady=10,
                           highlightbackground=PINK_DARK if is_today else LINE,
                           highlightthickness=1)
            col.grid(row=0, column=i, sticky="nsew", padx=(0, 8 if i < 6 else 0))
            bg = PINK if is_today else WHITE

            head = tk.Frame(col, bg=bg)
            head.pack(fill="x", pady=(0, 8))
            tk.Label(head, text=day.strftime("%a").upper(), bg=bg,
                     fg=PINK_DARK if is_today else MUTED,
                     font=(FONT, 8, "bold")).pack(anchor="w")
            tk.Label(head, text=str(day.day), bg=bg, fg=INK,
                     font=(FONT, 16, "bold")).pack(side="left")
            add = tk.Label(head, text="＋", bg=bg, fg=MUTED, cursor="hand2",
                           font=(FONT, 12, "bold"))
            add.pack(side="right")
            add.bind("<Button-1>", lambda e, d=day: self.add_task(due=d))
            add.bind("<Enter>", lambda e, w=add: w.configure(fg=PINK_DARK))
            add.bind("<Leave>", lambda e, w=add: w.configure(fg=MUTED))

            day_tasks = sort_tasks(
                [t for t in self.tasks if t.get("due_date") == day.isoformat()],
                "Highest priority")
            if not day_tasks:
                tk.Label(col, text="Free day", bg=bg, fg=MUTED,
                         font=(FONT, 8)).pack(anchor="w", pady=6)
            for t in day_tasks:
                pbg, pfg = PRIORITY_STYLE[t["priority"]]
                cbg = GREEN if t["done"] else pbg
                cfg = GREEN_DARK if t["done"] else pfg
                card = tk.Frame(col, bg=cbg, padx=8, pady=6)
                card.pack(fill="x", pady=3)
                top = tk.Frame(card, bg=cbg)
                top.pack(fill="x")
                chk = tk.Label(top, text="✔" if t["done"] else "○", bg=cbg, fg=cfg,
                               cursor="hand2", font=(FONT, 10, "bold"))
                chk.pack(side="left")
                chk.bind("<Button-1>", lambda e, task=t: self.toggle(task))
                tk.Label(top, text=t["priority"].upper(), bg=cbg, fg=cfg,
                         font=(FONT, 7, "bold")).pack(side="right")
                title = tk.Label(card, text=t["title"], bg=cbg, fg=INK, justify="left",
                                 wraplength=80, anchor="w", cursor="hand2",
                                 font=(FONT, 9, "bold overstrike" if t["done"] else "bold"))
                title.pack(fill="x", pady=(2, 0))
                def _fit_wrap(e, lbl=title):
                 new_w = max(75, e.width - 18)
                 if abs(int(lbl.cget("wraplength")) - new_w) > 4:
                     lbl.configure(wraplength=new_w)
                card.bind("<Configure>", _fit_wrap)
                title.bind("<Button-1>", lambda e, task=t: self.edit_task(task))
                tk.Label(card, text=t["subject"], bg=cbg, fg=SUBJECT_FG,
                         font=(FONT, 7, "bold")).pack(anchor="w")

    def _shift_week(self, step):
        self.week_offset = 0 if step == 0 else self.week_offset + step
        self.refresh()

    # ── halaman: Progress ──
    def show_progress(self):
        self.current_page = "Progress"
        self.clear()
        self.heading("Progress", "See how far you've come.")

        total = len(self.tasks)
        done = sum(t["done"] for t in self.tasks)
        pct = round(done / total * 100) if total else 0

        hero = self.panel(self.content, padx=26, pady=22)
        hero.pack(fill="x", pady=(0, 16))
        tk.Label(hero, text=f"{pct}%", bg=WHITE, fg=PINK_DARK,
                 font=(FONT, 36, "bold")).pack(side="left", padx=(0, 22))
        info = tk.Frame(hero, bg=WHITE)
        info.pack(side="left", fill="x", expand=True)
        tk.Label(info, text="Overall completion", bg=WHITE, fg=INK,
                 font=(FONT, 12, "bold")).pack(anchor="w")
        tk.Label(info, text=f"{done} of {total} tasks finished", bg=WHITE, fg=MUTED,
                 font=(FONT, 9)).pack(anchor="w", pady=(2, 10))
        progress_bar(info, done, total, PINK_DARK, height=12).pack(fill="x")

        row = tk.Frame(self.content, bg=BG)
        row.pack(fill="both", expand=True)
        row.columnconfigure(0, weight=3, uniform="p")
        row.columnconfigure(1, weight=2, uniform="p")

        bysub = self.panel(row)
        bysub.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        tk.Label(bysub, text="By subject", bg=WHITE, fg=INK,
                 font=(FONT, 13, "bold")).pack(anchor="w", pady=(0, 12))
        subjects = {}
        for t in self.tasks:
            s = subjects.setdefault(t["subject"], [0, 0])
            s[1] += 1
            s[0] += t["done"]
        if not subjects:
            self.empty_state(bysub, "✿", "Add tasks to see your progress.")
        for name, (d, n) in sorted(subjects.items(), key=lambda kv: kv[0].casefold()):
            line = tk.Frame(bysub, bg=WHITE)
            line.pack(fill="x", pady=6)
            top = tk.Frame(line, bg=WHITE)
            top.pack(fill="x", pady=(0, 5))
            tk.Label(top, text=name, bg=WHITE, fg=INK,
                     font=(FONT, 10, "bold")).pack(side="left")
            tk.Label(top, text=f"{d}/{n}", bg=WHITE, fg=MUTED,
                     font=(FONT, 9)).pack(side="right")
            progress_bar(line, d, n, subject_accent(name)).pack(fill="x")

        start = date.today() - timedelta(days=date.today().weekday())
        week_days = {(start + timedelta(days=i)).isoformat() for i in range(7)}
        week = [t for t in self.tasks if t.get("due_date") in week_days]
        week_done = sum(t["done"] for t in week)
        overdue = sum(is_overdue(t) for t in self.tasks)

        side = tk.Frame(row, bg=BG)
        side.grid(row=0, column=1, sticky="nsew")
        for label, value, bg, accent in [
                ("Due this week", f"{week_done}/{len(week)} done", BLUE, BLUE_DARK),
                ("Overdue", overdue, RED_BG, RED),
                ("Still to do", total - done, AMBER, AMBER_DARK)]:
            self.stat_card(side, label, value, bg, accent).pack(fill="x", pady=(0, 12))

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
            on_edit=self.edit_task, on_toggle=self.toggle, font_name=FONT)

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