import calendar

from flask import flash, g, redirect, render_template, request, url_for

from shared.db import db
from shared.models import RESIDENT, Barangay, Schedule
from shared.services import get_prefs, month_grid, today_local, upcoming_pickups
from shared.web import login_required


def parse_month(value, today):
    try:
        year, month = (int(x) for x in (value or "").split("-"))
        if 1 <= month <= 12 and 2000 <= year <= 2100:
            return year, month
    except ValueError:
        pass
    return today.year, today.month


def shift(year, month, delta):
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def register_pages(app):
    @app.get("/schedule")
    @login_required(roles=(RESIDENT,))
    def schedule():
        today = today_local()
        year, month = parse_month(request.args.get("month"), today)
        rows = (Schedule.query.filter_by(barangay_id=g.user.barangay_id)
                .order_by(Schedule.weekday).all())
        prev_y, prev_m = shift(year, month, -1)
        next_y, next_m = shift(year, month, 1)
        return render_template(
            "schedule.html",
            weeks=month_grid(rows, year, month, today),
            month_label=f"{calendar.month_name[month]} {year}",
            prev_month=f"{prev_y}-{prev_m:02d}",
            next_month=f"{next_y}-{next_m:02d}",
            upcoming=upcoming_pickups(rows, 4, today),
            prefs=get_prefs(g.user),
            has_rows=bool(rows),
        )

    @app.post("/schedule/reminders")
    @login_required(roles=(RESIDENT,))
    def save_reminders():
        prefs = get_prefs(g.user)
        prefs.remind_day_before = request.form.get("remind_day_before") == "on"
        prefs.notify_delays = request.form.get("notify_delays") == "on"
        prefs.notify_events = request.form.get("notify_events") == "on"
        db.session.commit()
        flash("Reminder settings saved.", "ok")
        return redirect(url_for("schedule"))

    @app.route("/profile", methods=["GET", "POST"])
    @login_required(roles=(RESIDENT,))
    def profile():
        barangays = Barangay.query.order_by(Barangay.name).all()
        if request.method == "POST":
            if request.form.get("action") == "password":
                current = request.form.get("current") or ""
                new = request.form.get("new") or ""
                if not g.user.check_password(current):
                    flash("Your current password is wrong.", "error")
                elif len(new) < 8:
                    flash("New password must be at least 8 characters.", "error")
                elif new != request.form.get("confirm"):
                    flash("The two new passwords don't match.", "error")
                else:
                    g.user.set_password(new)
                    db.session.commit()
                    flash("Password changed.", "ok")
            else:
                name = (request.form.get("name") or "").strip()
                barangay_id = request.form.get("barangay_id", type=int)
                if not name:
                    flash("Name cannot be empty.", "error")
                elif not db.session.get(Barangay, barangay_id or 0):
                    flash("Choose your barangay.", "error")
                else:
                    g.user.name = name
                    g.user.phone = (request.form.get("phone") or "").strip() or None
                    g.user.barangay_id = barangay_id
                    db.session.commit()
                    flash("Profile saved.", "ok")
            return redirect(url_for("profile"))
        return render_template("profile.html", barangays=barangays)
    