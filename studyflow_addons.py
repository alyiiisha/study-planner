import csv
import math
import json
import calendar
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import date, timedelta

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

SUBJECT_SORT_OPTIONS = (
    "Highest Completion Rate",
    "Lowest Completion Rate",
    "Most Tasks",
    "Most Pending Tasks",
)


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
    """Ekspor daftar task ke file CSV termasuk jadwal & completion_date."""
    fields = [
        "title", "subject", "description", "due_date",
        "scheduled_date", "start_time", "end_time",
        "completion_date", "priority", "status",
    ]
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
                    "scheduled_date": t.get("scheduled_date") or "",
                    "start_time": t.get("start_time") or "",
                    "end_time": t.get("end_time") or "",
                    "completion_date": t.get("completion_date") or "",
                    "priority": t.get("priority", "Medium"),
                    "status": "Completed" if t.get("done") else "To Do",
                })
        return None
    except OSError as exc:
        return str(exc)


def import_tasks_json(store, filepath, normalize_fn):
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

        self.title("Pick date")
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
                 on_edit, on_toggle, schedule_text="Unscheduled", font_name="Segoe UI"):
        super().__init__(master)
        self.title("Task details")
        self.configure(bg=THEME["WHITE"], padx=26, pady=22)
        self.resizable(False, False)
        self.transient(master)

        tk.Label(self, text=task["title"], bg=THEME["WHITE"], fg=THEME["INK"],
                 wraplength=420, justify="left",
                 font=(font_name, 14, "bold")).pack(anchor="w")

        chips = tk.Frame(self, bg=THEME["WHITE"])
        chips.pack(anchor="w", pady=(8, 10))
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

        tk.Label(self, text=f"Due Date (Deadline): {task.get('due_date') or '-'}  ({due_text})",
                 bg=THEME["WHITE"], fg=due_color,
                 font=(font_name, 9, "bold")).pack(anchor="w", pady=(0, 4))
        tk.Label(self, text=f"Study Schedule: {schedule_text}",
                 bg=THEME["WHITE"], fg=THEME["BLUE_DARK"],
                 font=(font_name, 9, "bold")).pack(anchor="w", pady=(0, 12))

        tk.Label(self, text="DESCRIPTION", bg=THEME["WHITE"], fg=THEME["MUTED"],
                 font=(font_name, 8, "bold")).pack(anchor="w", pady=(0, 4))
        desc_box = tk.Text(self, height=5, width=48, wrap="word", font=(font_name, 10),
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


# ───────────────────────── Phase 3: Daily Planner Timeline Dialog ─────────────────────────
class DailyPlannerDialog(tk.Toplevel):
    """Tampilan timeline harian dengan Add, Edit, Delete Schedule, dan View Task Details."""

    def __init__(self, master, day, tasks, max_daily_hours, priority_style,
                 duration_fn, format_dur_fn, on_add_schedule, on_edit_task,
                 on_delete_schedule, on_view_task, on_toggle_task, font_name="Segoe UI"):
        super().__init__(master)
        self.day = day
        self.tasks = list(tasks)
        self.max_daily_hours = max_daily_hours
        self.priority_style = priority_style
        self.duration_fn = duration_fn
        self.format_dur_fn = format_dur_fn
        self.on_add_schedule = on_add_schedule
        self.on_edit_task = on_edit_task
        self.on_delete_schedule = on_delete_schedule
        self.on_view_task = on_view_task
        self.on_toggle_task = on_toggle_task
        self.font = font_name

        self.title(f"Daily Planner — {day.strftime('%d %b %Y')}")
        self.configure(bg=THEME["WHITE"], padx=22, pady=18)
        self.geometry("680x560")
        self.transient(master)

        top = tk.Frame(self, bg=THEME["WHITE"])
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text=f"Daily Planner · {day.strftime('%A, %d %B %Y')}",
                 bg=THEME["WHITE"], fg=THEME["INK"],
                 font=(self.font, 14, "bold")).pack(side="left")
        _btn(top, "+ Add Schedule", self._trigger_add, self.font,
             bg=THEME["PINK_DARK"], fg=THEME["WHITE"], padx=12, pady=6, size=8).pack(side="right")

        iso = day.isoformat()
        scheduled = [t for t in self.tasks if t.get("scheduled_date") == iso]
        scheduled.sort(key=lambda t: (t.get("start_time") or "99:99", t.get("title", "").casefold()))
        total_hrs = sum(self.duration_fn(t) for t in scheduled)

        summary_bar = tk.Frame(self, bg=THEME["ROW"], padx=12, pady=8,
                               highlightbackground=THEME["LINE"], highlightthickness=1)
        summary_bar.pack(fill="x", pady=(0, 10))
        is_free = len(scheduled) == 0
        status_txt = "Free day" if is_free else f"{len(scheduled)} scheduled · {self.format_dur_fn(total_hrs)}"
        tk.Label(summary_bar, text=status_txt, bg=THEME["ROW"],
                 fg=THEME["MUTED"] if is_free else THEME["BLUE_DARK"],
                 font=(self.font, 9, "bold")).pack(side="left")
        if total_hrs > self.max_daily_hours:
            tk.Label(summary_bar,
                     text=f"⚠ Exceeds daily cap ({self.format_dur_fn(self.max_daily_hours)})",
                     bg=THEME["ROW"], fg=THEME["AMBER_DARK"],
                     font=(self.font, 8, "bold")).pack(side="right")

        # Timeline scrollable list
        canvas = tk.Canvas(self, bg=THEME["WHITE"], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=THEME["WHITE"])
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))

        if not scheduled:
            tk.Label(inner, text="No study blocks scheduled for this day.",
                     bg=THEME["WHITE"], fg=THEME["MUTED"],
                     font=(self.font, 10)).pack(pady=30)
        else:
            for t in scheduled:
                pbg, pfg = self.priority_style[t["priority"]]
                dur_str = self.format_dur_fn(self.duration_fn(t))
                card = tk.Frame(inner, bg=THEME["ROW"], padx=12, pady=10,
                                highlightbackground=THEME["LINE"], highlightthickness=1)
                card.pack(fill="x", pady=4)

                hdr = tk.Frame(card, bg=THEME["ROW"])
                hdr.pack(fill="x")
                time_range = f"{t.get('start_time') or '--:--'} – {t.get('end_time') or '--:--'}"
                tk.Label(hdr, text=f"{time_range}  ({dur_str})", bg=THEME["ROW"],
                         fg=THEME["BLUE_DARK"], font=(self.font, 9, "bold")).pack(side="left")
                comp_txt = "Completed" if t["done"] else "Pending"
                comp_bg = THEME["GREEN"] if t["done"] else THEME["AMBER"]
                comp_fg = THEME["GREEN_DARK"] if t["done"] else THEME["AMBER_DARK"]
                tk.Label(hdr, text=comp_txt, bg=comp_bg, fg=comp_fg, padx=7, pady=2,
                         font=(self.font, 8, "bold")).pack(side="right")

                mid = tk.Frame(card, bg=THEME["ROW"])
                mid.pack(fill="x", pady=(4, 6))
                tk.Label(mid, text=t["title"], bg=THEME["ROW"], fg=THEME["INK"],
                         font=(self.font, 10, "bold overstrike" if t["done"] else "bold")
                         ).pack(side="left", padx=(0, 8))
                tk.Label(mid, text=t["subject"], bg=THEME["SIDEBAR"], fg=THEME["SUBJECT_FG"],
                         padx=7, pady=2, font=(self.font, 8, "bold")).pack(side="left", padx=(0, 4))
                tk.Label(mid, text=t["priority"], bg=pbg, fg=pfg,
                         padx=7, pady=2, font=(self.font, 8, "bold")).pack(side="left")

                acts = tk.Frame(card, bg=THEME["ROW"])
                acts.pack(fill="x")
                _btn(acts, "Details", lambda tk_obj=t: self._run_and_close(self.on_view_task, tk_obj),
                     self.font, bg=THEME["BLUE"], fg=THEME["BLUE_DARK"], padx=9, pady=3, size=8
                     ).pack(side="left", padx=(0, 6))
                _btn(acts, "Edit", lambda tk_obj=t: self._run_and_close(self.on_edit_task, tk_obj),
                     self.font, bg=THEME["SIDEBAR"], fg=THEME["INK"], padx=9, pady=3, size=8
                     ).pack(side="left", padx=(0, 6))
                _btn(acts, "Remove Schedule",
                     lambda tk_obj=t: self._run_and_close(self.on_delete_schedule, tk_obj),
                     self.font, bg=THEME["RED_BG"], fg=THEME["RED"], padx=9, pady=3, size=8
                     ).pack(side="left")
                _btn(acts, "Undo Done" if t["done"] else "Mark Done",
                     lambda tk_obj=t: self._run_and_close(self.on_toggle_task, tk_obj),
                     self.font, bg=THEME["GREEN"], fg=THEME["GREEN_DARK"], padx=9, pady=3, size=8
                     ).pack(side="right")

        foot = tk.Frame(self, bg=THEME["WHITE"])
        foot.pack(fill="x", pady=(10, 0))
        _btn(foot, "← Back to Weekly Planner", self.destroy, self.font,
             bg=THEME["SIDEBAR"], fg=THEME["INK"], padx=14, pady=7, size=9).pack(side="right")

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

    def _trigger_add(self):
        self.destroy()
        self.on_add_schedule(self.day)

    def _run_and_close(self, fn, task_obj):
        self.destroy()
        fn(task_obj)


