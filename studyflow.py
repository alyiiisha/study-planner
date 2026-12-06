import tkinter as tk
from tkinter import ttk, messagebox
from datetime import date, datetime, timedelta
import json

BG = "#FAF8FB"

DATA_FILE = "studyflow_tasks.json"

def read_tasks():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return [
            {"title": "Review calculus limits", "subject": "Mathematics",
             "due": date.today().isoformat(), "done": False},
            {"title": "Work on DDP project", "subject": "Programming",
             "due": (date.today() + timedelta(days=2)).isoformat(), "done": False},
            {"title": "Read lecture notes", "subject": "General",
             "due": (date.today() + timedelta(days=3)).isoformat(), "done": True},
        ]

tasks = read_tasks()

class StudyFlow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("StudyFlow | Study Planner")
        self.geometry("1180x760")
        self.minsize(960, 650)
        self.configure(bg=BG)
        self.current_page = "Dashboard"
        self._styles()
        self._layout()
        self.show_dashboard()

    def navigate(self, page):
        self.current_page = page
        {"Dashboard": self.show_dashboard, "My Tasks": self.show_tasks,
         "Weekly Planner": self.show_planner, "Progress": self.show_progress}[page]()

   def clear(self):
        for w in self.content.winfo_children():
            w.destroy()
        for name, btn in self.nav.items():
            btn.configure(bg=PINK if name == self.current_page else SIDEBAR) 

    def heading(self, title, subtitle):
        tk.Label(self.content, text=title, bg=BG, fg=INK,
                 font=(FONT, 22, "bold")).pack(anchor="w")
        tk.Label(self.content, text=subtitle, bg=BG, fg=MUTED,
                 font=(FONT, 10)).pack(anchor="w", pady=(5, 20))

    def panel(self, parent, bg=WHITE, padx=20, pady=18):
        return tk.Frame(parent, bg=bg, padx=padx, pady=pady,
                        highlightbackground=LINE, highlightthickness=1)

    def button(self, parent, text, command, bg=INK, fg=WHITE):
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                         activebackground=bg, activeforeground=fg,
                         relief="flat", bd=0, padx=15, pady=9,
                         font=(FONT, 9, "bold"), cursor="hand2")

    def stat_card(self, parent, label, value, bg, accent):
        card = tk.Frame(parent, bg=bg, padx=18, pady=16,
                        highlightbackground=LINE, highlightthickness=1)
        tk.Label(card, text=label.upper(), bg=bg, fg=MUTED,
                 font=(FONT, 8, "bold")).pack(anchor="w")
        tk.Label(card, text=str(value), bg=bg, fg=accent,
                 font=(FONT, 25, "bold")).pack(anchor="w", pady=(6, 0))
        return card

    def show_dashboard(self):
        self.current_page = "Dashboard"
        self.clear()
        self.heading("Good morning", "Here’s what’s on your study list today.")
        total = len(tasks)
        done = sum(t["done"] for t in tasks)
        pending = total - done
        stats = tk.Frame(self.content, bg=BG)
        stats.pack(fill="x", pady=(0, 20))
        for label, value, color, accent in [
            ("All tasks", total, WHITE, INK),
            ("Completed", done, BLUE, BLUE_DARK),
            ("To do", pending, PINK, PINK_DARK)]:
            self.stat_card(stats, label, value, color, accent).pack(
                side="left", fill="x", expand=True, padx=(0, 12))

        lower = tk.Frame(self.content, bg=BG)
        lower.pack(fill="both", expand=True)
        focus = self.panel(lower)
        focus.pack(side="left", fill="both", expand=True, padx=(0, 14))
        head = tk.Frame(focus, bg=WHITE)
        head.pack(fill="x", pady=(0, 15))
        tk.Label(head, text="Up next", bg=WHITE, fg=INK,
                 font=(FONT, 13, "bold")).pack(side="left")
        self.button(head, "+ Add task", self.add_task, PINK_DARK).pack(side="right")

        upcoming = sorted([t for t in tasks if not t["done"]],
                          key=lambda t: t.get("due", "9999-99-99"))
        if not upcoming:
            tk.Label(focus, text="All caught up. Enjoy your breathing room!",
                     bg=WHITE, fg=MUTED, font=(FONT, 10)).pack(anchor="w", pady=20)
        for task in upcoming[:5]:
            row = tk.Frame(focus, bg="#FCFAFD", padx=12, pady=12)
            row.pack(fill="x", pady=4)
            tk.Label(row, text="○", bg="#FCFAFD", fg=PINK_DARK,
                     font=(FONT, 15, "bold")).pack(side="left")
            tk.Label(row, text=task["title"], bg="#FCFAFD", fg=INK,
                     font=(FONT, 10, "bold")).pack(side="left", padx=10)
            tk.Label(row, text=f'{task["subject"]}  ·  {task["due"]}',
                     bg="#FCFAFD", fg=MUTED, font=(FONT, 8)).pack(side="right")

        side = self.panel(lower, bg=BLUE, padx=18, pady=18)
        side.pack(side="left", fill="y")
        tk.Label(side, text="A gentle reminder", bg=BLUE, fg=BLUE_DARK,
                 font=(FONT, 11, "bold")).pack(anchor="w")
        tk.Label(side, text="You don't have to do\neverything at once.\n\nPick one thing,\nthen take it step by step.",
                 bg=BLUE, fg=INK, justify="left",
                 font=(FONT, 10), pady=12).pack(anchor="w")

        
    def save(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(tasks, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            messagebox.showerror("Could not save", str(exc))

if __name__ == "__main__":
    StudyFlow().mainloop()


