import sys
import json
import tkinter as tk
from tkinter import ttk, messagebox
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
ROW = "#FCFAFD"

if sys.platform == "win32":
    FONT = "Segoe UI"
elif sys.platform == "darwin":
    FONT = "Helvetica Neue"
else:
    FONT = "DejaVu Sans"

CHIP_COLORS = [(PINK, PINK_DARK), (BLUE, BLUE_DARK),
               (GREEN, GREEN_DARK), (AMBER, AMBER_DARK)]
DEFAULT_SUBJECTS = ["General", "Mathematics", "Programming", "Digital Systems"]

DATA_FILE = "studyflow_tasks.json"


# ───────────────────────── Data ─────────────────────────
def read_tasks():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return [{"title": str(t.get("title", "Untitled")),
                 "subject": str(t.get("subject", "General")),
                 "due": t.get("due", date.today().isoformat()),
                 "done": bool(t.get("done", False))} for t in raw]
    except (OSError, json.JSONDecodeError, AttributeError):
        return [
            {"title": "Review calculus limits", "subject": "Mathematics",
             "due": date.today().isoformat(), "done": False},
            {"title": "Work on DDP project", "subject": "Programming",
             "due": (date.today() + timedelta(days=2)).isoformat(), "done": False},
            {"title": "Read lecture notes", "subject": "General",
             "due": (date.today() + timedelta(days=3)).isoformat(), "done": True},
        ]


tasks = read_tasks()


def parse_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def is_overdue(task):
    d = parse_date(task.get("due"))
    return (not task["done"]) and d is not None and d < date.today()


def due_label(task):
    """Teks tanggal yang ramah + warnanya."""
    d = parse_date(task.get("due"))
    if d is None:
        return "No date", MUTED
    if task["done"]:
        return d.strftime("%a, %d %b"), MUTED
    diff = (d - date.today()).days
    if diff < 0:
        return f"Overdue · {-diff}d", PINK_DARK
    if diff == 0:
        return "Today", AMBER_DARK
    if diff == 1:
        return "Tomorrow", BLUE_DARK
    return d.strftime("%a, %d %b"), MUTED


def chip_colors(subject):
    return CHIP_COLORS[sum(ord(c) for c in subject) % len(CHIP_COLORS)]


def shade(hex_color, factor):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * factor))) for v in (r, g, b))