# ───────────────────────── Phase 4: Analytics Engine & Charts ─────────────────────────
def _in_date_range(d_obj, date_range, today):
    if date_range == "All Time" or not date_range:
        return True
    if d_obj is None:
        return False
    if date_range == "This Week":
        wk_start = today - timedelta(days=today.weekday())
        wk_end = wk_start + timedelta(days=6)
        return wk_start <= d_obj <= wk_end
    if date_range == "This Month":
        return d_obj.year == today.year and d_obj.month == today.month
    if date_range == "This Year":
        return d_obj.year == today.year
    return True


def _task_reference_date(task, parse_date_fn):
    for key in ("scheduled_date", "due_date", "completion_date"):
        d = parse_date_fn(task.get(key))
        if d is not None:
            return d
    return None


def compute_progress_analytics(
    tasks,
    goals_data=None,
    date_range="All Time",
    trend_period="Weekly",
    subject_sort="Highest Completion Rate",
    is_overdue_fn=None,
    parse_date_fn=None,
    duration_fn=None,
):
    today = date.today()
    goals_data = goals_data or {}

    def _is_ov(t):
        if is_overdue_fn:
            return bool(is_overdue_fn(t))
        return False

    def _pdate(val):
        if parse_date_fn:
            return parse_date_fn(val)
        return None

    def _dur(t):
        if duration_fn:
            return float(duration_fn(t))
        return 0.0

    # Filter task untuk periode analisis
    filtered_tasks = [
        t for t in tasks
        if _in_date_range(_task_reference_date(t, _pdate), date_range, today)
    ]

    total_tasks = len(filtered_tasks)
    completed_tasks = sum(1 for t in filtered_tasks if t.get("done"))
    overdue_tasks = sum(1 for t in filtered_tasks if _is_ov(t))
    pending_tasks = max(0, total_tasks - completed_tasks - overdue_tasks)
    completion_rate = (completed_tasks / total_tasks * 100.0) if total_tasks > 0 else 0.0

    # Planned study hours (hanya task yang punya jadwal tervalidasi / durasi > 0)
    sched_in_range = [
        t for t in filtered_tasks
        if _pdate(t.get("scheduled_date")) is not None and _dur(t) > 0
    ]
    planned_study_hours = round(sum(_dur(t) for t in sched_in_range), 2)

    wk_start = today - timedelta(days=today.weekday())
    wk_days = [wk_start + timedelta(days=i) for i in range(7)]
    wk_iso = {d.isoformat() for d in wk_days}
    week_sched = [t for t in tasks if t.get("scheduled_date") in wk_iso and _dur(t) > 0]
    week_hours = round(sum(_dur(t) for t in week_sched), 2)

    month_sched = [
        t for t in tasks
        if (_pdate(t.get("scheduled_date")) is not None
            and _pdate(t.get("scheduled_date")).year == today.year
            and _pdate(t.get("scheduled_date")).month == today.month
            and _dur(t) > 0)
    ]
    month_hours = round(sum(_dur(t) for t in month_sched), 2)

    if date_range == "This Week":
        span_days = 7
    elif date_range == "This Month":
        span_days = calendar.monthrange(today.year, today.month)[1]
    elif date_range == "This Year":
        span_days = 366 if calendar.isleap(today.year) else 365
    else:
        sched_dates = [_pdate(t.get("scheduled_date")) for t in tasks if _pdate(t.get("scheduled_date")) and _dur(t) > 0]
        if sched_dates:
            span_days = max(1, (max(sched_dates) - min(sched_dates)).days + 1)
        else:
            span_days = 7

    avg_per_day = round(planned_study_hours / span_days, 2) if span_days > 0 else 0.0

    daily_breakdown = []
    for d in wk_days:
        d_hrs = round(sum(_dur(t) for t in tasks if t.get("scheduled_date") == d.isoformat() and _dur(t) > 0), 2)
        daily_breakdown.append({"label": d.strftime("%a"), "hours": d_hrs})

    # Completion Trend menggunakan completion_date
    completed_with_date = [
        (t, _pdate(t.get("completion_date")))
        for t in tasks
        if t.get("done") and _pdate(t.get("completion_date")) is not None
    ]
    trend_buckets = []
    if trend_period == "Monthly":
        for m in range(1, 13):
            cnt = sum(1 for _, cd in completed_with_date if cd.year == today.year and cd.month == m)
            trend_buckets.append({"label": calendar.month_abbr[m], "count": cnt})
    elif trend_period == "Yearly":
        for y in range(today.year - 3, today.year + 1):
            cnt = sum(1 for _, cd in completed_with_date if cd.year == y)
            trend_buckets.append({"label": str(y), "count": cnt})
    else:  # Weekly (6 minggu terakhir)
        for w_offset in range(-5, 1):
            w_s = wk_start + timedelta(weeks=w_offset)
            w_e = w_s + timedelta(days=6)
            cnt = sum(1 for _, cd in completed_with_date if w_s <= cd <= w_e)
            trend_buckets.append({"label": w_s.strftime("%d %b"), "count": cnt})

    # Subject Performance (hanya subject yang memiliki task)
    sub_map = {}
    for t in filtered_tasks:
        sub_name = (t.get("subject") or "General").strip() or "General"
        entry = sub_map.setdefault(sub_name, {"subject": sub_name, "total": 0, "completed": 0, "pending": 0, "overdue": 0})
        entry["total"] += 1
        if t.get("done"):
            entry["completed"] += 1
        elif _is_ov(t):
            entry["overdue"] += 1
        else:
            entry["pending"] += 1

    subjects_list = []
    for item in sub_map.values():
        tot = item["total"]
        item["completion_rate"] = (item["completed"] / tot * 100.0) if tot > 0 else 0.0
        subjects_list.append(item)

    if subject_sort == "Lowest Completion Rate":
        subjects_list.sort(key=lambda x: (x["completion_rate"], x["subject"].casefold()))
    elif subject_sort == "Most Tasks":
        subjects_list.sort(key=lambda x: (-x["total"], x["subject"].casefold()))
    elif subject_sort == "Most Pending Tasks":
        subjects_list.sort(key=lambda x: (-x["pending"], x["subject"].casefold()))
    else:
        subjects_list.sort(key=lambda x: (-x["completion_rate"], x["subject"].casefold()))

    # Weekly Goals (task selesai pada minggu berjalan & planned study hours minggu berjalan)
    wk_completed_tasks = sum(
        1 for t in tasks
        if t.get("done") and (_pdate(t.get("completion_date")) in wk_iso)
    )
    task_target = max(0, int(goals_data.get("weekly_task_goal", 5)))
    hours_target = max(0.0, float(goals_data.get("weekly_hours_goal", 10.0)))

    task_pct = (wk_completed_tasks / task_target * 100.0) if task_target > 0 else (100.0 if wk_completed_tasks > 0 else 0.0)
    hours_pct = (week_hours / hours_target * 100.0) if hours_target > 0 else (100.0 if week_hours > 0 else 0.0)

    # Productivity Insights (berbasis data asli, bahasa Inggris singkat)
    insights = []
    prev_wk_start = wk_start - timedelta(days=7)
    prev_wk_end = wk_start - timedelta(days=1)
    prev_wk_done = sum(
        1 for t in tasks
        if t.get("done") and _pdate(t.get("completion_date")) is not None
        and prev_wk_start <= _pdate(t.get("completion_date")) <= prev_wk_end
    )

    if tasks:
        insights.append(
            f"You completed {wk_completed_tasks} task(s) this week vs. {prev_wk_done} last week."
        )
    if subjects_list:
        best_sub = max(subjects_list, key=lambda x: (x["completion_rate"], x["completed"]))
        insights.append(
            f"Highest completion rate is in {best_sub['subject']} ({best_sub['completion_rate']:.0f}%)."
        )
        most_pending = max(subjects_list, key=lambda x: x["pending"])
        if most_pending["pending"] > 0:
            insights.append(
                f"{most_pending['subject']} has the most pending tasks ({most_pending['pending']})."
            )
    if week_sched:
        top_day = max(daily_breakdown, key=lambda d: d["hours"])
        if top_day["hours"] > 0:
            insights.append(
                f"Heaviest planned study day this week is {top_day['label']} ({top_day['hours']:.1f}h planned)."
            )
        insights.append(f"Total planned study time this week is {week_hours:.1f}h.")

    return {
        "overall": {
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "pending_tasks": pending_tasks,
            "overdue_tasks": overdue_tasks,
            "completion_rate": completion_rate,
            "planned_study_hours": planned_study_hours,
        },
        "completion_trend": trend_buckets,
        "subjects": subjects_list,
        "study_hours": {
            "total_hours": planned_study_hours,
            "avg_per_day": avg_per_day,
            "week_hours": week_hours,
            "month_hours": month_hours,
            "daily_breakdown": daily_breakdown,
        },
        "insights": insights,
        "weekly_goals": {
            "task_current": wk_completed_tasks,
            "task_target": task_target,
            "task_pct": task_pct,
            "hours_current": week_hours,
            "hours_target": hours_target,
            "hours_pct": hours_pct,
        },
    }


