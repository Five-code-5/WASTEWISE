from collections import defaultdict

from flask import g, render_template

from shared.models import YOUTH, Event, EventInterest
from shared.web import login_required


def register_participants(app):
    @app.get("/participants")
    @login_required(roles=(YOUTH,))
    def participants():
        events = (Event.query.filter_by(proposer_id=g.user.id, status="approved")
                  .order_by(Event.event_date.desc()).all())
        by_event = defaultdict(list)
        ids = [e.id for e in events]
        if ids:
            interests = (EventInterest.query.filter(EventInterest.event_id.in_(ids))
                         .order_by(EventInterest.created_at).all())
            for i in interests:
                by_event[i.event_id].append(i)
        return render_template("participants.html", events=events, by_event=by_event)