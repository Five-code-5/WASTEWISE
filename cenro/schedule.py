from flask import flash, g, redirect, render_template, request, url_for

from shared.db import db
from shared.models import CENRO, STATUS_LABELS, WEEKDAYS, Barangay, Schedule
from shared.web import login_required


def register_schedule(app):
    @app.route("/schedule", methods=["GET", "POST"])
    @login_required(roles=(CENRO,))
    def schedule():
        barangays = Barangay.query.order_by(Barangay.name).all()

        if request.method == "POST":
            barangay_id = request.form.get("barangay_id", type=int)
            weekday = request.form.get("weekday", type=int)
            status = request.form.get("status")
            problem = None
            if not db.session.get(Barangay, barangay_id or 0):
                problem = "Choose a barangay."
            elif weekday is None or not 0 <= weekday <= 6:
                problem = "Choose a pickup day."
            elif status not in STATUS_LABELS:
                problem = "Choose a status."

            if problem:
                flash(problem, "error")
            else:
                row = Schedule.query.filter_by(barangay_id=barangay_id, weekday=weekday).first()
                if row is None:
                    row = Schedule(barangay_id=barangay_id, weekday=weekday)
                    db.session.add(row)
                row.time_note = (request.form.get("time_note") or "").strip()[:120] or None
                row.collects = (request.form.get("collects") or "").strip()[:300] or None
                row.status = status
                row.status_note = (request.form.get("status_note") or "").strip()[:255] or None
                row.memo_ref = (request.form.get("memo_ref") or "").strip()[:80] or None
                row.updated_by = g.user.id
                db.session.commit()
                flash("Schedule saved. Residents of that barangay will see it.", "ok")
            return redirect(url_for("schedule"))

        rows = (Schedule.query.join(Barangay)
                .order_by(Barangay.name, Schedule.weekday).all())
        editing = db.session.get(Schedule, request.args.get("edit", type=int) or 0)
        return render_template("schedule.html", rows=rows, barangays=barangays,
                               weekdays=WEEKDAYS, statuses=STATUS_LABELS, editing=editing)

    @app.post("/schedule/<int:schedule_id>/delete")
    @login_required(roles=(CENRO,))
    def delete_schedule(schedule_id):
        row = db.get_or_404(Schedule, schedule_id)
        db.session.delete(row)
        db.session.commit()
        flash("Schedule removed.", "ok")
        return redirect(url_for("schedule"))