class BarChartCanvas(tk.Canvas):
    def __init__(self, parent, items, accent_color=THEME["PINK_DARK"],
                 bg=THEME["WHITE"], height=160, value_fmt="{:d}", font_name="Segoe UI"):
        super().__init__(parent, height=height, bg=bg, highlightthickness=0, bd=0)
        self.items = items
        self.accent = accent_color
        self.chart_bg = bg
        self.value_fmt = value_fmt
        self.font = font_name
        self.bind("<Configure>", self._draw)

    def _draw(self, _event=None):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 60 or h < 50:
            return
        if not self.items:
            self.create_text(w // 2, h // 2, text="No data available",
                             fill=THEME["MUTED"], font=(self.font, 9))
            return

        max_val = max((float(v) for _, v in self.items), default=0.0)
        top_pad = 22
        bot_pad = 24
        plot_h = max(20, h - top_pad - bot_pad)
        n = len(self.items)
        col_w = w / n

        self.create_line(10, top_pad + plot_h, w - 10, top_pad + plot_h, fill=THEME["LINE"])

        for idx, (label, val) in enumerate(self.items):
            fval = float(val)
            bar_h = (fval / max_val * (plot_h - 6)) if max_val > 0 and fval > 0 else 0
            bar_w = max(8, min(34, col_w * 0.52))
            cx = col_w * idx + col_w / 2
            x1 = cx - bar_w / 2
            x2 = cx + bar_w / 2
            y2 = top_pad + plot_h
            y1 = y2 - bar_h

            if bar_h > 0:
                self.create_rectangle(x1, y1, x2, y2, fill=self.accent, outline="")
            val_str = self.value_fmt.format(int(fval)) if "{:d}" in self.value_fmt else self.value_fmt.format(fval)
            self.create_text(cx, y1 - 8, text=val_str, fill=THEME["INK"],
                             font=(self.font, 7, "bold"))
            self.create_text(cx, h - 10, text=str(label), fill=THEME["MUTED"],
                             font=(self.font, 7, "bold"))


