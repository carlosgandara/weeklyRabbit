import csv
from contextlib import closing
from datetime import date, datetime, timedelta
from io import StringIO
from zoneinfo import ZoneInfo
from flask import Blueprint, Response, abort, g, render_template, request
from storage import connect

reports = Blueprint("reports", __name__)


@reports.get("/report")
def report():
    today = datetime.now(ZoneInfo(g.user["zone"])).date()
    period = request.args.get("period","week")
    first = today - timedelta(days=today.weekday())
    last = first + timedelta(days=6)
    if period == "month":
        first = today.replace(day=1)
        last = (first+timedelta(days=32)).replace(day=1)-timedelta(days=1)
    elif period == "year":
        first, last = date(today.year,1,1), date(today.year,12,31)
    elif period == "custom":
        try:
            first, last = (date.fromisoformat(request.args[k]) for k in ("start","end"))
        except ValueError:
            abort(400)
        if first > last or (last-first).days > 3660:
            abort(400, "Choose a range of up to ten years.")
    with closing(connect()) as db, db:
        rows = db.execute("""SELECT a.name,a.unit,l.amount,l.day,l.performed_day
                    FROM goals a JOIN logs l ON a.id=l.goal
                    WHERE a.owner=? AND l.day BETWEEN ? AND ?
                    ORDER BY l.day,l.id LIMIT 20001""",(g.uid,str(first),str(last))).fetchall()
    if len(rows)>20000:
        abort(400,"Select a shorter date range.")
    if "csv" in request.args:
        out = StringIO()
        writer = csv.writer(out)
        writer.writerow(["Goal","Unit","Amount","Performed","Applied","Time zone"])
        for r in rows:
            name = r["name"]
            if name.lstrip().startswith(("=","+","-","@")):
                name = "'" + name
            writer.writerow([name,r["unit"],r["amount"]/100,r["performed_day"] or r["day"],
                             r["day"],g.user["zone"]])
        return Response(out.getvalue(),mimetype="text/csv",headers={
            "Content-Disposition": "attachment; filename=weekly-rabbit.csv"})
    totals = {}
    for r in rows:
        key = r["name"],r["unit"]
        totals[key] = totals.get(key,0)+r["amount"]
    return render_template("report.html",period=period,first=first,last=last,totals=totals)
