from contextlib import closing
import secrets
import time
from hashlib import sha256
import os
from datetime import datetime
from flask import g as context
from storage import connect, lock, verify
from accounts import accounts
from auth import install_auth, login, csrf_token
from models import db as orm
from sqlalchemy.pool import NullPool
from manage import manage, COLORS
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from flask import send_from_directory, Flask, abort, redirect, render_template, request, session, url_for

from config import load_local, database_uri
from backup import backups
from reports import reports

load_local()
app = Flask(__name__)
app.jinja_env.globals["new_entry_id"] = lambda: secrets.token_hex(16)
production = os.getenv("REQUIRE_EXISTING_DATABASE") == "1"
if production:
    missing = [key for key in ("DATABASE_URL", "SECRET_KEY") if not os.getenv(key, "").strip()]
    if missing:
        raise RuntimeError("Missing service variables: " + ", ".join(missing))
    if len(os.environ["SECRET_KEY"].strip()) < 32:
        raise RuntimeError("SECRET_KEY must contain at least 32 characters")
app.config.update(DATABASE=os.getenv("DATABASE_URL","accounts.db"),
                  SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
                  SESSION_COOKIE_SECURE=production, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_NAME="weekly_rabbit", MAX_CONTENT_LENGTH=8388608,
                  PERMANENT_SESSION_LIFETIME=timedelta(days=7))
pg = app.config["DATABASE"].startswith(("postgres://", "postgresql://"))
options = dict(poolclass=NullPool, hide_parameters=True)
if pg:
    options["execution_options"] = {"schema_translate_map": {None: "weekly_rabbit"}}
else:
    options["creator"] = connect
app.config.update(
    SQLALCHEMY_DATABASE_URI=database_uri(app.config["DATABASE"] if pg else None), SQLALCHEMY_ENGINE_OPTIONS=options,
    COOKIE_SECURE=production, JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY") or app.secret_key,
    BASE_URL=os.getenv("BASE_URL", "http://127.0.0.1:5178").rstrip("/"),
    EMAIL_FROM=os.getenv("EMAIL_FROM"), BREVO_API_KEY=os.getenv("BREVO_API_KEY"),
    MAIL_ENABLED=os.getenv("ENABLE_EMAIL") == "1" and bool(os.getenv("BREVO_API_KEY") and os.getenv("EMAIL_FROM")),
    NEON_AUTH_LINKING=os.getenv("ENABLE_GOOGLE") == "1" and bool(os.getenv("NEON_AUTH_BASE_URL")),
    NEON_AUTH_BASE_URL=os.getenv("NEON_AUTH_BASE_URL", ""),
    POLICY_OPERATOR=os.getenv("POLICY_OPERATOR","CG Group"), POLICY_CONTACT=os.getenv("EMAIL_FROM",""))
orm.init_app(app)
install_auth(app)
app.add_url_rule("/account/login", "auth.login", login, methods=["GET","POST"])
app.register_blueprint(accounts)
app.register_blueprint(backups)
app.register_blueprint(reports)
if production:
    with app.app_context():
        try:
            verify()
        except Exception as error:
            code = getattr(error, "pgcode", None)
            if code in ("42P01", "3F000"):
                reason = "Weekly Rabbit tables missing. Verify the database name and schema."
            elif code == "42501":
                reason = "The database role lacks required permissions."
            else:
                reason = "Check DATABASE_URL, connectivity and the initialized schema."
            raise RuntimeError(f"Storage check failed ({type(error).__name__}). {reason}") from None


@app.get("/static/schedule.js", endpoint="static_schedule")
def schedule_script():
    return send_from_directory("frontend","schedule.js")


@app.get("/health")
def health():
    verify()
    return {"ok": True}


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
    owner = context.uid
    days = [week + timedelta(days=i) for i in range(7)]
    daily = {(r["goal"], r["day"]): r["total"] for r in db.execute("""
        SELECT goal, day, sum(amount) AS total FROM logs JOIN goals ON goals.id=logs.goal
        WHERE owner=? AND day BETWEEN ? AND ? GROUP BY goal, day
    """, (owner, str(week), str(days[-1])))}
    goals = []
    for row in db.execute("""
        SELECT g.*, s.weekdays FROM goals g LEFT JOIN schedules s ON s.goal=g.id
        WHERE g.owner=? AND (g.start=? OR (g.start<? AND g.repeats=1))
          AND (g.until_day IS NULL OR g.until_day>?) AND (g.archived IS NULL OR g.archived>?)
        ORDER BY g.position,g.id
    """, (owner, str(week), str(week), str(week), str(week))):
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


