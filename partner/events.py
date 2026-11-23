from datetime import datetime

from flask import flash, g, redirect, render_template, request, url_for

from shared.db import db
from shared.models import YOUTH, Barangay, Event
from shared.services import today_local
from shared.web import login_required


def register_events(app):
    @app.route("/events/new", methods=["GET", "POST"])
    @login_required(roles=(YOUTH,))
    def create_event():
        barangays = Barangay.query.order_by(Barangay.name).all()
        today = today_local()

        if request.method == "POST":
            title = (request.form.get("title") or "").strip()
            description = (request.form.get("description") or "").strip()
            place = (request.form.get("place") or "").strip()
            time_note = (request.form.get("time_note") or "").strip()[:80] or None
            barangay = db.session.get(Barangay, request.form.get("barangay_id", type=int) or 0)
            try:
                event_date = datetime.strptime(request.form.get("event_date") or "", "%Y-%m-%d").date()
            except ValueError:
                event_date = None

            problem = None
            if not title:
                problem = "Give the event a title."
            elif not place:
                problem = "Where will it happen?"
            elif event_date is None:
                problem = "Choose the event date."
            elif event_date < today:
                problem = "The event date can't be in the past."

            if problem:
                flash(problem, "error")
            else:
                db.session.add(Event(
                    title=title[:120], description=description[:2000] or None, place=place[:160],
                    barangay_id=barangay.id if barangay else None, event_date=event_date,
                    time_note=time_note, status="pending", proposer_id=g.user.id))
                db.session.commit()
                flash("Event sent to CENRO for approval.", "ok")
                return redirect(url_for("my_events"))
        return render_template("event_form.html", barangays=barangays, today=today,
                               form=request.form)

    @app.get("/events")
    @login_required(roles=(YOUTH,))
    def my_events():
        rows = (Event.query.filter_by(proposer_id=g.user.id)
                .order_by(Event.created_at.desc()).all())
        return render_template("my_events.html", rows=rows)

    @app.post("/events/<int:event_id>/delete")
    @login_required(roles=(YOUTH,))
    def delete_event(event_id):
        event = db.get_or_404(Event, event_id)
        if event.proposer_id != g.user.id or event.status != "pending":
            flash("Only your own events that are still waiting can be withdrawn.", "error")
        else:
            db.session.delete(event)
            db.session.commit()
            flash("Event withdrawn.", "ok")
        return redirect(url_for("my_events"))