def subjects_in_use():
    return sorted(set(DEFAULT_SUBJECTS) | {t["subject"] for t in tasks})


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
    def __init__(self, master, task=None, due=None, on_save=None):
        super().__init__(master)
        self.task = task
        self.on_save = on_save
        self.title("Edit task" if task else "New task")
        self.configure(bg=WHITE, padx=28, pady=24)
        self.resizable(False, False)
        self.transient(master)

        tk.Label(self, text="Edit task" if task else "Add a new task", bg=WHITE,
                 fg=INK, font=(FONT, 15, "bold")).grid(row=0, column=0, columnspan=2,
                                                       sticky="w")
        tk.Label(self, text="Small steps count. Keep it short and clear.", bg=WHITE,
                 fg=MUTED, font=(FONT, 9)).grid(row=1, column=0, columnspan=2,
                                                sticky="w", pady=(2, 16))

        self.title_var = tk.StringVar(value=task["title"] if task else "")
        self.subject_var = tk.StringVar(value=task["subject"] if task else "General")
        default_due = (task["due"] if task else (due or date.today()).isoformat()
                       if isinstance(due, date) else date.today().isoformat())
        self.due_var = tk.StringVar(value=default_due)

        self._label("Title", 2)
        self.title_entry = self._entry(self.title_var, 3)
        self._label("Subject", 4)
        combo = ttk.Combobox(self, textvariable=self.subject_var,
                             values=subjects_in_use(), font=(FONT, 10), width=30)
        combo.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(0, 12), ipady=4)
        self._label("Due date (YYYY-MM-DD)", 6)
        self._entry(self.due_var, 7)

        quick = tk.Frame(self, bg=WHITE)
        quick.grid(row=8, column=0, columnspan=2, sticky="w", pady=(0, 18))
        for text, days in [("Today", 0), ("Tomorrow", 1), ("Next week", 7)]:
            make_button(quick, text, lambda d=days: self.due_var.set(
                (date.today() + timedelta(days=d)).isoformat()),
                bg=SIDEBAR, fg=INK, padx=10, pady=5, size=8).pack(side="left", padx=(0, 6))

        btns = tk.Frame(self, bg=WHITE)
        btns.grid(row=9, column=0, columnspan=2, sticky="e")
        make_button(btns, "Cancel", self.destroy, bg=SIDEBAR, fg=INK).pack(
            side="left", padx=(0, 8))
        make_button(btns, "Save task", self.submit, bg=PINK_DARK).pack(side="left")

        self.bind("<Return>", lambda e: self.submit())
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

    def _label(self, text, row):
        tk.Label(self, text=text, bg=WHITE, fg=MUTED,
                 font=(FONT, 8, "bold")).grid(row=row, column=0, columnspan=2,
                                              sticky="w", pady=(0, 4))

    def _entry(self, var, row):
        e = tk.Entry(self, textvariable=var, font=(FONT, 10), relief="flat",
                     bg=ROW, fg=INK, insertbackground=INK, width=34,
                     highlightthickness=1, highlightbackground=LINE,
                     highlightcolor=PINK_DARK)
        e.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 12), ipady=7)
        return e

    def submit(self):
        title = self.title_var.get().strip()
        subject = self.subject_var.get().strip() or "General"
        due = self.due_var.get().strip()
        if not title:
            messagebox.showwarning("Missing title", "Please give the task a title.",
                                   parent=self)
            return
        if parse_date(due) is None:
            messagebox.showwarning("Invalid date",
                                   "Use the format YYYY-MM-DD, e.g. 2026-12-31.",
                                   parent=self)
            return
        data = {"title": title, "subject": subject, "due": due}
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
        self.filter = "All"
        self.week_offset = 0
        self.search_var = tk.StringVar()
        self._styles()
        self._layout()
        self.show_dashboard()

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
                        bordercolor=LINE, arrowcolor=MUTED, padding=4)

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
                           ("Weekly Planner", "▤"), ("Progress", "◔")]:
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
        y = self.scroll.canvas.yview()[0]
        self._render()
        self.update_idletasks()
        self.scroll.canvas.yview_moveto(y)

    def _render(self):
        {"Dashboard": self.show_dashboard, "My Tasks": self.show_tasks,
         "Weekly Planner": self.show_planner, "Progress": self.show_progress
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
        total = len(tasks)
        done = sum(t["done"] for t in tasks)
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

    def empty_state(self, parent, icon, text, bg=WHITE):
        box = tk.Frame(parent, bg=bg)
        box.pack(fill="x", pady=26)
        tk.Label(box, text=icon, bg=bg, fg=LINE, font=(FONT, 30)).pack()
        tk.Label(box, text=text, bg=bg, fg=MUTED, font=(FONT, 10)).pack(pady=(6, 0))

    def task_row(self, parent, task, bg=ROW, actions=True):
        row = tk.Frame(parent, bg=bg, padx=12, pady=10)
        row.pack(fill="x", pady=3)
        done = task["done"]

        check = tk.Label(row, text="✔" if done else "○", bg=bg, cursor="hand2",
                         fg=GREEN_DARK if done else PINK_DARK, font=(FONT, 15, "bold"))
        check.pack(side="left")
        check.bind("<Button-1>", lambda e: self.toggle(task))

        tk.Label(row, text=task["title"], bg=bg, fg=MUTED if done else INK,
                 font=(FONT, 10, "bold overstrike" if done else "bold")
                 ).pack(side="left", padx=(10, 8))

        cbg, cfg = chip_colors(task["subject"])
        tk.Label(row, text=task["subject"], bg=cbg, fg=cfg, padx=8, pady=2,
                 font=(FONT, 8, "bold")).pack(side="left")

        if actions:
            dele = tk.Label(row, text="✕", bg=bg, fg=MUTED, cursor="hand2",
                            font=(FONT, 10))
            dele.pack(side="right", padx=(8, 0))
            dele.bind("<Button-1>", lambda e: self.delete_task(task))
            dele.bind("<Enter>", lambda e: dele.configure(fg=PINK_DARK))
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
        return row

    # ── aksi data ──
    def save(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(tasks, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            messagebox.showerror("Could not save", str(exc))

    def toggle(self, task):
        task["done"] = not task["done"]
        self.save()
        self.refresh()

    def add_task(self, due=None):
        TaskDialog(self, due=due, on_save=self._store_task)

    def edit_task(self, task):
        TaskDialog(self, task=task, on_save=self._store_task)

    def _store_task(self, task, data):
        if task is None:
            tasks.append({**data, "done": False})
        else:
            task.update(data)
        self.save()
        self.refresh()

    def delete_task(self, task):
        if messagebox.askyesno("Delete task", f'Delete "{task["title"]}"?'):
            tasks.remove(task)
            self.save()
            self.refresh()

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

        total = len(tasks)
        done = sum(t["done"] for t in tasks)
        overdue = sum(is_overdue(t) for t in tasks)
        stats = tk.Frame(self.content, bg=BG)
        stats.pack(fill="x", pady=(0, 20))
        cards = [("All tasks", total, WHITE, INK), ("Completed", done, GREEN, GREEN_DARK),
                 ("To do", total - done, BLUE, BLUE_DARK),
                 ("Overdue", overdue, PINK, PINK_DARK)]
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

        upcoming = sorted([t for t in tasks if not t["done"]],
                          key=lambda t: t.get("due", "9999-99-99"))
        if not upcoming:
            self.empty_state(focus, "☺", "All caught up. Enjoy your breathing room!")
        for task in upcoming[:5]:
            self.task_row(focus, task, actions=False)
        if len(upcoming) > 5:
            tk.Label(focus, text=f"+ {len(upcoming) - 5} more in My Tasks", bg=WHITE,
                     fg=MUTED, font=(FONT, 9), cursor="hand2").pack(anchor="w", pady=(8, 0))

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

        todays = [t for t in tasks if t.get("due") == today.isoformat()]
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

        bar = tk.Frame(self.content, bg=BG)
        bar.pack(fill="x", pady=(0, 14))
        self.chip_buttons = {}
        for name in ["All", "To do", "Done", "Overdue"]:
            lbl = tk.Label(bar, text=name, padx=14, pady=6, cursor="hand2",
                           font=(FONT, 9, "bold"))
            lbl.pack(side="left", padx=(0, 6))
            lbl.bind("<Button-1>", lambda e, n=name: self.set_filter(n))
            self.chip_buttons[name] = lbl
        self._style_chips()

        search = tk.Entry(bar, textvariable=self.search_var, font=(FONT, 10),
                          relief="flat", bg=WHITE, fg=INK, insertbackground=INK,
                          width=26, highlightthickness=1, highlightbackground=LINE,
                          highlightcolor=PINK_DARK)
        search.pack(side="right", ipady=6)
        tk.Label(bar, text="🔍", bg=BG, fg=MUTED, font=(FONT, 10)).pack(side="right",
                                                                       padx=(0, 6))
        self.search_var.trace_add("write", lambda *a: self._render_task_list())

        self.task_list = self.panel(self.content)
        self.task_list.pack(fill="x")
        self._render_task_list()

    def set_filter(self, name):
        self.filter = name
        self._style_chips()
        self._render_task_list()

    def _style_chips(self):
        for name, lbl in self.chip_buttons.items():
            active = name == self.filter
            lbl.configure(bg=PINK_DARK if active else WHITE,
                          fg=WHITE if active else MUTED)

    def _render_task_list(self):
        if self.current_page != "My Tasks" or not self.task_list.winfo_exists():
            return
        for w in self.task_list.winfo_children():
            w.destroy()
        q = self.search_var.get().strip().lower()
        items = tasks
        if self.filter == "To do":
            items = [t for t in items if not t["done"]]
        elif self.filter == "Done":
            items = [t for t in items if t["done"]]
        elif self.filter == "Overdue":
            items = [t for t in items if is_overdue(t)]
        if q:
            items = [t for t in items if q in t["title"].lower()
                     or q in t["subject"].lower()]
        items = sorted(items, key=lambda t: (t["done"], t.get("due", "9999-99-99")))
        if not items:
            self.empty_state(self.task_list, "✿",
                             "No tasks here. Add one to get started!")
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

            day_tasks = [t for t in tasks if t.get("due") == day.isoformat()]
            if not day_tasks:
                tk.Label(col, text="Free day", bg=bg, fg=MUTED,
                         font=(FONT, 8)).pack(anchor="w", pady=6)
            for t in day_tasks:
                cbg, cfg = chip_colors(t["subject"])
                card = tk.Frame(col, bg=cbg, padx=8, pady=6)
                card.pack(fill="x", pady=3)
                top = tk.Frame(card, bg=cbg)
                top.pack(fill="x")
                chk = tk.Label(top, text="✔" if t["done"] else "○", bg=cbg, fg=cfg,
                               cursor="hand2", font=(FONT, 10, "bold"))
                chk.pack(side="left")
                chk.bind("<Button-1>", lambda e, task=t: self.toggle(task))
                title = tk.Label(card, text=t["title"], bg=cbg, fg=INK, justify="left",
                                 wraplength=80, anchor="w", cursor="hand2",
                                 font=(FONT, 9, "bold overstrike" if t["done"] else "bold"))
                title.pack(fill="x", pady=(2, 0))
                title.bind("<Button-1>", lambda e, task=t: self.edit_task(task))
                tk.Label(card, text=t["subject"], bg=cbg, fg=cfg,
                         font=(FONT, 7, "bold")).pack(anchor="w")

    def _shift_week(self, step):
        self.week_offset = 0 if step == 0 else self.week_offset + step
        self.refresh()

    # ── halaman: Progress ──
    def show_progress(self):
        self.current_page = "Progress"
        self.clear()
        self.heading("Progress", "See how far you've come.")

        total = len(tasks)
        done = sum(t["done"] for t in tasks)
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
        for t in tasks:
            s = subjects.setdefault(t["subject"], [0, 0])
            s[1] += 1
            s[0] += t["done"]
        if not subjects:
            self.empty_state(bysub, "✿", "Add tasks to see your progress.")
        for name, (d, n) in sorted(subjects.items()):
            _, fg = chip_colors(name)
            line = tk.Frame(bysub, bg=WHITE)
            line.pack(fill="x", pady=6)
            top = tk.Frame(line, bg=WHITE)
            top.pack(fill="x", pady=(0, 5))
            tk.Label(top, text=name, bg=WHITE, fg=INK,
                     font=(FONT, 10, "bold")).pack(side="left")
            tk.Label(top, text=f"{d}/{n}", bg=WHITE, fg=MUTED,
                     font=(FONT, 9)).pack(side="right")
            progress_bar(line, d, n, fg).pack(fill="x")

        start = date.today() - timedelta(days=date.today().weekday())
        week_days = {(start + timedelta(days=i)).isoformat() for i in range(7)}
        week = [t for t in tasks if t.get("due") in week_days]
        week_done = sum(t["done"] for t in week)
        overdue = sum(is_overdue(t) for t in tasks)

        side = tk.Frame(row, bg=BG)
        side.grid(row=0, column=1, sticky="nsew")
        for label, value, bg, accent in [
                ("Due this week", f"{week_done}/{len(week)} done", BLUE, BLUE_DARK),
                ("Overdue", overdue, PINK, PINK_DARK),
                ("Still to do", total - done, AMBER, AMBER_DARK)]:
            self.stat_card(side, label, value, bg, accent).pack(fill="x", pady=(0, 12))


if __name__ == "__main__":
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    StudyFlow().mainloop()
