import os
import csv
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta

import studyflow as sf
import studyflow_addons as addons
import studyflow_planner as pl
import studyflow_analytics as an
import studyflow_theme as th
import studyflow_views as vw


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


def mk(id_, title="T", subject="Math", due="2026-12-10", priority="Medium", done=False,
       comp=None, sd=None, st=None, en=None):
    return {"id": id_, "title": title, "subject": subject, "description": "",
            "due_date": due, "priority": priority, "done": done,
            "scheduled_date": sd, "start_time": st, "end_time": en,
            "completion_date": comp}


# ═════════════════════════ PHASE 3 ═════════════════════════
class TestPhase3Schedule(unittest.TestCase):
    def test_time_parse_and_duration(self):
        self.assertEqual(pl.parse_time("19:00"), 19 * 60)
        self.assertEqual(pl.parse_time("9:05"), 9 * 60 + 5)
        for bad in ("24:00", "12:60", "abc", "", None, "7pm"):
            self.assertIsNone(pl.parse_time(bad))
        self.assertEqual(pl.duration_minutes("19:00", "21:00"), 120)
        self.assertIsNone(pl.duration_minutes("10:00", "10:00"))   # durasi nol
        self.assertIsNone(pl.duration_minutes("11:00", "10:00"))   # negatif
        self.assertEqual(pl.format_duration(150), "2h 30m")
        self.assertEqual(pl.format_duration(45), "45m")
        self.assertEqual(pl.format_hours(150), "2.5 h")
        self.assertEqual(pl.format_hours(0), "0 h")

    def test_validate_schedule(self):
        ok, f, m = pl.validate_schedule("2026-12-08", "19:00", "21:00")
        self.assertEqual(ok, {"scheduled_date": "2026-12-08", "start_time": "19:00",
                              "end_time": "21:00"})
        empty, f, m = pl.validate_schedule("", "", "")
        self.assertEqual(empty, {"scheduled_date": None, "start_time": None, "end_time": None})
        self.assertIsNone(pl.validate_schedule("", "", "", required=True)[0])
        self.assertEqual(pl.validate_schedule("2026-12-08", "21:00", "19:00")[1], "end_time")
        self.assertEqual(pl.validate_schedule("2026-12-08", "10:00", "10:00")[1], "end_time")
        self.assertEqual(pl.validate_schedule("2026-13-40", "09:00", "10:00")[1], "scheduled_date")
        self.assertEqual(pl.validate_schedule("2026-12-08", "25:00", "26:00")[1], "start_time")
        self.assertEqual(pl.validate_schedule("2026-12-08", "09:00", "")[1], "end_time")
        self.assertEqual(pl.validate_schedule("", "09:00", "10:00")[1], "scheduled_date")

    def test_validate_task_input_with_schedule_and_backward_compat(self):
        data, field, _ = sf.validate_task_input(
            "Calc", "Math", "2026-12-10", "High", "", "2026-12-08", "19:00", "21:00")
        self.assertEqual(data["due_date"], "2026-12-10")        # deadline terpisah
        self.assertEqual(data["scheduled_date"], "2026-12-08")
        data, field, _ = sf.validate_task_input("Calc", "Math", "2026-12-10", "High")
        self.assertIsNone(data["scheduled_date"])                # jadwal tidak wajib
        data, field, _ = sf.validate_task_input(
            "Calc", "Math", "2026-12-10", "High", "", "2026-12-08", "21:00", "19:00")
        self.assertIsNone(data)
        self.assertEqual(field, "end_time")

    def test_overlap_boundaries(self):
        d = date(2026, 12, 8)
        tasks = [mk("a", sd="2026-12-08", st="08:00", en="10:00")]
        self.assertEqual(len(pl.find_conflicts(tasks, d, 9 * 60, 11 * 60)), 1)   # overlap
        self.assertEqual(pl.find_conflicts(tasks, d, 10 * 60, 11 * 60), [])      # bersentuhan
        self.assertEqual(pl.find_conflicts(tasks, d, 6 * 60, 8 * 60), [])        # bersentuhan
        res = pl.find_conflicts(tasks, d, 9 * 60, 11 * 60)[0]
        self.assertEqual((res["start"], res["end"]), (9 * 60, 10 * 60))          # irisan
        self.assertEqual(pl.find_conflicts(tasks, d, 9 * 60, 11 * 60, exclude_id="a"), [])
        self.assertEqual(pl.find_conflicts(tasks, date(2026, 12, 9), 9 * 60, 11 * 60), [])

    def test_conflict_ids_and_columns(self):
        tasks = [mk("a", sd="2026-12-08", st="08:00", en="10:00"),
                 mk("b", sd="2026-12-08", st="09:00", en="11:00"),
                 mk("c", sd="2026-12-08", st="11:00", en="12:00")]
        self.assertEqual(pl.conflict_ids(tasks, date(2026, 12, 8)), {"a", "b"})
        cols = pl.assign_columns([(480, 600), (540, 660), (660, 720)])
        self.assertEqual(cols, [(0, 2), (1, 2), (0, 1)])

    def test_warnings_text(self):
        tasks = [mk("a", title="Task A", sd="2026-12-08", st="08:00", en="10:00")]
        sched = {"scheduled_date": "2026-12-08", "start_time": "09:00", "end_time": "11:00"}
        w = pl.schedule_warnings(tasks, "Task B", "2026-12-10", sched, limit_minutes=180)
        self.assertEqual(len(w), 2)   # konflik + melebihi batas harian (4 jam > 3 jam)
        self.assertIn("Task A", w[0])
        self.assertIn("09:00 to 10:00", w[0])
        self.assertIn("08 Dec 2026", w[0])
        late = pl.schedule_warnings([], "X", "2026-12-07", sched)
        self.assertEqual(len(late), 1)   # jadwal setelah deadline
        self.assertEqual(pl.schedule_warnings([], "X", "2026-12-10", sched, limit_minutes=600), [])

    def test_day_and_week_summary(self):
        tasks = [mk("a", sd="2026-12-08", st="08:00", en="10:00", done=True),
                 mk("b", sd="2026-12-08", st="13:00", en="14:30"),
                 mk("c", sd="2026-12-10", st="09:00", en="10:00"),
                 mk("d")]   # tanpa jadwal: tidak dihitung
        ds = pl.day_summary(tasks, date(2026, 12, 8), limit_minutes=240)
        self.assertEqual((ds["count"], ds["minutes"], ds["completed"]), (2, 210, 1))
        self.assertFalse(ds["over_limit"])
        self.assertTrue(pl.day_summary(tasks, date(2026, 12, 8), 200)["over_limit"])
        self.assertTrue(pl.day_summary(tasks, date(2026, 12, 9))["is_free"])
        ws = pl.week_summary(tasks, date(2026, 12, 7))
        self.assertEqual((ws["count"], ws["minutes"], ws["free_days"], ws["completed"]),
                         (3, 270, 5, 1))

    def test_parse_target(self):
        self.assertEqual(pl.parse_target("5", integer=True), (5, None))
        self.assertEqual(pl.parse_target("7,5"), (7.5, None))
        self.assertEqual(pl.parse_target(""), (None, None))
        self.assertEqual(pl.parse_target("0"), (None, None))
        self.assertIsNotNone(pl.parse_target("-1")[1])
        self.assertIsNotNone(pl.parse_target("abc")[1])
        self.assertIsNotNone(pl.parse_target("2.5", integer=True)[1])
        self.assertIsNotNone(pl.parse_target("200", maximum=168)[1])
        self.assertIsNotNone(pl.parse_target("nan")[1])