class StatusPieCanvas(tk.Canvas):
    def __init__(self, parent, completed, pending, overdue, bg=THEME["WHITE"], font_name="Segoe UI"):
        super().__init__(parent, height=185, bg=bg, highlightthickness=0, bd=0)
        self.completed = max(0, int(completed))
        self.pending = max(0, int(pending))
        self.overdue = max(0, int(overdue))
        self.chart_bg = bg
        self.font = font_name
        self.bind("<Configure>", self._draw)

    def _draw(self, _event=None):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 80 or h < 80:
            return
        total = self.completed + self.pending + self.overdue
        if total == 0:
            self.create_text(w // 2, h // 2, text="No tasks to display",
                             fill=THEME["MUTED"], font=(self.font, 9))
            return

        pie_size = min(126, max(70, h - 24))
        x0 = 16
        y0 = (h - pie_size) // 2
        x1 = x0 + pie_size
        y1 = y0 + pie_size

        segments = [
            (self.completed, THEME["GREEN_DARK"], f"Completed: {self.completed}"),
            (self.pending, THEME["ORANGE"], f"Pending: {self.pending}"),
            (self.overdue, THEME["RED"], f"Overdue: {self.overdue}"),
        ]

        start_deg = 90.0
        for count, color, _ in segments:
            if count <= 0:
                continue
            extent = -(count / total) * 360.0
            self.create_arc(x0, y0, x1, y1, start=start_deg, extent=extent,
                            fill=color, outline=self.chart_bg, width=2)
            start_deg += extent

        leg_x = x1 + 20
        leg_y = max(24, y0 + 10)
        for i, (count, color, label) in enumerate(segments):
            pct = count / total * 100.0
            yy = leg_y + i * 28
            self.create_rectangle(leg_x, yy, leg_x + 12, yy + 12, fill=color, outline="")
            self.create_text(leg_x + 20, yy + 6, anchor="w",
                             text=f"{label} ({pct:.0f}%)",
                             fill=THEME["INK"], font=(self.font, 8, "bold"))


