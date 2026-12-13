import csv
from contextlib import closing
from datetime import date, datetime, timedelta
from io import StringIO
from flask import Blueprint, Response, abort, g, render_template, request
from storage import connect

reports = Blueprint("reports", __name__)


@reports.get("/report")
def report():
    today = datetime.now(g.zone).date()
    zone_label = g.user["zone"]
    zone_args = {"tz": getattr(g.zone, "key", None)}
    period = request.args.get("period", "weekly")
    period = {"week":"weekly", "month":"monthly", "year":"yearly"}.get(period, period)
    try:
        if period == "custom":
            first = datetime.strptime(request.args.get("start", ""), "%Y-%m-%d").date()
            last = datetime.strptime(request.args.get("end", ""), "%Y-%m-%d").date()
        elif period == "yearly":
            first, last = today.replace(month=1, day=1), today.replace(month=12, day=31)
        elif period == "monthly":
            first = today.replace(day=1)
            last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        else:
            period = "weekly"
            first = today - timedelta(days=today.weekday())
            last = first + timedelta(days=6)
        if first > last or (last-first).days > 3660:
            raise ValueError
    except (ValueError, OverflowError):
        return render_template("time_report.html", period="custom", first=request.args.get("start", ""),
                               last=request.args.get("end", ""), zone_label=zone_label, zone_args=zone_args,
                               error="Choose a valid range of up to ten years. The end must be on or after the start."), 400

    with closing(connect()) as db, db:
        rows = db.execute("""SELECT a.name,a.unit,l.amount,l.day,l.performed_day
                    FROM goals a JOIN logs l ON a.id=l.goal
                    WHERE a.owner=? AND l.day BETWEEN ? AND ?
                    ORDER BY l.day,l.id LIMIT 20001""",(g.uid,str(first),str(last))).fetchall()
    if len(rows)>20000:
        abort(400,"Select a shorter date range.")
    if "csv" in request.args or request.args.get("format") == "csv":
        out = StringIO()
        writer = csv.writer(out)
        writer.writerow(["Goal","Unit","Amount","Performed","Applied","Time zone"])
        for r in rows:
            name = r["name"]
            if name.startswith(("\t","\r","\n")) or name.lstrip().startswith(("=","+","-","@")):
                name = "'" + name
            writer.writerow([name,r["unit"],r["amount"]/100,r["performed_day"] or r["day"],
                             r["day"],g.user["zone"]])
        return Response(out.getvalue(),mimetype="text/csv",headers={
            "Content-Disposition": "attachment; filename=weekly-rabbit.csv"})
    groups = {}
    for row in rows:
        totals = groups.setdefault(row["unit"], {})
        totals[row["name"]] = totals.get(row["name"], 0) + row["amount"]
    return render_template("time_report.html", period=period, first=first, last=last,
                           zone_label=zone_label, zone_args=zone_args, count=len(rows),
                           groups=[chart_for(unit, totals) for unit, totals in sorted(groups.items())],
                           mode="Goal report")


def chart_for(unit, totals):
    ranked = sorted(totals.items(), key=lambda row: (-row[1], row[0].casefold()))
    total = sum(totals.values())
    palette = ("#78354f", "#236962", "#ba6334", "#62508b", "#396686", "#9b4667", "#707246", "#74655e")
    rows, chart, offset = [], [], 0
    for index, (name, amount) in enumerate(ranked):
        share = amount / total * 100 if total else 0
        color = palette[min(index, len(palette) - 1)]
        rows.append((name, amount, share, color))
        if share and index < len(palette) - 1:
            chart.append((color, share, offset))
            offset += share
    if total and len(rows) >= len(palette):
        chart.append((palette[-1], sum(row[2] for row in rows[len(palette) - 1:]), offset))
    return unit, total, rows, chart