class TestPhase3Data(unittest.TestCase):
    def test_legacy_task_gets_null_schedule(self):
        task, changed = sf.normalize_task({"title": "Old", "due_date": "2026-12-10"})
        self.assertTrue(changed)
        for key in ("scheduled_date", "start_time", "end_time", "completion_date"):
            self.assertIsNone(task[key])
        self.assertEqual(task["due_date"], "2026-12-10")

    def test_normalize_cleans_bad_schedule_values(self):
        task, _ = sf.normalize_task({"title": "X", "scheduled_date": "nope",
                                     "start_time": "9:00", "end_time": "99:99"})
        self.assertIsNone(task["scheduled_date"])
        self.assertEqual(task["start_time"], "09:00")
        self.assertIsNone(task["end_time"])
        self.assertIsNone(pl.task_schedule(task))   # jadwal tidak lengkap tidak dihitung

    def test_schedule_edit_never_changes_deadline_and_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.json")
            store = sf.TaskStore(path=path)
            store.add({"title": "Calc", "subject": "Math", "due_date": "2026-12-10",
                       "priority": "High", "scheduled_date": "2026-12-08",
                       "start_time": "19:00", "end_time": "21:00"})
            tid = store.tasks[0]["id"]
            self.assertIsNone(store.update(tid, {"scheduled_date": "2026-12-09",
                                                 "start_time": "08:00", "end_time": "09:00"}))
            reloaded = sf.TaskStore(path=path)
            t = reloaded.find(tid)
            self.assertEqual(t["due_date"], "2026-12-10")
            self.assertEqual((t["scheduled_date"], t["start_time"]), ("2026-12-09", "08:00"))
            store.update(tid, {"scheduled_date": None, "start_time": None, "end_time": None})
            self.assertEqual(sf.TaskStore(path=path).find(tid)["due_date"], "2026-12-10")
            self.assertIsNone(pl.task_schedule(sf.TaskStore(path=path).find(tid)))

    def test_old_json_file_is_backed_up_and_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.json")
            legacy = [{"id": "1", "title": "Old", "subject": "General", "description": "",
                       "due_date": "2026-12-06", "priority": "Medium", "done": True}]
            with open(path, "w", encoding="utf-8") as f:
                json.dump(legacy, f)
            store = sf.TaskStore(path=path)
            self.assertEqual(len(store.tasks), 1)
            self.assertTrue(store.tasks[0]["done"])
            store.save()
            self.assertTrue(os.path.exists(path + ".bak"))
            with open(path + ".bak", encoding="utf-8") as f:
                self.assertEqual(json.load(f), legacy)


