import os
import csv
import json
import tempfile
import unittest
from datetime import date, timedelta

import studyflow as sf
import studyflow_addons as addons


class TestDateAndValidation(unittest.TestCase):
    def test_parse_date_valid_and_invalid(self):
        self.assertEqual(sf.parse_date("2026-12-08"), date(2026, 12, 8))
        self.assertEqual(sf.parse_date(" 2026-12-08 "), date(2026, 12, 8))
        self.assertIsNone(sf.parse_date("08-12-2026"))
        self.assertIsNone(sf.parse_date(""))
        self.assertIsNone(sf.parse_date(None))

    def test_is_overdue(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.assertTrue(sf.is_overdue({"due_date": yesterday, "done": False}))
        self.assertFalse(sf.is_overdue({"due_date": yesterday, "done": True}))
        self.assertFalse(sf.is_overdue({"due_date": tomorrow, "done": False}))

    def test_normalize_legacy_task(self):
        raw = {"title": "  Quiz  ", "due": "2026-12-20", "priority": "high"}
        task, changed = sf.normalize_task(raw)
        self.assertTrue(changed)
        self.assertEqual(task["title"], "Quiz")
        self.assertEqual(task["due_date"], "2026-12-20")
        self.assertEqual(task["priority"], "High")
        self.assertEqual(task["subject"], "General")
        self.assertTrue(bool(task["id"]))

        invalid, _ = sf.normalize_task("bukan dict")
        self.assertIsNone(invalid)

    def test_validate_task_input(self):
        data, field, msg = sf.validate_task_input(
            "Tugas DDP", "Programming", "2026-12-15", "High", "Deskripsi")
        self.assertIsNotNone(data)
        self.assertIsNone(field)
        self.assertIsNone(msg)

        data, field, _ = sf.validate_task_input("", "Math", "2026-12-15", "High")
        self.assertIsNone(data)
        self.assertEqual(field, "title")

        data, field, _ = sf.validate_task_input("Task", "Math", "invalid", "High")
        self.assertIsNone(data)
        self.assertEqual(field, "due_date")


class TestQueryAndSort(unittest.TestCase):
    def setUp(self):
        self.tasks = [
            {"id": "1", "title": "Beta", "subject": "Math", "description": "",
             "due_date": "2026-12-15", "priority": "Low", "done": False},
            {"id": "2", "title": "Alpha", "subject": "Programming", "description": "",
             "due_date": "2026-12-10", "priority": "High", "done": False},
            {"id": "3", "title": "Gamma", "subject": "Programming", "description": "",
             "due_date": "2026-12-01", "priority": "Medium", "done": True},
        ]

    def test_sort_tasks(self):
        by_deadline = sf.sort_tasks(self.tasks, "Nearest deadline")
        self.assertEqual([t["id"] for t in by_deadline], ["3", "2", "1"])

        by_priority = sf.sort_tasks(self.tasks, "Highest priority")
        self.assertEqual([t["id"] for t in by_priority], ["2", "3", "1"])

        by_name = sf.sort_tasks(self.tasks, "Name A–Z")
        self.assertEqual([t["id"] for t in by_name], ["2", "1", "3"])

    def test_query_tasks_combined_filters(self):
        res = sf.query_tasks(
            self.tasks, search="prog", subject="Programming",
            priority="High", status="To do")
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["title"], "Alpha")


class TestTaskStoreAndAddons(unittest.TestCase):
    def test_crud_persistence_and_clear_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "tasks.json")
            store = sf.TaskStore(path=path)
            self.assertEqual(len(store.tasks), 0)

            self.assertIsNone(store.add({
                "title": "Task 1", "subject": "Math", "description": "Desc",
                "due_date": "2026-12-10", "priority": "High"}))
            self.assertIsNone(store.add({
                "title": "Task 2", "subject": "General", "description": "",
                "due_date": "2026-12-11", "priority": "Low"}))

            tid = store.tasks[0]["id"]
            self.assertIsNone(store.toggle(tid))

            # Reload dari disk untuk memastikan data benar-benar tersimpan
            reloaded = sf.TaskStore(path=path)
            self.assertEqual(len(reloaded.tasks), 2)
            self.assertTrue(reloaded.find(tid)["done"])

            # Uji hapus semua tugas selesai
            removed, err = addons.clear_completed_tasks(reloaded)
            self.assertIsNone(err)
            self.assertEqual(removed, 1)
            self.assertEqual(len(reloaded.tasks), 1)

    def test_corrupt_json_quarantine(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "broken.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{invalid json")
            store = sf.TaskStore(path=path)
            self.assertEqual(store.tasks, [])
            self.assertIsNotNone(store.load_warning)
            backups = [f for f in os.listdir(tmp) if ".corrupt-" in f]
            self.assertEqual(len(backups), 1)

    def test_export_csv_and_import_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            store_path = os.path.join(tmp, "tasks.json")
            csv_path = os.path.join(tmp, "export.csv")
            import_path = os.path.join(tmp, "import.json")

            store = sf.TaskStore(path=store_path)
            store.add({"title": "Existing", "subject": "Math", "description": "",
                       "due_date": "2026-12-10", "priority": "Medium"})

            err = addons.export_tasks_csv(store.tasks, csv_path)
            self.assertIsNone(err)
            with open(csv_path, "r", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "Existing")

            # Buat file impor berisi 1 duplikat + 1 task baru
            sample_import = [
                store.tasks[0],
                {"title": "Imported Task", "subject": "Programming",
                 "due_date": "2026-12-20", "priority": "High", "done": False},
            ]
            with open(import_path, "w", encoding="utf-8") as f:
                json.dump(sample_import, f)

            added, err = addons.import_tasks_json(store, import_path, sf.normalize_task)
            self.assertIsNone(err)
            self.assertEqual(added, 1)
            self.assertEqual(len(store.tasks), 2)


if __name__ == "__main__":
    unittest.main()