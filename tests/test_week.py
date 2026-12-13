import tempfile
import secrets
import re
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import app
from storage import setup, verify


class WeeklyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config = patch.dict(app.app.config, DATABASE=Path(tmp.name)/"test.db", TESTING=True)
        config.start()
        self.addCleanup(config.stop)
        clock = patch("app.local_today")
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.clock.return_value = date(2026, 12, 13)
        context = app.app.app_context()
        context.push()
        self.addCleanup(context.pop)
        setup()
        from contextlib import closing
        with closing(app.connect()) as db, db:
            db.execute("INSERT INTO users(email,password,accepted,policy) VALUES('a@example.invalid','-',0,'2026-12-13')")
            for name, unit, target in [("Practice kicks","count",100000),("Visit Mom","hours",300),("Make $1,000","dollars",100000)]:
                db.execute("INSERT INTO goals(owner,name,unit,target,start,repeats) VALUES(1,?,?,?,'2026-12-07',1)", (name,unit,target))
        self.client = app.app.test_client()
        with self.client.session_transaction() as session:
            session["csrf_token"]="fixture"
        import auth
        from models import db, LoginSession
        auth.record_policy_acceptance(1)
        db.session.add(LoginSession(id="a"*32,user_id=1,refresh_digest=auth.digest("secret"),expires_at=auth.utcnow()+auth.REFRESH_AGE))
        db.session.commit()
        self.client.set_cookie("refresh_token","a"*32+".secret")
        self.assertEqual(self.client.get("/").status_code, 200)
        with self.client.session_transaction() as session:
            self.token = session["csrf_token"]

    def post(self, path="/", **data):
        if data.get("action") == "log":
            data.setdefault("entry_id",secrets.token_hex(16))
        return self.client.post(path, data=dict(token=self.token, **data)).status_code

    def test_visit_retry_and_progress(self):
        self.assertEqual(self.post("/week", action="create", name="Gym", unit="visits", target=2),303)
        def form():
            page = self.client.get("/").get_data(as_text=True)
            dialog = page.split('<dialog id="log4"')[1].split("</dialog>")[0]
            return re.search(r'name="entry_id" value="([0-9a-f]+)"',dialog)[1]
        request = dict(action="log",id=4,day="2026-12-13",amount=1,entry_id=form())
        for _ in range(2):
            self.assertEqual(self.post(**request),303)
        page = self.client.get("/").get_data(as_text=True)
        self.assertEqual(page.count("1 of 2 visits"),2)
        self.assertNotIn("Goal complete!",page)
        from contextlib import closing
        with closing(app.connect()) as db:
            self.assertEqual(tuple(db.execute("SELECT count(*),sum(amount) FROM logs WHERE goal=4").fetchone()),(1,100))
        request["entry_id"]=form()
        self.assertEqual(self.post(**request),303)
        self.assertIn(b"2 of 2 visits",self.client.get("/").data)
        self.assertEqual(self.post(action="log",id=1,day="2026-12-13",amount=100),303)
        self.assertIn(b"100 of 1,000",self.client.get("/").data)

    def test_week(self):
        self.assertEqual(self.post(action="log", id=1, day="2026-12-07", amount=650), 303)
        self.assertEqual(self.post("/week", action="create", name="Wash car", unit="once"), 303)
        for code in (303, 409):
            self.assertEqual(self.post(action="log", id=4, day="2026-12-13"), code)
        self.assertIn(b"1 of 4", self.client.get("/week").data)
        self.clock.return_value = date(2026, 12, 14)
        verify()
        page = self.client.get("/week").data
        self.assertIn(b"0 of 3", page)
        self.assertNotIn(b"650 <span>of 1,000", page)
        self.assertIn(b"650 <span>of 1,000", self.client.get("/?week=2026-12-07", follow_redirects=True).data)

    def test_validation_and_undo(self):
        self.assertEqual(self.client.post("/").status_code, 400)
        for value in ("0", "-10", "1.123", "NaN"):
            self.assertEqual(self.post(action="log", id=3, day="2026-12-13", amount=value), 400)
        self.assertEqual(self.post(action="log", id=3, day="2026-12-14", amount=10), 400)
        self.assertEqual(self.post(action="log", id=3, day="2026-12-13", amount="99.95"), 303)
        self.assertIn(b"$900.05 left", self.client.get("/week").data)
        self.assertEqual(self.post(action="undo", id=1), 303)
        self.assertIn(b"$1,000 left", self.client.get("/week").data)

    def test_journal(self):
        for value in (10, 15):
            self.assertEqual(self.post(action="log", id=1, day="2026-12-13", amount=value), 303)
        cards = self.client.get("/week").data
        journal = self.client.get("/journal").data
        self.assertNotIn(b"<table>", cards)
        self.assertNotIn(b"Undo", cards)
        self.assertNotIn(b"<article", journal)
        self.assertIn(b"<td>25</td>", journal)
        self.assertLess(journal.index(b"Mon<br>"), journal.index(b"Sun<br>"))
        response = self.client.post("/journal", data=dict(token=self.token, action="undo", id=1))
        self.assertTrue(response.location.startswith("/journal?week="))

    def test_dashboard(self):
        page = self.client.get("/").data
        self.assertIn(b"Tap a goal to log", page)
        self.assertIn(b"+30 min", page)
        self.assertNotIn(b"<article", page)
        result = self.client.post("/?week=2026-12-07", data=dict(
            token=self.token, entry_id=secrets.token_hex(16), action="log", id=2, day="2026-12-13", amount="0.5"),
            follow_redirects=True)
        self.assertIn(b"Entry saved", result.data)
        self.assertIn(b"0.5 of 3 hr", result.data)
        self.assertIn(b"0.5 hr", self.client.get("/journal").data)


    def test_goal_setup(self):
        for path in ("/", "/journal"):
            self.assertNotIn(b"Add goal", self.client.get(path).data)
        page = self.client.get("/week").data
        self.assertIn(b"<h1>Goals</h1>", page)
        self.assertIn(b"Add goal", page)
        self.assertNotIn(b'aria-label="Log progress"', page)
        self.assertEqual(self.post("/week", action="create", name="Read pages", unit="count", target=50), 303)
        self.assertIn(b"0 of 50", self.client.get("/").data)

        self.assertNotIn(b'name="label"', page)
        self.assertEqual(self.post(action="log", id=4, day="2026-12-13", amount=15), 303)
        self.assertIn(b"15 of 50", self.client.get("/").data)
        self.assertIn(b"15 <span>of 50", self.client.get("/week").data)
        self.assertNotIn(b"15 count", self.client.get("/journal").data)

    def test_legacy_counts(self):
        self.assertEqual(self.post("/week", action="create", name="Gym", unit="sets", target=3), 400)
        from contextlib import closing
        with closing(app.connect()) as db, db:
            db.execute("UPDATE goals SET unit='kicks' WHERE id=1")
        verify()
        self.assertEqual(self.post(action="log", id=1, day="2026-12-13", amount=30), 303)
        self.assertIn(b"30 kicks", self.client.get("/journal").data)

    def test_measurement_choices(self):
        page = self.client.get("/week").get_data(as_text=True)
        self.assertEqual(page.split('name="unit"')[1].split("</select>")[0].count("<option "), 7)
        for label in ("Count", "Hours", "Dollars", "Pages", "Visits", "Times", "Checkbox"):
            self.assertIn(f">{label}</option>", page)
        for goal_id, unit in enumerate(("pages", "visits", "times"), 4):
            self.assertEqual(self.post("/week", action="create", name="Test", unit=unit, target=7), 303)
            self.assertEqual(self.post(action="log", id=goal_id, day="2026-12-13", amount=2), 303)
            self.assertIn(f"2 of 7 {unit}".encode(), self.client.get("/").data)
            self.assertIn(f"2 {unit}".encode(), self.client.get("/journal").data)

    def test_whole_targets_and_unit_specific_logs(self):
        self.assertIn(b'min="1" step="1"', self.client.get("/week").data)
        for unit in ("count", "pages", "visits", "times", "hours", "dollars"):
            for target in ("0.01", "1.5", "0"):
                self.assertEqual(self.post("/week", action="create", name="Test",
                                           unit=unit, target=target), 400)
        for goal_id, unit in enumerate(("count", "pages", "visits", "times"), 4):
            self.assertEqual(self.post("/week", action="create", name="Test",
                                       unit=unit, target=1), 303)
            for value in ("0.01", "1.5"):
                self.assertEqual(self.post(action="log", id=goal_id, day="2026-12-13",
                                           amount=value), 400)
            self.assertEqual(self.post(action="log", id=goal_id, day="2026-12-13", amount=1), 303)
        page = self.client.get("/").data
        self.assertEqual(page.count(b'step="1" min="1"'), 5)
        self.assertEqual(page.count(b'step="0.01" min="0.01"'), 2)

    def test_journal_progress_and_celebration(self):
        def log(goal_id, value):
            return self.client.post("/", data=dict(token=self.token, entry_id=secrets.token_hex(16), action="log",
                id=goal_id, amount=value, day="2026-12-13"), follow_redirects=True).data
        effect = b'class="confetti"'
        self.assertIn(b'class="confetti entry-burst"', log(2, 1))
        self.assertIn(b"1 / 3 hr", self.client.get("/journal").data)
        self.assertIn(effect, log(2, 2))
        self.assertNotIn(b"confetti", self.client.get("/").data)
        self.assertIn(b'class="confetti entry-burst"', log(2, 1))
        self.assertIn(effect, log(3, 1200))
        self.assertIn(b"$1,200 / $1,000", self.client.get("/journal").data)
        self.assertEqual(self.post("/week", action="create", name="Wash car", unit="once"), 303)
        self.assertIn(effect, log(4, 1))
        self.assertIn(b"Done", self.client.get("/journal").data)

    def test_accomplishments(self):
        journal = self.client.get("/journal").data
        self.assertNotIn(b"stadium.png", journal)
        self.assertIn(b'href="/accomplishments"', journal)
        wins = self.client.get("/accomplishments").data
        self.assertIn(b"stadium.png", wins)
        self.assertNotIn(b"<table>", wins)
        self.assertNotIn(b"Add goal", wins)
        self.assertEqual(wins.count(b'aria-current="page"'), 1)

        self.assertEqual(self.post(action="log", id=2, day="2026-12-13", amount=4), 303)
        page = self.client.get("/accomplishments").data
        self.assertIn(b"You are here", page)
        self.assertIn(b"1 of 3 goals completed", page)
        self.clock.return_value = date(2026, 12, 14)
        page = self.client.get("/accomplishments").data
        self.assertIn(b"0 of 3 goals completed", page)
        self.assertIn(b"Week of Dec 07, 2026", page)
        self.assertIn(b"<b>4 hr</b>", page)
        self.assertNotIn(b"You are here", self.client.get("/accomplishments?week=2026-12-07").data)
        self.clock.return_value = date(2027, 1, 11)
        self.assertNotIn(b"Week of Dec 07", self.client.get("/accomplishments").data)

    def test_scheduled_hours(self):
        fields = dict(action="create", name="Treadmill", unit="hours", target="0.5", repeat="on")
        self.assertEqual(self.post("/week", weekday=["7"], **fields), 400)
        self.assertEqual(self.post("/week", weekday=["0","1"], **fields), 303)
        verify()
        self.assertIn(b"Mon, Tue", self.client.get("/week").data)
        self.assertIn(b"30 min", self.client.get("/journal").data)
        self.assertEqual(self.post(action="log", id=4, day="2026-12-09", amount=1), 400)
        self.assertEqual(self.post(action="log", id=4, day="2026-12-07", amount=1), 303)
        self.assertIn(b"0.5 hr / 1 hr", self.client.get("/journal").data)
        self.assertIn(b"1 / 2 days complete", self.client.get("/").data)
        self.assertNotIn(b"Treadmill", self.client.get("/accomplishments").data)
        self.assertEqual(self.post(action="log", id=4, day="2026-12-08", amount="0.5"), 303)
        self.assertIn(b"Treadmill", self.client.get("/accomplishments").data)
        self.clock.return_value = date(2026, 12, 14)
        self.assertIn(b"0 / 2 days complete", self.client.get("/").data)
        self.assertIn(b"Treadmill", self.client.get("/accomplishments").data)
        self.client.post("/journal?week=2026-12-07", data=dict(token=self.token, action="undo", id=2))
        self.assertNotIn(b"Treadmill", self.client.get("/accomplishments").data)

    def test_scheduled_checkbox(self):
        self.assertEqual(self.post("/week", action="create", name="Walk", unit="once", weekday=["0","1"]), 303)
        for day, status in [(7,303),(7,409),(8,303)]:
            self.assertEqual(self.post(action="log", id=4, day=f"2026-12-{day:02}"), status)
        self.assertIn(b"2 / 2 days complete", self.client.get("/").data)

    def test_early_credit(self):
        self.clock.return_value = date(2026, 12, 7)
        self.assertEqual(self.post("/week", action="create", name="Treadmill", unit="hours",
                                   target="0.5", weekday=["0","1"]), 303)
        page = self.client.get("/").data
        self.assertIn(b'value="2026-12-07" selected', page)
        self.assertIn(b"Early", page)
        self.assertIn(b"finish-rabbit.png", page)
        for day in ("2026-12-07", "2026-12-08"):
            self.assertEqual(self.post(action="log", id=4, day=day, amount="0.5"), 303)
        self.assertIn(b"2 / 2 days complete", self.client.get("/").data)
        self.assertEqual(self.post(action="log", id=2, day="2026-12-08", amount=1), 400)
        self.assertEqual(self.post(action="log", id=4, day="2026-12-14", amount=1), 400)
        self.assertEqual(self.post(action="log", id=4, day="2026-12-09", amount=1), 400)
        self.clock.return_value = date(2026, 12, 8)
        journal = self.client.get("/journal").data
        self.assertIn(b"Performed 2026-12-07", journal)
        self.assertIn(b"Applied to 2026-12-08", journal)
        self.assertEqual(self.post("/journal", action="undo", id=2), 303)
        self.assertIn(b"1 / 2 days complete", self.client.get("/").data)

    def test_future_only_checkbox(self):
        self.clock.return_value = date(2026, 12, 7)
        self.assertEqual(self.post("/week", action="create", name="Walk", unit="once", weekday=["1"]), 303)
        self.assertIn(b'value="2026-12-08" selected', self.client.get("/").data)
        for status in (303, 409):
            self.assertEqual(self.post(action="log", id=4, day="2026-12-08"), status)
