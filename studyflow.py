import tkinter as tk
from datetime import date, datetime, timedelta
import json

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