# ═════════════════════════ PHASE 4 ═════════════════════════
TODAY = date(2026, 12, 9)   # Rabu


class TestPhase4CompletionDate(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = sf.TaskStore(path=os.path.join(tmp, "t.json"))
            store.add({"title": "A", "subject": "Math", "due_date": "2026-12-20",
                       "priority": "Low"})
            tid = store.tasks[0]["id"]
            self.assertIsNone(store.find(tid)["completion_date"])
            store.toggle(tid)                                   # selesai -> tanggal tersimpan
            self.assertEqual(store.find(tid)["completion_date"], date.today().isoformat())
            store.find(tid)["completion_date"] = "2026-12-01"   # simulasi selesai di hari lain
            store.update(tid, {"title": "A edited", "priority": "High"})   # edit saat selesai
            self.assertEqual(store.find(tid)["completion_date"], "2026-12-01")
            store.update(tid, {"completion_date": "2000-01-01"})   # tidak boleh diubah manual
            self.assertEqual(store.find(tid)["completion_date"], "2026-12-01")
            store.toggle(tid)                                   # kembali pending -> dihapus
            self.assertIsNone(store.find(tid)["completion_date"])
            store.toggle(tid)                                   # selesai lagi -> tanggal terbaru
            self.assertEqual(store.find(tid)["completion_date"], date.today().isoformat())
            self.assertEqual(sf.TaskStore(path=store.path).find(tid)["completion_date"],
                             date.today().isoformat())

    def test_legacy_done_task_without_date_is_kept(self):
        task, _ = sf.normalize_task({"title": "Old", "done": True})
        self.assertTrue(task["done"])
        self.assertIsNone(task["completion_date"])
        task, _ = sf.normalize_task({"title": "X", "done": False, "completion_date": "2026-12-01"})
        self.assertIsNone(task["completion_date"])   # pending tidak punya tanggal selesai


class TestPhase4Stats(unittest.TestCase):
    def setUp(self):
        self.tasks = [
            mk("1", subject="Math", due="2026-12-05", done=True, comp="2026-12-04"),
            mk("2", subject="Math", due="2026-12-06"),                    # overdue
            mk("3", subject="Math", due="2026-12-12"),                    # pending
            mk("4", subject="Prog", due="2026-12-08", done=True, comp="2026-12-08"),
            mk("5", subject="Prog", due="2026-12-20", sd="2026-12-09", st="10:00", en="12:00"),
            mk("6", subject="Prog", due="2026-12-01", done=True, comp="2026-12-02"),
        ]

    def test_status_is_exclusive(self):
        self.assertEqual(an.task_status(mk("x", due="2026-12-01", done=True), TODAY), "completed")
        self.assertEqual(an.task_status(mk("x", due="2026-12-08"), TODAY), "overdue")
        self.assertEqual(an.task_status(mk("x", due="2026-12-09"), TODAY), "pending")
        s = an.compute_stats(self.tasks, (None, None), TODAY)
        self.assertEqual((s["total"], s["completed"], s["pending"], s["overdue"]), (6, 3, 2, 1))
        self.assertEqual(s["completed"] + s["pending"] + s["overdue"], s["total"])
        self.assertAlmostEqual(s["rate"], 50.0)
        self.assertEqual(s["planned_minutes"], 120)

    def test_zero_tasks_no_division_error(self):
        s = an.compute_stats([], (None, None), TODAY)
        self.assertEqual((s["total"], s["rate"], s["planned_minutes"]), (0, 0.0, 0))
        self.assertEqual(an.subject_performance([], (None, None), TODAY), [])
        self.assertFalse(an.goal_progress(3, 0)["enabled"])
        self.assertFalse(an.goal_progress(3, None)["enabled"])
        self.assertEqual(an.build_insights([], (None, None), TODAY), [])

    def test_date_ranges(self):
        self.assertEqual(an.date_range("This Week", TODAY), (date(2026, 12, 7), date(2026, 12, 13)))
        self.assertEqual(an.date_range("This Month", TODAY), (date(2026, 12, 1), date(2026, 12, 31)))
        self.assertEqual(an.date_range("This Year", TODAY), (date(2026, 1, 1), date(2026, 12, 31)))
        self.assertEqual(an.date_range("All Time", TODAY), (None, None))
        self.assertEqual(an.date_range("This Month", date(2026, 2, 10))[1], date(2026, 2, 28))
        wk = an.compute_stats(self.tasks, an.date_range("This Week", TODAY), TODAY)
        self.assertEqual(wk["total"], 2)            # due 12-08 dan 12-12
        self.assertEqual((wk["completed"], wk["pending"]), (1, 1))

    def test_subject_performance_and_sorting(self):
        rows = an.subject_performance(self.tasks, (None, None), TODAY)
        by = {r["subject"]: r for r in rows}
        self.assertEqual((by["Math"]["total"], by["Math"]["completed"],
                          by["Math"]["pending"], by["Math"]["overdue"]), (3, 1, 1, 1))
        self.assertAlmostEqual(by["Prog"]["rate"], 2 / 3 * 100)
        names = lambda mode: [r["subject"] for r in an.sort_subject_rows(rows, mode)]
        self.assertEqual(names("Highest Completion Rate"), ["Prog", "Math"])
        self.assertEqual(names("Lowest Completion Rate"), ["Math", "Prog"])
        self.assertEqual(len(names("Most Tasks")), 2)
        self.assertEqual(names("Most Pending Tasks"), ["Math", "Prog"])
        # subject tanpa task pada periode tidak muncul
        self.assertEqual(an.subject_performance(self.tasks, (date(2026, 12, 20), date(2026, 12, 20)),
                                                TODAY)[0]["subject"], "Prog")

    def test_completion_trend(self):
        tr = an.completion_trend(self.tasks, "Weekly", (None, None), TODAY)
        vals = {b["start"]: b["value"] for b in tr["buckets"]}
        self.assertEqual(vals[date(2026, 11, 30)], 2)   # 12-02 dan 12-04
        self.assertEqual(vals[date(2026, 12, 7)], 1)    # 12-08
        self.assertEqual(tr["total"], 3)
        self.assertEqual(an.completion_trend(self.tasks, "Monthly", (None, None), TODAY)["total"], 3)
        yr = an.completion_trend(self.tasks, "Yearly", (None, None), TODAY)
        self.assertEqual(yr["buckets"][-1]["value"], 3)
        wk = an.completion_trend(self.tasks, "Weekly", an.date_range("This Week", TODAY), TODAY)
        self.assertEqual(wk["total"], 1)
        legacy = self.tasks + [mk("7", done=True)]
        self.assertEqual(an.completion_trend(legacy, "Weekly", (None, None), TODAY)["missing_dates"], 1)

    def test_study_hours(self):
        tasks = [mk("a", sd="2026-12-07", st="08:00", en="10:00"),
                 mk("b", sd="2026-12-07", st="13:00", en="14:00", done=True),
                 mk("c", sd="2026-12-09", st="09:00", en="09:30"),
                 mk("d", sd="2026-12-09")]   # tanpa jam: tidak dihitung
        s = an.study_hours(tasks, an.date_range("This Week", TODAY), TODAY)
        self.assertEqual((s["total_minutes"], s["sessions"], s["days_span"]), (210, 3, 7))
        self.assertAlmostEqual(s["avg_per_day"], 30.0)
        self.assertEqual(s["busiest"], (date(2026, 12, 7), 180))
        dist = an.study_hours_distribution(tasks, "Daily", an.date_range("This Week", TODAY), TODAY)
        self.assertEqual(sum(b["value"] for b in dist["buckets"]), 210)
        allt = an.study_hours(tasks, (None, None), TODAY)
        self.assertEqual(allt["days_span"], 3)   # 7 s.d. 9 Des
        self.assertEqual(an.study_hours([], (None, None), TODAY)["avg_per_day"], 0.0)

    def test_insights_need_enough_data(self):
        one = [mk("a", subject="Math", due="2026-12-10")]
        self.assertEqual(an.build_insights(one, (None, None), TODAY), [])
        texts = " | ".join(i["text"] for i in an.build_insights(self.tasks, (None, None), TODAY))
        self.assertIn("completed 1 task this week", texts)
        self.assertIn("1 this week vs 2 last week (down 1)", texts)
        self.assertIn("Prog has your highest completion rate", texts)
        self.assertNotIn("most pending", texts)   # Math & Prog seri (1 vs 1): tidak ada kesimpulan
        more = self.tasks + [mk("8", subject="Math", due="2026-12-15")]   # Math jadi unik (2 pending)
        texts = " | ".join(i["text"] for i in an.build_insights(more, (None, None), TODAY))
        self.assertIn("Math has the most pending tasks (2)", texts)

    def test_weekly_goals(self):
        wp = an.week_progress(self.tasks, TODAY)
        self.assertEqual((wp["completed"], wp["planned_minutes"]), (1, 120))
        g = an.goal_progress(1, 4)
        self.assertEqual((g["pct"], g["achieved"]), (25.0, False))
        self.assertTrue(an.goal_progress(5, 4)["achieved"])
        self.assertAlmostEqual(an.goal_progress(5, 4)["pct"], 125.0)


class TestSettingsPersistence(unittest.TestCase):
    def test_roundtrip_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.json")
            st = sf.SettingsStore(path)
            self.assertEqual((st.goal_tasks, st.goal_hours), (None, None))   # tanpa default tinggi
            self.assertEqual(st.daily_limit_minutes, 480)
            self.assertIsNone(st.update(goal_weekly_tasks=5, goal_weekly_hours=7.5,
                                        daily_limit_hours=6))
            st2 = sf.SettingsStore(path)
            self.assertEqual((st2.goal_tasks, st2.goal_hours, st2.daily_limit_minutes),
                             (5, 7.5, 360))
            st2.update(goal_weekly_tasks=0, daily_limit_hours=None)   # 0 / None = nonaktif
            st3 = sf.SettingsStore(path)
            self.assertIsNone(st3.goal_tasks)
            self.assertIsNone(st3.daily_limit_minutes)
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"goal_weekly_tasks": -4, "goal_weekly_hours": "x"}, f)
            bad = sf.SettingsStore(path)
            self.assertEqual((bad.goal_tasks, bad.goal_hours), (None, None))
            with open(path, "w", encoding="utf-8") as f:
                f.write("{broken")
            self.assertEqual(sf.SettingsStore(path).daily_limit_minutes, 480)

    def test_csv_export_has_new_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "e.csv")
            self.assertIsNone(addons.export_tasks_csv(
                [mk("a", sd="2026-12-08", st="19:00", en="21:00")], path))
            with open(path, encoding="utf-8-sig") as f:
                row = list(csv.DictReader(f))[0]
            self.assertEqual((row["scheduled_date"], row["start_time"], row["end_time"]),
                             ("2026-12-08", "19:00", "21:00"))



