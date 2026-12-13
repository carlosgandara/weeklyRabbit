"""Bounded, account-specific SQLite snapshots with signed restore previews."""
from contextlib import closing
import hashlib
import hmac
import json
import sqlite3
import time

from flask import Blueprint, Response, abort, current_app, g, render_template, request, session
from storage import connect, lock

backups = Blueprint("backups", __name__)
LIMIT = 25000


def signature(data):
    key = current_app.secret_key.encode()
    return hmac.new(key, str(g.uid).encode()+b":"+data, "sha256").hexdigest()


def snapshot(db):
    goals = db.execute("""SELECT g.id,g.name,g.unit,g.target,g.start,g.repeats,g.until_day,
                    g.archived,g.color,g.position,s.weekdays FROM goals g
                    LEFT JOIN schedules s ON s.goal=g.id WHERE g.owner=? ORDER BY g.id LIMIT ?""",
                    (g.uid,LIMIT+1)).fetchall()
    logs = db.execute("""SELECT l.goal,l.day,l.amount,l.performed_day FROM logs l
                    JOIN goals g ON l.goal=g.id WHERE g.owner=? ORDER BY l.id LIMIT ?""",
                    (g.uid,LIMIT+1)).fetchall()
    if len(goals)>LIMIT or len(logs)>LIMIT:
        abort(413,"Backup exceeds the online restore limit.")
    return json.dumps([[list(row) for row in records] for records in (goals,logs)],
                      separators=(",",":"),ensure_ascii=False).encode()


@backups.get("/backup")
def backup():
    with closing(connect()) as db, db:
        lock(db)
        data = snapshot(db)
    with closing(sqlite3.connect(":memory:")) as target:
        target.execute("CREATE TABLE weekly_rabbit_v1(payload BLOB NOT NULL, signature TEXT NOT NULL)")
        target.execute("INSERT INTO weekly_rabbit_v1 VALUES(?,?)",(data,signature(data)))
        target.commit()
        payload = target.serialize()
    if len(payload)>7500000:
        abort(413,"Backup exceeds the online restore limit.")
    session["backup"] = [signature(data), int(time.time())]
    return Response(payload, mimetype="application/vnd.sqlite3", headers={
        "Content-Disposition":"attachment; filename=weekly-rabbit.sqlite"})


def read_snapshot(file):
    try:
        with closing(sqlite3.connect(":memory:")) as source:
            source.deserialize(file.read())
            source.execute("PRAGMA trusted_schema=OFF")
            source.execute("PRAGMA query_only=ON")
            source.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,8000000)
            source.set_progress_handler(lambda: 1,50000)
            if not source.execute("""SELECT 1 FROM sqlite_master WHERE type='table'
                                  AND name='weekly_rabbit_v1' AND sql LIKE 'CREATE TABLE %'""").fetchone():
                abort(400)
            data, stamp = source.execute("SELECT payload,signature FROM weekly_rabbit_v1 LIMIT 1").fetchone()
            if not isinstance(data,bytes) or not hmac.compare_digest(signature(data),stamp):
                abort(400,"Use an unmodified backup from this account.")
            return data
    except (TypeError, ValueError,sqlite3.Error):
        abort(400,"Invalid Weekly Rabbit backup.")


@backups.route("/import",methods=["GET","POST"])
def restore():
    if request.method=="GET":
        return render_template("restore.html")
    data = read_snapshot(request.files["file"])
    goals, logs = json.loads(data)
    if request.form.get("action") != "replace":
        session.pop("backup",None)
        session["preview"] = signature(data)
        return render_template("restore.html",preview=True,goals=len(goals),logs=len(logs))
    if session.get("preview") != signature(data) or request.form.get("agree")!="on":
        abort(400,"Preview this file first.")
    with closing(connect()) as db, db:
        lock(db)
        stamp, ts = session.get("backup",["",0])
        if time.time()-ts>900 or stamp!=signature(snapshot(db)):
            abort(409,"Download a fresh backup and retry within 15 minutes.")
        db.execute("DELETE FROM goals WHERE owner=?",(g.uid,))
        ids={}
        for old,*values,days in goals:
            new=db.execute("""INSERT INTO goals(owner,name,unit,target,start,repeats,until_day,
                           archived,color,position) VALUES(?,?,?,?,?,?,?,?,?,?) RETURNING id""",
                           (g.uid,*values)).fetchone()[0]
            ids[old]=new
            if days:
                db.execute("INSERT INTO schedules VALUES(?,?)",(new,days))
        for old,*values in logs:
            db.execute("INSERT INTO logs(goal,day,amount,performed_day) VALUES(?,?,?,?)",
                       (ids[old],*values))
    session.pop("preview",None)
    session.pop("backup",None)
    return render_template("restore.html",complete=True)
