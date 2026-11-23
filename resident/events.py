from flask import abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import func

from shared.db import db
from shared.models import RESIDENT, Event, EventInterest
from shared.services import today_local
from shared.web import login_required


def register_events(app):
    @app.get("/events")
    @login_required(roles=(RESIDENT,))
    def events():
        scope = "mine" if request.args.get("scope") == "mine" else "all"
        rows = (Event.query.filter(Event.status == "approved", Event.event_date >= today_local())
                .order_by(Event.event_date, Event.id).all())
        if scope == "mine":
            rows = [e for e in rows if e.barangay_id in (None, g.user.barangay_id)]
        mine = {i.event_id for i in EventInterest.query.filter_by(user_id=g.user.id).all()}
        counts = dict(db.session.query(EventInterest.event_id, func.count(EventInterest.id))
                      .group_by(EventInterest.event_id).all())
        return render_template("events.html", rows=rows, mine=mine, counts=counts, scope=scope)

    @app.post("/events/<int:event_id>/interest")
    @login_required(roles=(RESIDENT,))
    def toggle_interest(event_id):
        event = db.get_or_404(Event, event_id)
        if event.status != "approved":
            abort(404)
        existing = EventInterest.query.filter_by(event_id=event.id, user_id=g.user.id).first()
        if existing:
            db.session.delete(existing)
            flash("Removed your interest.", "ok")
        else:
            db.session.add(EventInterest(event_id=event.id, user_id=g.user.id))
            flash("Marked as interested. The organizer can see your name.", "ok")
        db.session.commit()
        return redirect(url_for("events", scope="mine" if request.form.get("scope") == "mine" else None))