# ═════════════════════════ TEMA & TAMPILAN BARU ═════════════════════════
class TestTheme(unittest.TestCase):
    def test_palette_complete_for_every_accent_and_mode(self):
        for accent in th.ACCENTS:
            for mode in ("Light", "Dark"):
                pal = th.build_palette(accent, mode)
                self.assertEqual(set(pal), set(th.COLOR_KEYS))
                for v in pal.values():
                    self.assertRegex(v, r"^#[0-9a-f]{6}$|^#[0-9A-F]{6}$")
        light, dark = th.build_palette("Pink", "Light"), th.build_palette("Pink", "Dark")
        self.assertNotEqual(light["BG"], dark["BG"])
        self.assertEqual(light["ON_ACCENT"], dark["ON_ACCENT"])   # teks di atas tombol tetap putih
        self.assertEqual(th.build_palette("Teal")["PINK_DARK"], th.ACCENTS["Teal"][0])

    def test_auto_mode_follows_system(self):
        self.assertEqual(th.build_palette("Pink", "Auto", prefers_dark=True),
                         th.build_palette("Pink", "Dark"))
        self.assertEqual(th.build_palette("Pink", "Auto", prefers_dark=False),
                         th.build_palette("Pink", "Light"))
        self.assertIn(th.system_prefers_dark(), (True, False))

    def test_normalize_appearance(self):
        self.assertEqual(th.normalize_appearance({"theme_color": "Nope", "appearance_mode": 5,
                                                  "interface_style": None}),
                         th.DEFAULT_APPEARANCE)
        self.assertEqual(th.normalize_appearance({"theme_color": "Blue", "appearance_mode": "Dark",
                                                  "interface_style": "Compact"})["interface_style"],
                         "Compact")
        self.assertEqual(th.mix("#000000", "#ffffff", 0.5), "#808080")

    def test_apply_palette_updates_shared_state(self):
        try:
            sf.apply_palette(th.build_palette("Blue", "Dark"))
            self.assertEqual(sf.INK, th.build_palette("Blue", "Dark")["INK"])
            self.assertEqual(addons.THEME["BG"], sf.BG)
            self.assertEqual(sf.PRIORITY_STYLE["High"], (sf.RED_BG, sf.RED))
            self.assertEqual(sf.SUBJECT_ACCENTS[0], sf.PINK_DARK)
        finally:
            sf.apply_palette(th.build_palette("Pink", "Light"))
        self.assertEqual(sf.BG, "#FAF8FB")

    def test_appearance_settings_persist_and_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.json")
            st = sf.SettingsStore(path)
            self.assertEqual((st.theme_color, st.appearance_mode, st.interface_style, st.user_name),
                             ("Pink", "Light", "Modern", ""))
            self.assertIsNone(st.update(theme_color="Teal", appearance_mode="Dark",
                                        interface_style="Compact", user_name="  Eric   R  "))
            st2 = sf.SettingsStore(path)
            self.assertEqual((st2.theme_color, st2.appearance_mode, st2.interface_style, st2.user_name),
                             ("Teal", "Dark", "Compact", "Eric R"))
            st2.update(theme_color="Hotdog", appearance_mode="Neon")   # nilai asing diabaikan
            self.assertEqual((st2.theme_color, st2.appearance_mode), ("Pink", "Light"))
            st2.update(user_name="x" * 80)
            self.assertEqual(len(st2.user_name), 30)
            st2.update(**th.DEFAULT_APPEARANCE)
            self.assertEqual(sf.SettingsStore(path).theme_color, "Pink")
            # file lama (tanpa kunci tampilan) tetap terbaca
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"daily_limit_hours": 6, "goal_weekly_tasks": 3}, f)
            old = sf.SettingsStore(path)
            self.assertEqual((old.goal_tasks, old.theme_color, old.appearance_mode), (3, "Pink", "Light"))


