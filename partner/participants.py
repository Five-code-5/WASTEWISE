from flask import g, render_template, request

from shared.models import YOUTH, Event, EventInterest
from shared.web import login_required


def register_participants(app):
    @app.get("/participants")
    @login_required(roles=(YOUTH,))
    def participants():
        events = (Event.query.filter_by(proposer_id=g.user.id, status="approved")
                  .order_by(Event.event_date.desc()).all())
        wanted = request.args.get("event", type=int)
        sel = next((e for e in events if e.id == wanted), events[0] if events else None)
        people = (EventInterest.query.filter_by(event_id=sel.id)
                  .order_by(EventInterest.created_at).all() if sel else [])
        return render_template("participants.html", events=events, sel=sel, people=people)
