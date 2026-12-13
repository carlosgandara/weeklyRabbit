
from contextlib import closing
import secrets
import sqlite3
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.secret_key = secrets.token_bytes(32)
app.config["DATABASE"] = Path(__file__).with_name("weekly.db")
units = {
    "count": "Count",
    "hours": "Hours",
    "dollars": "Dollars",
    "pages": "Pages",
    "visits": "Visits",
    "times": "Times",
    "once": "Checkbox",
}


@app.template_filter()
def quick_amounts(goal):
    if goal["unit"] == "hours":
        return (0.25, 0.5, 1)
    if goal["unit"] == "dollars":
        return (25, 50, 100)
    if goal["target"] >= 100000:
        return (50, 100, 200)
    if goal["target"] >= 5000:
        return (5, 10, 20)
    return (1, 2, 3)



def monday(day):
    return day - timedelta(days=day.weekday())


def connect():
    db = sqlite3.connect(app.config["DATABASE"])
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def initialize():
    with closing(connect()) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS goals(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, unit TEXT NOT NULL,
          target INTEGER NOT NULL CHECK(target>0), start TEXT NOT NULL, repeats INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS schedules(
          goal INTEGER PRIMARY KEY REFERENCES goals(id), weekdays TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS logs(
          id INTEGER PRIMARY KEY, goal INTEGER NOT NULL REFERENCES goals(id),
          day TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
          created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS by_day ON logs(day, goal);
        """)
        db.execute("BEGIN IMMEDIATE")
        if "performed_day" not in {r["name"] for r in db.execute("PRAGMA table_info(logs)")}:
            db.execute("ALTER TABLE logs ADD COLUMN performed_day TEXT")
        if not db.execute("SELECT 1 FROM goals LIMIT 1").fetchone():
            db.executemany("INSERT INTO goals(name,unit,target,start,repeats) VALUES(?,?,?,?,1)",
                           [(name, unit, target, monday(date.today()).isoformat()) for name, unit, target in
                            [("Practice kicks", "count", 100000), ("Visit Mom", "hours", 300),
                             ("Make $1,000", "dollars", 100000)]])


def parse_day(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        abort(400)


@app.template_filter()
def log_step(unit):
    return "0.01" if unit in ("hours", "dollars") else "1"


def amount(field, unit, scheduled=False):
    if unit == "once":
        return 100
    raw = request.form.get(field, "")
    try:
        n = Decimal(raw)
        if not n.is_finite() or not 0 < n <= 1000000000 or n.as_tuple().exponent < -2:
            abort(400)
        if (log_step(unit) == "1" or (field == "target" and not (scheduled and unit == "hours"))) and n != n.to_integral_value():
            abort(400)
        return int(n * 100)
    except InvalidOperation:
        abort(400)


@app.template_filter()
def fmt(n, unit):
    value = f"{n / 100:,.2f}".rstrip("0").rstrip(".")
    if unit == "count":
        return value
    if unit == "dollars":
        return "$" + value
    if unit == "once":
        return "Done" if n else "Open"
    return value + " " + ("hr" if unit == "hours" else unit)


@app.template_filter()
def duration(n):
    minutes = n * 60 / 100
    hours, minutes = divmod(minutes, 60)
    parts = [f"{int(hours)} hr"] if hours else []
    if minutes or not parts:
        parts.append(f"{minutes:g} min")
    return " ".join(parts)


def weekly_progress(db, week, today):
    days = [week + timedelta(days=i) for i in range(7)]
    daily = {(r["goal"], r["day"]): r["total"] for r in db.execute("""
        SELECT goal, day, sum(amount) AS total FROM logs
        WHERE day BETWEEN ? AND ? GROUP BY goal, day
    """, (str(week), str(days[-1])))}
    goals = []
    for row in db.execute("""
        SELECT g.*, s.weekdays FROM goals g LEFT JOIN schedules s ON s.goal=g.id
        WHERE g.start=? OR (g.start<? AND g.repeats=1) ORDER BY g.id
    """, (str(week), str(week))):
        g = dict(row)
        scheduled = [days[int(i)] for i in g["weekdays"] or ""]
        target = g["target"]
        values = {d: daily.get((g["id"], str(d)), 0) for d in scheduled or days}
        # Extra work stays in the journal but cannot fill another day's target.
        total = sum(min(v, target) if scheduled else v for v in values.values())
        available = [d for d in scheduled if g["unit"] != "once" or values[d] < target]
        default_day = max((d for d in available if d <= today), default=min(available, default=None))
        g.update(default_day=default_day, schedule=scheduled, available=available, per_day=target,
                 target=target * (len(scheduled) or 1), total=total,
                 completed_days=sum(v >= target for v in values.values()),
                 actual=sum(values.values()))
        goals.append(g)
    return goals, daily, days


@app.route("/", methods=["GET", "POST"])
@app.route("/week", methods=["GET", "POST"], endpoint="week")
@app.route("/journal", methods=["GET", "POST"], endpoint="journal")
@app.get("/accomplishments", endpoint="accomplishments")
def home():
    accomplishments = request.endpoint == "accomplishments"
    dashboard = request.endpoint == "home"
    if dashboard and request.method == "GET" and "week" in request.args:
        return redirect(url_for("week", week=request.args["week"]))
    journal = request.endpoint == "journal"
    today = date.today()
    current = monday(today)
    week = monday(parse_day(request.args.get("week", today.isoformat())))
    if week > current or week.year < 1900:
        abort(400)
    end = week + timedelta(days=6)
    token = session.setdefault("token", secrets.token_hex(24))
    with closing(connect()) as db, db:
        if request.method == "POST":
            if request.form.get("token") != token:
                abort(403)
            db.execute("BEGIN IMMEDIATE")
            action = request.form.get("action")
            if action == "create":
                name = request.form.get("name", "").strip()
                unit = request.form.get("unit")
                if unit not in units:
                    abort(400)
                if week != current or not 1 <= len(name) <= 60:
                    abort(400)
                selected = request.form.getlist("weekday")
                if any(d not in tuple("0123456") for d in selected):
                    abort(400)
                schedule = "".join(sorted(set(selected)))
                target = amount("target", unit, bool(schedule))
                goal_id = db.execute("INSERT INTO goals(name,unit,target,start,repeats) VALUES(?,?,?,?,?)",
                                     (name, unit, target, str(week), int("repeat" in request.form))).lastrowid
                if schedule:
                    db.execute("INSERT INTO schedules VALUES(?,?)", (goal_id, schedule))
            elif action == "undo":
                db.execute("DELETE FROM logs WHERE id=? AND day BETWEEN ? AND ?",
                           (request.form["id"], str(week), str(end)))
            elif action == "log":
                day = parse_day(request.form.get("day"))
                goal = db.execute("SELECT g.*, s.weekdays FROM goals g LEFT JOIN schedules s ON s.goal=g.id WHERE g.id=?", (request.form["id"],)).fetchone()
                if not goal or not week <= day <= end or goal["start"] > str(week):
                    abort(400)
                if not goal["repeats"] and goal["start"] != str(week):
                    abort(400)
                if day > today and not goal["weekdays"]:
                    abort(400)
                start_day, end_day = week, end
                if goal["weekdays"]:
                    if str(day.weekday()) not in goal["weekdays"]:
                        abort(400)
                    start_day = end_day = day
                previous_total = db.execute(
                    "SELECT COALESCE(sum(amount),0) FROM logs WHERE goal=? AND day BETWEEN ? AND ?",
                    (goal["id"], str(start_day), str(end_day))).fetchone()[0]
                if goal["unit"] == "once" and previous_total:
                    abort(409)
                entry = amount("amount", goal["unit"])
                db.execute("INSERT INTO logs(goal,day,amount,performed_day) VALUES(?,?,?,?)",
                           (goal["id"], str(day), entry, str(min(today, day))))
                session["notice"] = {
                    "name": goal["name"] + (day.strftime(" · %a") if goal["weekdays"] else ""),
                    "completed": previous_total < goal["target"] <= previous_total + entry,
                }
            else:
                abort(400)
            if dashboard:
                return redirect("/", 303)
            return redirect(url_for(request.endpoint, week=str(week)), 303)
        goals, daily, days = weekly_progress(db, week, today)
        logs, history = [], {}
        if accomplishments:
            for offset in range(1, 5):
                start = week - timedelta(weeks=offset)
                past, _, _ = weekly_progress(db, start, today)
                wins = [g for g in past if g["total"] >= g["target"]]
                if wins:
                    history[start] = wins
        if journal:
            logs = db.execute("""SELECT l.*,g.name,g.unit FROM logs l JOIN goals g ON g.id=l.goal
                                WHERE day BETWEEN ? AND ? ORDER BY COALESCE(l.performed_day,l.day) DESC,l.id DESC LIMIT 100""",
                              (str(week), str(end))).fetchall()
    return render_template("index.html", goals=goals, dashboard=dashboard, journal=journal, daily=daily, history=history, accomplishments=accomplishments,
                           days=days,
                           today=today, logs=logs, token=token, units=units,
                           week=week, end=end, last=min(today,end), current=current,
                           previous=week-timedelta(days=7), following=week+timedelta(days=7),
                           done=sum(g["total"] >= g["target"] for g in goals))


if __name__ == "__main__":
    initialize()
    app.run(host="127.0.0.1", port=5178)

