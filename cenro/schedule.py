"""cenro/schedule.py  (replaces the old file)

The Collection schedules page.  The database still keeps ONE ROW PER BARANGAY PER DAY.
The page shows one line per barangay (days joined) and saves several days at once.
Things that are new compared with the old file are marked  # NEW.
"""
from flask import flash, g, redirect, render_template, request, url_for

from shared.db import db
from shared.models import CENRO, STATUS_LABELS, Barangay, Schedule
from shared.web import login_required

from .schedule_helpers import (CHIP_ORDER, DAY_SHORT, group_schedules, is_valid_pair, format_window,    # NEW
                               page_numbers, paginate, parse_window, time_options)


def _blank_form():
    return {"barangay_id": None, "days": set(), "t_from": "", "t_to": "", "status": "on_schedule",
            "notes": "", "memo": "", "collects": "Residual waste", "editing": False}


def register_schedule(app):
    @app.route("/schedule", methods=["GET", "POST"])
    @login_required(roles=(CENRO,))
    def schedule():
        barangays = Barangay.query.order_by(Barangay.name).all()
        options = time_options()
        form = _blank_form()

        if request.method == "POST":
            editing_id = request.form.get("editing_barangay", type=int)                    # NEW
            barangay_id = request.form.get("barangay_id", type=int)
            days = {d for d in request.form.getlist("weekdays", type=int) if 0 <= d <= 6}  # NEW: several days
            t_from = request.form.get("time_from", "")
            t_to = request.form.get("time_to", "")
            status = request.form.get("status") or "on_schedule"
            notes = (request.form.get("notes") or "").strip()[:255]
            memo = (request.form.get("memo_ref") or "").strip()[:80]
            collects = (request.form.get("collects") or "").strip()[:300] or "Residual waste"

            form.update({"barangay_id": barangay_id, "days": days, "t_from": t_from, "t_to": t_to,
                         "status": status, "notes": notes, "memo": memo, "collects": collects,
                         "editing": bool(editing_id)})

            problem = None
            if not db.session.get(Barangay, barangay_id or 0):
                problem = "Choose a barangay."
            elif not days:
                problem = "Choose at least one collection day."
            elif (t_from or t_to) and not is_valid_pair(t_from, t_to, options):
                problem = "Choose a start time and an end time that is later than the start."
            elif status not in STATUS_LABELS:
                problem = "Choose a status."

            if problem:
                flash(problem, "error")          # the page is shown again with what you typed (no redirect)
            else:
                window = format_window(t_from, t_to) if t_from else None
                existing = {r.weekday: r for r in Schedule.query.filter_by(barangay_id=barangay_id)}
                for day in days:
                    row = existing.get(day)
                    if row is None:
                        row = Schedule(barangay_id=barangay_id, weekday=day)
                        db.session.add(row)
                    row.time_note = window
                    row.collects = collects
                    row.status = status
                    row.status_note = notes or None
                    row.memo_ref = memo or None
                    row.updated_by = g.user.id
                if editing_id == barangay_id:    # editing: days that were un-ticked are removed
                    for day, row in existing.items():
                        if day not in days:
                            db.session.delete(row)
                db.session.commit()
                flash("Schedule saved. Residents of that barangay will see it.", "ok")
                return redirect(url_for("schedule"))

        # ----- list on the left (filters + paging) -----
        selected_barangay = request.args.get("barangay", type=int)
        status_filter = request.args.get("status")
        query = Schedule.query.join(Barangay)
        if selected_barangay:
            query = query.filter(Schedule.barangay_id == selected_barangay)
        all_groups = group_schedules(query.order_by(Barangay.name, Schedule.weekday).all(), status_filter)
        groups, page, pages = paginate(all_groups, request.args.get("page", type=int))

        # ----- "edit" fills the form with the barangay's current days -----
        edit_id = request.args.get("edit", type=int)
        if request.method == "GET" and edit_id:
            rows = Schedule.query.filter_by(barangay_id=edit_id).order_by(Schedule.weekday).all()
            if rows:
                t_from, t_to = parse_window(rows[0].time_note)
                form.update({"barangay_id": edit_id, "days": {r.weekday for r in rows},
                             "t_from": t_from, "t_to": t_to, "status": rows[0].status,
                             "notes": next((r.status_note for r in rows if r.status_note), ""),
                             "memo": next((r.memo_ref for r in rows if r.memo_ref), ""),
                             "collects": next((r.collects for r in rows if r.collects), "Residual waste"),
                             "editing": True})

        return render_template("schedule.html", groups=groups, total=len(all_groups), page=page, pages=pages,
                               page_list=page_numbers(page, pages), barangays=barangays, options=options,
                               form=form, statuses=STATUS_LABELS, chip_order=CHIP_ORDER, day_short=DAY_SHORT,
                               selected_barangay=selected_barangay, status_filter=status_filter)

    # NEW: remove ALL days of one barangay (the red X on a row)
    @app.post("/schedule/barangay/<int:barangay_id>/delete")
    @login_required(roles=(CENRO,))
    def delete_barangay_schedule(barangay_id):
        Schedule.query.filter_by(barangay_id=barangay_id).delete()
        db.session.commit()
        flash("Schedule removed.", "ok")
        return redirect(url_for("schedule"))

    # kept from the old file, in case another page still uses it
    @app.post("/schedule/<int:schedule_id>/delete")
    @login_required(roles=(CENRO,))
    def delete_schedule(schedule_id):
        row = db.get_or_404(Schedule, schedule_id)
        db.session.delete(row)
        db.session.commit()
        flash("Schedule removed.", "ok")
        return redirect(url_for("schedule"))