class WeeklyGoalsDialog(tk.Toplevel):
    def __init__(self, master, current_goals, on_save, font_name="Segoe UI"):
        super().__init__(master)
        self.on_save = on_save
        self.font = font_name
        self.title("Edit Weekly Goals")
        self.configure(bg=THEME["WHITE"], padx=24, pady=20)
        self.resizable(False, False)
        self.transient(master)

        tk.Label(self, text="Weekly Productivity Goals", bg=THEME["WHITE"], fg=THEME["INK"],
                 font=(self.font, 14, "bold")).pack(anchor="w")
        tk.Label(self, text="Set non-negative targets for completed tasks and planned study hours.",
                 bg=THEME["WHITE"], fg=THEME["MUTED"], font=(self.font, 9)).pack(anchor="w", pady=(2, 14))

        self.task_var = tk.StringVar(value=str(current_goals.get("weekly_task_goal", 5)))
        self.hours_var = tk.StringVar(value=str(current_goals.get("weekly_hours_goal", 10.0)))
        self.cap_var = tk.StringVar(value=str(current_goals.get("max_daily_hours", 8.0)))
        self.err_var = tk.StringVar()

        for lbl, var in [
            ("WEEKLY COMPLETED TASKS GOAL (INTEGER ≥ 0)", self.task_var),
            ("WEEKLY PLANNED STUDY HOURS GOAL (HOURS ≥ 0)", self.hours_var),
            ("DAILY PLANNED STUDY LIMIT WARNING (HOURS > 0)", self.cap_var),
        ]:
            tk.Label(self, text=lbl, bg=THEME["WHITE"], fg=THEME["MUTED"],
                     font=(self.font, 8, "bold")).pack(anchor="w", pady=(0, 3))
            tk.Entry(self, textvariable=var, font=(self.font, 10), relief="flat",
                     bg=THEME["ROW"], fg=THEME["INK"], highlightthickness=1,
                     highlightbackground=THEME["LINE"]).pack(fill="x", pady=(0, 10), ipady=6)

        tk.Label(self, textvariable=self.err_var, bg=THEME["WHITE"], fg=THEME["RED"],
                 font=(self.font, 9, "bold")).pack(anchor="w", pady=(0, 8))

        btns = tk.Frame(self, bg=THEME["WHITE"])
        btns.pack(anchor="e")
        _btn(btns, "Cancel", self.destroy, self.font,
             bg=THEME["SIDEBAR"], fg=THEME["INK"]).pack(side="left", padx=(0, 8))
        _btn(btns, "Save Goals", self._submit, self.font,
             bg=THEME["PINK_DARK"], fg=THEME["WHITE"]).pack(side="left")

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

    def _submit(self):
        try:
            t_goal = int(self.task_var.get().strip())
            h_goal = float(self.hours_var.get().strip())
            d_cap = float(self.cap_var.get().strip())
        except ValueError:
            self.err_var.set("Please enter valid numeric values.")
            return
        if t_goal < 0 or h_goal < 0.0:
            self.err_var.set("Goals cannot be negative.")
            return
        if d_cap <= 0.0:
            self.err_var.set("Daily limit warning must be greater than 0.")
            return
        self.destroy()
        self.on_save(t_goal, h_goal, d_cap)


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