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
        
    def save(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(tasks, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            messagebox.showerror("Could not save", str(exc))

if __name__ == "__main__":
    StudyFlow().mainloop()