TD = date(2026, 12, 9)   # Rabu


class TestDashboardLogic(unittest.TestCase):
    def setUp(self):
        self.tasks = [
            mk("a", title="Calc", due="2026-12-09", priority="High",
               sd="2026-12-09", st="08:00", en="10:00"),                       # due+scheduled hari ini
            mk("b", title="DDP", due="2026-12-12", priority="Medium",
               sd="2026-12-09", st="13:00", en="14:00", done=True, comp="2026-12-09"),
            mk("c", title="Read", due="2026-12-09", priority="Low"),            # hanya due hari ini
            mk("d", title="Late", due="2026-12-05"),                            # overdue
            mk("e", title="Later", due="2026-12-20"),
            mk("f", title="Done old", due="2026-12-15", done=True, comp="2026-12-14"),
        ]

    def test_greeting_and_initial(self):
        self.assertEqual(vw.greeting(datetime(2026, 12, 9, 7)), "Good morning")
        self.assertEqual(vw.greeting(datetime(2026, 12, 9, 13)), "Good afternoon")
        self.assertEqual(vw.greeting(datetime(2026, 12, 9, 20)), "Good evening")
        self.assertEqual(vw.avatar_initial("eric"), "E")
        self.assertEqual(vw.avatar_initial("  "), "✿")

    def test_todays_focus(self):
        items = vw.todays_tasks(self.tasks, TD)
        self.assertEqual([t["id"] for t in items], ["a", "c", "b"])   # belum selesai dulu, jam, lalu selesai
        self.assertEqual(len({t["id"] for t in items}), len(items))   # tidak ganda
        fs = vw.focus_summary(self.tasks, TD)
        self.assertEqual((fs["total"], fs["done"], fs["pct"]), (3, 1, 33))
        self.assertEqual(vw.focus_summary([], TD), {"items": [], "total": 0, "done": 0, "pct": 0})

    def test_deadlines(self):
        self.assertEqual(vw.deadline_badge(date(2026, 12, 9), TD), ("Today", "bad"))
        self.assertEqual(vw.deadline_badge(date(2026, 12, 10), TD), ("Tomorrow", "bad"))
        self.assertEqual(vw.deadline_badge(date(2026, 12, 12), TD), ("3 days left", "warn"))
        self.assertEqual(vw.deadline_badge(date(2026, 12, 20), TD), ("11 days left", "good"))
        self.assertEqual(vw.deadline_badge(date(2026, 12, 1), TD)[1], "bad")
        up = vw.upcoming_deadlines(self.tasks, TD)
        self.assertEqual([t["id"] for _, t in up], ["a", "c", "e"])   # tanpa selesai & tanpa overdue
        self.assertEqual(vw.overdue_count(self.tasks, TD), 1)

    def test_progress_helpers(self):
        self.assertEqual(vw.on_time_rate(self.tasks), (2, 2))
        late = self.tasks + [mk("g", due="2026-12-01", done=True, comp="2026-12-03")]
        self.assertEqual(vw.on_time_rate(late), (2, 3))
        self.assertEqual(vw.on_time_rate([mk("h", done=True)]), (0, 0))   # data lama tanpa tanggal
        self.assertEqual(vw.study_days(self.tasks, (None, None)), 1)
        series = vw.completions_last_days(self.tasks, TD, 7)
        self.assertEqual(len(series), 7)
        self.assertEqual(dict(series)[date(2026, 12, 9)], 1)
        self.assertEqual(dict(series)[date(2026, 12, 14)] if date(2026, 12, 14) in dict(series) else 0, 0)
        self.assertEqual(vw.week_completed_counts(self.tasks, TD), (1, 0))

    def test_messages(self):
        zero = an.compute_stats([], (None, None), TD)
        self.assertIn("first task", vw.dashboard_subtitle(zero))
        st = an.compute_stats(self.tasks, (None, None), TD)
        self.assertIn("1 overdue task", vw.dashboard_subtitle(st))
        self.assertEqual(vw.hero_message(st)[0], "Let's catch up")
        good = an.compute_stats([mk("x", done=True, comp="2026-12-01")], (None, None), TD)
        self.assertEqual(vw.hero_message(good)[0], "You're on the right track!")

    def test_notifications(self):
        now = datetime(2026, 12, 9, 7, 0)
        notes = vw.build_notifications(self.tasks, TD, now=now, limit_minutes=60)
        text = " | ".join(n["text"] for n in notes)
        self.assertIn("Overdue: Late", text)
        self.assertIn("Due today: Calc", text)
        self.assertIn("Next study session 08:00: Calc", text)
        self.assertIn("above your daily limit", text)   # 2h terjadwal + 1h selesai > 1h
        self.assertEqual(vw.notification_count(self.tasks, TD), 3)   # 1 overdue + 2 jatuh tempo hari ini
        self.assertEqual(vw.build_notifications([], TD, now=now), [])
        later = vw.build_notifications(self.tasks, TD, now=datetime(2026, 12, 9, 12))
        self.assertNotIn("Next study session", " ".join(n["text"] for n in later))   # sesi pagi sudah lewat


if __name__ == "__main__":
    unittest.main()