def claim_entry(db, goal_id):
    """Claim a form once under the account lock, in the same transaction as its log."""
    entry = request.form.get("entry_id", "")
    if len(entry) != 32 or any(ch not in "0123456789abcdef" for ch in entry):
        abort(400, "Reload your dashboard and try again.")
    digest = sha256(f"{context.uid}:{goal_id}:{entry}".encode()).hexdigest()
    now = int(time.time())
    # Reserve a namespace for short-lived receipts in the existing attempts table.
    if secrets.randbelow(16) == 0:
        db.execute("""DELETE FROM attempts WHERE bucket IN
                      (SELECT bucket FROM attempts WHERE bucket LIKE ? AND expires < ? LIMIT 64)""",
                   ("entry:%", now))
    key = "entry:" + digest
    return db.execute("""INSERT INTO attempts(bucket,hits,expires) VALUES(?,1,?)
                        ON CONFLICT(bucket) DO NOTHING RETURNING bucket""",
                      (key, now + 86400)).fetchone() is not None


def local_today():
    return datetime.now(context.zone).date()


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
    today = local_today()
    current = monday(today)
    week = monday(parse_day(request.args.get("week", today.isoformat())))
    if week > current or week.year < 1900:
        abort(400)
    end = week + timedelta(days=6)
    token = csrf_token()
    with closing(connect()) as db, db:
        if request.method == "POST":
            if request.form.get("token") != token:
                abort(403)
            lock(db)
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
                goal_id = db.execute("INSERT INTO goals(owner,name,unit,target,start,repeats) VALUES(?,?,?,?,?,?) RETURNING id",
                                     (context.uid, name, unit, target, str(week), int("repeat" in request.form))).fetchone()[0]
                if schedule:
                    db.execute("INSERT INTO schedules VALUES(?,?)", (goal_id, schedule))
            elif action in ("edit", "archive", "restore", "up", "down"):
                if week != current:
                    abort(400)
                manage(db, action, week, amount)
            elif action == "edit-entry":
                row = db.execute("""SELECT g.unit FROM logs l JOIN goals g ON l.goal=g.id
                     WHERE l.id=? AND g.owner=? AND l.day BETWEEN ? AND ?""",
                     (request.form["id"],context.uid,str(week),str(end))).fetchone()
                if not row or row["unit"] == "once":
                    abort(404)
                db.execute("UPDATE logs SET amount=? WHERE id=?",
                           (amount("amount",row["unit"]),request.form["id"]))
            elif action == "undo":
                db.execute("DELETE FROM logs WHERE id=? AND day BETWEEN ? AND ? AND goal IN (SELECT id FROM goals WHERE owner=?)",
                           (request.form["id"], str(week), str(end), context.uid))
            elif action == "log":
                day = parse_day(request.form.get("day"))
                goal = db.execute("SELECT g.*, s.weekdays FROM goals g LEFT JOIN schedules s ON s.goal=g.id WHERE g.id=? AND g.owner=? AND (until_day IS NULL OR until_day>?) AND (archived IS NULL OR archived>?)", (request.form["id"],context.uid,str(week),str(week))).fetchone()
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
                entry = amount("amount", goal["unit"])
                if not claim_entry(db, goal["id"]):
                    return redirect("/" if dashboard else url_for(request.endpoint, week=str(week)), 303)
                previous_total = db.execute(
                    "SELECT COALESCE(sum(amount),0) FROM logs WHERE goal=? AND day BETWEEN ? AND ?",
                    (goal["id"], str(start_day), str(end_day))).fetchone()[0]
                if goal["unit"] == "once" and previous_total:
                    abort(409)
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
        archived = []
        if request.endpoint == "week" and week == current:
            archived = db.execute("SELECT id,name FROM goals WHERE owner=? AND archived IS NOT NULL AND until_day IS NULL ORDER BY id DESC", (context.uid,)).fetchall()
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
                                WHERE g.owner=? AND day BETWEEN ? AND ? ORDER BY COALESCE(l.performed_day,l.day) DESC,l.id DESC LIMIT 100""",
                              (context.uid, str(week), str(end))).fetchall()
    return render_template("index.html", goals=goals, dashboard=dashboard, journal=journal, daily=daily, history=history, accomplishments=accomplishments,
                           days=days, archived=archived, colors=COLORS,
                           today=today, logs=logs, token=token, units=units,
                           week=week, end=end, last=min(today,end), current=current,
                           previous=week-timedelta(days=7), following=week+timedelta(days=7),
                           done=sum(g["total"] >= g["target"] for g in goals))


if __name__ == "__main__":
    with app.app_context():
        verify()
    app.run(host="127.0.0.1", port=5178)
