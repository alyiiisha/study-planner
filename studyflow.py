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

    def heading(self, title, subtitle):
        tk.Label(self.content, text=title, bg=BG, fg=INK,
                 font=(FONT, 22, "bold")).pack(anchor="w")
        tk.Label(self.content, text=subtitle, bg=BG, fg=MUTED,
                 font=(FONT, 10)).pack(anchor="w", pady=(5, 20))
        
    def save(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(tasks, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            messagebox.showerror("Could not save", str(exc))

if __name__ == "__main__":
    StudyFlow().mainloop()


