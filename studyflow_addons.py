import csv
import json
import calendar
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import date

# Palet warna selaras dengan tema StudyFlow
THEME = {
    "BG": "#FAF8FB",
    "WHITE": "#FFFFFF",
    "INK": "#2B2433",
    "MUTED": "#8A8294",
    "LINE": "#EDE7F1",
    "SIDEBAR": "#F3EDF7",
    "PINK": "#FDE4EE",
    "PINK_DARK": "#D6457F",
    "BLUE": "#E3EEFD",
    "BLUE_DARK": "#3B6FD4",
    "GREEN": "#E2F5EA",
    "GREEN_DARK": "#2E9B5F",
    "AMBER": "#FFF1D6",
    "AMBER_DARK": "#B7791F",
    "ORANGE": "#E8801A",
    "ORANGE_BG": "#FFEBD6",
    "RED": "#E5484D",
    "RED_BG": "#FDE8EA",
    "ROW": "#FCFAFD",
    "SUBJECT_FG": "#6B5B7B",
}


def _shade(hex_color, factor):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * factor))) for v in (r, g, b))


def _btn(parent, text, command, font_name, bg=THEME["INK"], fg=THEME["WHITE"],
         padx=14, pady=7, size=9):
    lbl = tk.Label(parent, text=text, bg=bg, fg=fg, padx=padx, pady=pady,
                   font=(font_name, size, "bold"), cursor="hand2")
    hover = _shade(bg, 0.93)
    lbl.bind("<Enter>", lambda e: lbl.configure(bg=hover))
    lbl.bind("<Leave>", lambda e: lbl.configure(bg=bg))
    lbl.bind("<Button-1>", lambda e: command())
    return lbl


# ───────────────────────── Export, Import, & Clear Completed ─────────────────────────
def export_tasks_csv(tasks, filepath):
    """Ekspor daftar task ke file CSV (UTF-8 BOM agar rapi dibuka di Excel)."""
    fields = ["title", "subject", "description", "due_date", "priority", "status"]
    try:
        with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for t in tasks:
                writer.writerow({
                    "title": t.get("title", ""),
                    "subject": t.get("subject", ""),
                    "description": t.get("description", ""),
                    "due_date": t.get("due_date", ""),
                    "priority": t.get("priority", "Medium"),
                    "status": "Completed" if t.get("done") else "To Do",
                })
        return None
    except OSError as exc:
        return str(exc)


