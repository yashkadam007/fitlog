import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


DAY = "2024-01-02"
PLAN = "plan:easy"
RUN = dict(id="apple:morning", date=DAY, kind="run", title="Run",
           time="07:00", km=5.2, minutes=32, hr=140)


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        database = patch.object(server, "DB", Path(directory.name) / "fitlog.db")
        database.start()
        self.addCleanup(database.stop)
        server.init()
        self.db = server.connect()
        self.addCleanup(self.db.close)

    def edit(self, op, **fields):
        request = dict(op=op, date=DAY, kind="run", title="Easy", km=5)
        request.update(fields)
        server.edit(self.db, request)

    def entries(self):
        return server.state(self.db)["entries"]

    def test_goal_is_optional_and_only_public_fields_are_used(self):
        self.assertIsNone(server.state(self.db)["race"])
        config = server.DB.with_name("race.json")
        config.write_text('{"date":"invalid"}')
        self.assertIsNone(server.state(self.db)["race"])
        config.write_text('{"date":"2030-05-11","name":"Test race","extra":"ignore"}')
        self.assertEqual(server.state(self.db)["race"], {"date":"2030-05-11","name":"Test race","target":""})

    def test_optional_distance_range(self):
        with self.assertRaises(ValueError):
            self.edit("plan",id=PLAN,km=6,maxKm=4)
        self.edit("plan",id=PLAN,km=6,maxKm=7)
        self.assertEqual(server.state(self.db)["plans"][0]["maxKm"],7)

    def test_reimport_replaces_activity_and_recovery(self):
        recovery = dict(date=DAY, sleep=400)
        for _ in range(2):
            server.merge(self.db, "apple", [RUN], [recovery])
        self.assertEqual(self.entries(), [RUN])
        self.assertEqual(server.state(self.db)["recovery"], [recovery])
        updated = dict(RUN, hr=145)
        revised = dict(recovery, sleep=410)
        server.merge(self.db, "apple", [updated], [revised])
        state = server.state(self.db)
        self.assertEqual(state["entries"], [updated])
        self.assertEqual(state["recovery"], [revised])
        self.assertEqual(set(state["imports"]), {"apple"})

    def test_repeat_completion_updates_one_log_and_preserves_plan(self):
        self.edit("plan", id=PLAN)
        self.edit("log", plan=PLAN)
        self.edit("log", plan=PLAN, km=5.4)
        entry, = self.entries()
        self.assertEqual((entry["plan"], entry["km"]), (PLAN, 5.4))
        plan, = server.state(self.db)["plans"]
        self.assertEqual((plan["id"], plan["km"]), (PLAN, 5))
        self.edit("remove", id=PLAN)
        self.assertEqual(server.state(self.db)["plans"], [])
        detached, = self.entries()
        self.assertIsNone(detached["plan"])
        self.assertEqual((detached["date"], detached["km"]), (entry["date"], entry["km"]))
        self.edit("log", id=detached["id"], km=5.5)
        self.assertEqual(self.entries()[0]["km"], 5.5)

    def test_moving_a_plan_keeps_previous_log(self):
        self.edit("plan", id=PLAN)
        self.edit("log", plan=PLAN)
        self.edit("plan", id=PLAN, date="2024-01-03")
        self.edit("log", plan=PLAN, date="2024-01-03")
        self.assertEqual(sorted(e["date"] for e in self.entries()), [DAY,"2024-01-03"])

    def test_two_manual_sessions_cannot_both_claim_one_device_record(self):
        for ident in [PLAN,"plan:other"]:
            self.edit("plan", id=ident)
            self.edit("log", plan=ident)
        server.merge(self.db,"apple",[RUN],[])
        self.assertEqual(len([e for e in self.entries() if e.get("review")]),2)
        self.assertIn(RUN,self.entries())

    def test_matched_run_keeps_manual_values_and_removal_reveals_device(self):
        self.edit("plan", id=PLAN)
        self.edit("log", plan=PLAN, minutes=30)
        server.merge(self.db, "apple", [RUN], [])
        entry, = self.entries()
        self.assertEqual((entry["km"], entry["minutes"]), (5, 30))
        self.assertEqual((entry["device"], entry["deviceKm"]), (RUN["id"], 5.2))
        self.assertEqual((entry["time"], entry["hr"]), ("07:00", 140))
        self.edit("remove", id=entry["id"])
        self.assertEqual(self.entries(), [RUN])
        self.assertEqual([p["id"] for p in server.state(self.db)["plans"]], [PLAN])
        with self.assertRaises(ValueError):
            self.edit("remove", id=RUN["id"])
        self.assertEqual(self.entries(), [RUN])

    def test_gym_completion_uses_sets_from_same_kind_only(self):
        gym = dict(id="hevy:evening", date=DAY, kind="gym", title="Lift",
                   sets=[dict(exercise="Press", reps=5, kg=30, type="normal")])
        server.merge(self.db, "apple", [RUN], [])
        server.merge(self.db, "hevy", [gym], [])
        self.edit("plan", id="plan:lift", kind="gym")
        self.edit("log", plan="plan:lift", kind="gym")
        entries = self.entries()
        self.assertIn(RUN, entries)
        lift, = [e for e in entries if e["kind"] == "gym"]
        self.assertEqual((lift["device"], lift["sets"]), (gym["id"], gym["sets"]))

    def test_second_run_reopens_review_until_marked_separate(self):
        self.edit("plan", id=PLAN)
        self.edit("log", plan=PLAN)
        server.merge(self.db, "apple", [RUN], [])
        self.assertEqual(len(self.entries()), 1)
        evening = dict(RUN, id="apple:evening", time="18:00", km=5.1)
        server.merge(self.db, "apple", [evening], [])
        for separate in (False, True):
            with self.subTest(separate=separate):
                if separate:
                    self.edit("log", plan=PLAN, separate=True)
                entries = self.entries()
                self.assertIn(RUN, entries)
                self.assertIn(evening, entries)
                manual, = [e for e in entries if e.get("plan") == PLAN]
                self.assertEqual(len(entries), 3)
                self.assertEqual(manual.get("review", False), not separate)
                self.assertNotIn("device", manual)

    def test_unplanned_or_distant_run_requires_review(self):
        self.edit("plan", id=PLAN)
        server.merge(self.db, "apple", [RUN], [])
        for fields in ({}, {"plan": PLAN, "km": 10}):
            with self.subTest(fields=fields):
                self.edit("log", **fields)
                entries = self.entries()
                self.assertIn(RUN, entries)
                manual, = [e for e in entries if e != RUN]
                self.assertTrue(manual["review"])
                self.edit("remove", id=manual["id"])

    def test_completion_requires_existing_plan_with_matching_date_and_kind(self):
        self.edit("plan", id=PLAN)
        for fields in ({"plan": "plan:missing"}, {"plan": PLAN, "date": "2024-01-03"},
                       {"plan": PLAN, "kind": "gym"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.edit("log", **fields)
        self.assertEqual(self.entries(), [])

    def test_invalid_dates_rejected_and_future_dates_only_allowed_for_plans(self):
        for op in ("plan", "log"):
            with self.subTest(op=op), self.assertRaises(ValueError):
                self.edit(op, date="2024-02-30")
        self.edit("plan", id=PLAN, date="9999-12-31")
        with self.assertRaises(ValueError):
            self.edit("log", plan=PLAN, date="9999-12-31")
        self.assertEqual(self.entries(), [])
        self.assertEqual([p["date"] for p in server.state(self.db)["plans"]], ["9999-12-31"])
