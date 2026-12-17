from flask import abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import func

from shared.db import db
from shared.models import RESIDENT, Event, EventInterest
from shared.services import today_local
from shared.web import login_required

SCOPES = {"all": "All", "week": "This week", "interested": "I'm interested", "recyclables": "Recyclables needed"}
SORTS = {"soonest": "Soonest", "newest": "Newest", "popular": "Most interested"}


def register_events(app):
    @app.get("/events")
    @login_required(roles=(RESIDENT,))
    def events():
        scope = request.args.get("scope")
        if scope not in SCOPES:
            scope = "all"
        today = today_local()
        rows = (Event.query.filter(Event.status == "approved", Event.event_date >= today)
                .order_by(Event.event_date, Event.id).all())
        mine = {i.event_id for i in EventInterest.query.filter_by(user_id=g.user.id).all()}
        if scope == "recyclables":
            rows = [e for e in rows if e.recyclables]
        elif scope == "week":
            rows = [e for e in rows if (e.event_date - today).days < 7]
        elif scope == "interested":
            rows = [e for e in rows if e.id in mine]
        counts = dict(db.session.query(EventInterest.event_id, func.count(EventInterest.id))
                      .group_by(EventInterest.event_id).all())
        sort = request.args.get("sort") if request.args.get("sort") in SORTS else "soonest"
        if sort == "newest":
            rows.sort(key=lambda e: e.created_at, reverse=True)
        elif sort == "popular":
            rows.sort(key=lambda e: counts.get(e.id, 0), reverse=True)
        return render_template("events.html", rows=rows, mine=mine, counts=counts, scope=scope,
                               scopes=SCOPES, sort=sort, sorts=SORTS)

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
        if request.form.get("back") == "home":
            return redirect(url_for("dashboard"))
        scope = request.form.get("scope")
        return redirect(url_for("events", scope=scope if scope in SCOPES and scope != "all" else None))