def import_tasks_json(store, filepath, normalize_fn):
    """Impor daftar task dari file JSON dan lewati ID yang sudah ada.
    Mengembalikan (jumlah_ditambahkan, pesan_error)."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError) as exc:
        return 0, f"Gagal membaca file JSON:\n{exc}"

    if not isinstance(raw, list):
        return 0, "Format JSON tidak valid: root harus berupa list tugas."

    existing_ids = {t["id"] for t in store.tasks}
    added = 0
    for item in raw:
        task, _ = normalize_fn(item)
        if task is None or task["id"] in existing_ids:
            continue
        store.tasks.append(task)
        existing_ids.add(task["id"])
        added += 1

    if added == 0:
        return 0, None
    return added, store.save()


def clear_completed_tasks(store):
    """Hapus seluruh task yang berstatus selesai. Mengembalikan (jumlah_dihapus, error)."""
    removed = sum(1 for t in store.tasks if t.get("done"))
    if removed == 0:
        return 0, None
    store.tasks = [t for t in store.tasks if not t.get("done")]
    return removed, store.save()


# ───────────────────────── Mini Calendar Date Picker ─────────────────────────
class DatePickerDialog(tk.Toplevel):
    def __init__(self, master, initial_date, on_pick, font_name="Segoe UI"):
        super().__init__(master)
        self.on_pick = on_pick
        self.font = font_name
        base = initial_date or date.today()
        self.selected = base
        self.year = base.year
        self.month = base.month

        self.title("Pick deadline")
        self.configure(bg=THEME["WHITE"], padx=16, pady=14)
        self.resizable(False, False)
        self.transient(master)

        header = tk.Frame(self, bg=THEME["WHITE"])
        header.pack(fill="x", pady=(0, 10))
        _btn(header, "‹", lambda: self._shift_month(-1), self.font,
             bg=THEME["SIDEBAR"], fg=THEME["INK"], padx=10, pady=4).pack(side="left")
        self.month_lbl = tk.Label(header, text="", bg=THEME["WHITE"], fg=THEME["INK"],
                                  font=(self.font, 11, "bold"))
        self.month_lbl.pack(side="left", expand=True)
        _btn(header, "›", lambda: self._shift_month(1), self.font,
             bg=THEME["SIDEBAR"], fg=THEME["INK"], padx=10, pady=4).pack(side="right")

        self.grid_frame = tk.Frame(self, bg=THEME["WHITE"])
        self.grid_frame.pack()

        footer = tk.Frame(self, bg=THEME["WHITE"])
        footer.pack(fill="x", pady=(10, 0))
        _btn(footer, "Today", self._pick_today, self.font,
             bg=THEME["PINK"], fg=THEME["PINK_DARK"], padx=10, pady=5, size=8).pack(side="left")
        _btn(footer, "Close", self.destroy, self.font,
             bg=THEME["SIDEBAR"], fg=THEME["INK"], padx=10, pady=5, size=8).pack(side="right")

        self._render_days()
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
        y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass

    def _shift_month(self, delta):
        self.month += delta
        if self.month < 1:
            self.month = 12
            self.year -= 1
        elif self.month > 12:
            self.month = 1
            self.year += 1
        self._render_days()

    def _pick_today(self):
        self.on_pick(date.today().isoformat())
        self.destroy()

    def _choose(self, day_num):
        picked = date(self.year, self.month, day_num)
        self.on_pick(picked.isoformat())
        self.destroy()

    def _render_days(self):
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self.month_lbl.configure(text=f"{calendar.month_name[self.month]} {self.year}")

        for col, name in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
            tk.Label(self.grid_frame, text=name, bg=THEME["WHITE"], fg=THEME["MUTED"],
                     width=4, font=(self.font, 8, "bold")).grid(row=0, column=col, pady=(0, 4))

        today = date.today()
        weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(self.year, self.month)
        for r, week in enumerate(weeks, start=1):
            for c, d in enumerate(week):
                if d == 0:
                    tk.Label(self.grid_frame, text="", bg=THEME["WHITE"], width=4).grid(row=r, column=c)
                    continue
                cur = date(self.year, self.month, d)
                if cur == self.selected:
                    bg, fg = THEME["PINK_DARK"], THEME["WHITE"]
                elif cur == today:
                    bg, fg = THEME["PINK"], THEME["PINK_DARK"]
                else:
                    bg, fg = THEME["ROW"], THEME["INK"]
                lbl = tk.Label(self.grid_frame, text=str(d), bg=bg, fg=fg, width=4, pady=5,
                               font=(self.font, 9, "bold"), cursor="hand2")
                lbl.grid(row=r, column=c, padx=2, pady=2)
                lbl.bind("<Button-1>", lambda e, day_num=d: self._choose(day_num))


# ───────────────────────── Popup Detail Task ─────────────────────────
class TaskDetailDialog(tk.Toplevel):
    def __init__(self, master, task, due_text, due_color, priority_style,
                 on_edit, on_toggle, font_name="Segoe UI"):
        super().__init__(master)
        self.title("Task details")
        self.configure(bg=THEME["WHITE"], padx=26, pady=22)
        self.resizable(False, False)
        self.transient(master)

        tk.Label(self, text=task["title"], bg=THEME["WHITE"], fg=THEME["INK"],
                 wraplength=400, justify="left",
                 font=(font_name, 14, "bold")).pack(anchor="w")

        chips = tk.Frame(self, bg=THEME["WHITE"])
        chips.pack(anchor="w", pady=(8, 12))
        tk.Label(chips, text=task["subject"], bg=THEME["SIDEBAR"], fg=THEME["SUBJECT_FG"],
                 padx=8, pady=3, font=(font_name, 8, "bold")).pack(side="left", padx=(0, 6))
        pbg, pfg = priority_style[task["priority"]]
        tk.Label(chips, text=task["priority"], bg=pbg, fg=pfg,
                 padx=8, pady=3, font=(font_name, 8, "bold")).pack(side="left", padx=(0, 6))
        status_bg = THEME["GREEN"] if task["done"] else THEME["BLUE"]
        status_fg = THEME["GREEN_DARK"] if task["done"] else THEME["BLUE_DARK"]
        tk.Label(chips, text="Completed" if task["done"] else "To Do",
                 bg=status_bg, fg=status_fg, padx=8, pady=3,
                 font=(font_name, 8, "bold")).pack(side="left")

        tk.Label(self, text=f"Deadline: {task.get('due_date') or '-'}  ({due_text})",
                 bg=THEME["WHITE"], fg=due_color,
                 font=(font_name, 9, "bold")).pack(anchor="w", pady=(0, 12))

        tk.Label(self, text="DESCRIPTION", bg=THEME["WHITE"], fg=THEME["MUTED"],
                 font=(font_name, 8, "bold")).pack(anchor="w", pady=(0, 4))
        desc_box = tk.Text(self, height=6, width=48, wrap="word", font=(font_name, 10),
                           relief="flat", bg=THEME["ROW"], fg=THEME["INK"],
                           highlightthickness=1, highlightbackground=THEME["LINE"],
                           padx=10, pady=8)
        desc_box.pack(fill="x", pady=(0, 16))
        desc_text = task.get("description", "").strip() or "No description added."
        desc_box.insert("1.0", desc_text)
        desc_box.configure(state="disabled")

        btns = tk.Frame(self, bg=THEME["WHITE"])
        btns.pack(fill="x")
        toggle_label = "Mark as To Do" if task["done"] else "Mark Completed"
        _btn(btns, toggle_label, lambda: (self.destroy(), on_toggle(task)),
             font_name, bg=THEME["GREEN_DARK"], fg=THEME["WHITE"]).pack(side="left")
        _btn(btns, "Close", self.destroy, font_name,
             bg=THEME["SIDEBAR"], fg=THEME["INK"]).pack(side="right")
        _btn(btns, "Edit", lambda: (self.destroy(), on_edit(task)),
             font_name, bg=THEME["PINK_DARK"], fg=THEME["WHITE"]).pack(side="right", padx=(0, 8))

        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
        y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass


# ───────────────────────── Pomodoro Focus Timer ─────────────────────────
class PomodoroController:
    MODES = (
        ("Focus", 25 * 60, THEME["PINK_DARK"]),
        ("Short Break", 5 * 60, THEME["GREEN_DARK"]),
        ("Long Break", 15 * 60, THEME["BLUE_DARK"]),
    )

    def __init__(self, app, font_name="Segoe UI"):
        self.app = app
        self.font = font_name
        self.mode_index = 0
        self.total_seconds = self.MODES[0][1]
        self.remaining = self.total_seconds
        self.running = False
        self.sessions = 0
        self.job = None
        self.selected_task_id = None

        self._time_lbl = None
        self._state_lbl = None
        self._start_btn = None
        self._bar_canvas = None
        self._sessions_lbl = None
        self._task_choices = []
        self._task_var = tk.StringVar()

    def _format_time(self, secs):
        m, s = divmod(max(0, secs), 60)
        return f"{m:02d}:{s:02d}"

    def set_mode(self, index):
        self.pause()
        self.mode_index = index
        self.total_seconds = self.MODES[index][1]
        self.remaining = self.total_seconds
        if self.app.current_page == "Focus Timer":
            self.app.refresh()

    def toggle_start(self):
        if self.running:
            self.pause()
        else:
            self.start()

    def start(self):
        if self.running:
            return
        if self.remaining <= 0:
            self.remaining = self.total_seconds
        self.running = True
        self._sync_widgets()
        self._schedule()

    def pause(self):
        self.running = False
        if self.job is not None:
            try:
                self.app.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        self._sync_widgets()

    def reset(self):
        self.pause()
        self.remaining = self.total_seconds
        self._sync_widgets()

    def _schedule(self):
        self.job = self.app.after(1000, self._tick)

    def _tick(self):
        if not self.running:
            return
        self.remaining -= 1
        self._sync_widgets()
        if self.remaining <= 0:
            self.pause()
            mode_name = self.MODES[self.mode_index][0]
            if self.mode_index == 0:
                self.sessions += 1
            try:
                self.app.bell()
            except tk.TclError:
                pass
            self._sync_widgets()
            msg = ("Sesi fokus selesai! Saatnya istirahat sebentar."
                   if self.mode_index == 0
                   else f"{mode_name} selesai! Siap lanjut belajar lagi?")
            messagebox.showinfo("Focus Timer", msg, parent=self.app)
            return
        self._schedule()

    def _draw_bar(self, _event=None):
        if not self._bar_canvas or not self._bar_canvas.winfo_exists():
            return
        cv = self._bar_canvas
        cv.delete("all")
        w = cv.winfo_width()
        h = 12
        r = h / 2
        if w <= h:
            return
        pct = (self.total_seconds - self.remaining) / self.total_seconds if self.total_seconds else 0
        color = self.MODES[self.mode_index][2]
        cv.create_line(r, r, w - r, r, width=h, fill=THEME["LINE"], capstyle="round")
        if pct > 0:
            x2 = max(r + 0.1, r + (w - 2 * r) * min(1.0, pct))
            cv.create_line(r, r, x2, r, width=h, fill=color, capstyle="round")

    def _sync_widgets(self):
        if self.app.current_page != "Focus Timer":
            return
        try:
            if self._time_lbl and self._time_lbl.winfo_exists():
                self._time_lbl.configure(text=self._format_time(self.remaining))
            if self._state_lbl and self._state_lbl.winfo_exists():
                mode_name = self.MODES[self.mode_index][0]
                status = "Running..." if self.running else "Paused"
                self._state_lbl.configure(text=f"{mode_name}  ·  {status}")
            if self._start_btn and self._start_btn.winfo_exists():
                self._start_btn.configure(text="Pause" if self.running else "Start")
            if self._sessions_lbl and self._sessions_lbl.winfo_exists():
                self._sessions_lbl.configure(text=str(self.sessions))
            self._draw_bar()
        except tk.TclError:
            pass

    def _on_pick_task(self, event):
        idx = event.widget.current()
        if 0 <= idx < len(self._task_choices):
            self.selected_task_id = self._task_choices[idx][1]

    def _complete_selected_task(self):
        if not self.selected_task_id:
            return
        task = self.app.store.find(self.selected_task_id)
        if task and not task["done"]:
            self.selected_task_id = None
            self.app.toggle(task)

    def render(self):
        self.app.heading("Focus Timer",
                         "Gunakan teknik Pomodoro 25/5 untuk menyelesaikan tugas satu per satu.")

        mode_name, _, accent = self.MODES[self.mode_index]
        card = self.app.panel(self.app.content, padx=28, pady=24)
        card.pack(fill="x", pady=(0, 16))

        tabs = tk.Frame(card, bg=THEME["WHITE"])
        tabs.pack(pady=(0, 16))
        for idx, (label, _secs, col) in enumerate(self.MODES):
            active = idx == self.mode_index
            _btn(tabs, label, lambda i=idx: self.set_mode(i), self.font,
                 bg=col if active else THEME["SIDEBAR"],
                 fg=THEME["WHITE"] if active else THEME["INK"],
                 padx=16, pady=7).pack(side="left", padx=4)

        self._state_lbl = tk.Label(card, text="", bg=THEME["WHITE"], fg=THEME["MUTED"],
                                   font=(self.font, 10, "bold"))
        self._state_lbl.pack()

        self._time_lbl = tk.Label(card, text=self._format_time(self.remaining),
                                  bg=THEME["WHITE"], fg=accent,
                                  font=(self.font, 54, "bold"))
        self._time_lbl.pack(pady=(6, 12))

        self._bar_canvas = tk.Canvas(card, height=12, bg=THEME["WHITE"],
                                     highlightthickness=0, bd=0)
        self._bar_canvas.pack(fill="x", padx=40, pady=(0, 18))
        self._bar_canvas.bind("<Configure>", self._draw_bar)

        controls = tk.Frame(card, bg=THEME["WHITE"])
        controls.pack()
        self._start_btn = _btn(controls, "Pause" if self.running else "Start",
                               self.toggle_start, self.font, bg=accent,
                               fg=THEME["WHITE"], padx=26, pady=10, size=10)
        self._start_btn.pack(side="left", padx=6)
        _btn(controls, "Reset", self.reset, self.font,
             bg=THEME["SIDEBAR"], fg=THEME["INK"], padx=20, pady=10, size=10
             ).pack(side="left", padx=6)

        lower = tk.Frame(self.app.content, bg=THEME["BG"])
        lower.pack(fill="x")
        lower.columnconfigure(0, weight=3)
        lower.columnconfigure(1, weight=1)

        task_panel = self.app.panel(lower)
        task_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        tk.Label(task_panel, text="Working on", bg=THEME["WHITE"], fg=THEME["INK"],
                 font=(self.font, 12, "bold")).pack(anchor="w", pady=(0, 8))

        pending = [t for t in self.app.tasks if not t["done"]]
        self._task_choices = [(f"{t['title']} ({t['subject']})", t["id"]) for t in pending]

        if not self._task_choices:
            tk.Label(task_panel, text="Semua tugas sudah selesai atau belum ada tugas aktif.",
                     bg=THEME["WHITE"], fg=THEME["MUTED"], font=(self.font, 9)).pack(anchor="w")
        else:
            labels = [lbl for lbl, _ in self._task_choices]
            selected_idx = 0
            for i, (_lbl, tid) in enumerate(self._task_choices):
                if tid == self.selected_task_id:
                    selected_idx = i
                    break
            self.selected_task_id = self._task_choices[selected_idx][1]
            self._task_var.set(labels[selected_idx])

            row = tk.Frame(task_panel, bg=THEME["WHITE"])
            row.pack(fill="x")
            cb = ttk.Combobox(row, textvariable=self._task_var, values=labels,
                              state="readonly", font=(self.font, 10))
            cb.pack(side="left", fill="x", expand=True, ipady=3, padx=(0, 10))
            cb.bind("<<ComboboxSelected>>", self._on_pick_task)
            _btn(row, "✔ Mark done", self._complete_selected_task, self.font,
                 bg=THEME["GREEN_DARK"], fg=THEME["WHITE"], padx=14, pady=6).pack(side="right")

        stat = self.app.panel(lower, bg=THEME["PINK"])
        stat.grid(row=0, column=1, sticky="nsew")
        tk.Label(stat, text="SESSIONS COMPLETED", bg=THEME["PINK"], fg=THEME["MUTED"],
                 font=(self.font, 8, "bold")).pack(anchor="w")
        self._sessions_lbl = tk.Label(stat, text=str(self.sessions), bg=THEME["PINK"],
                                      fg=THEME["PINK_DARK"], font=(self.font, 28, "bold"))
        self._sessions_lbl.pack(anchor="w", pady=(6, 0))

        self._sync_widgets()