from flask import g, render_template, request

from shared.models import YOUTH, Event, EventInterest, User
from shared.services import today_local
from shared.web import login_required

PER_PAGE = 10


def register_participants(app):
    @app.get("/participants")
    @login_required(roles=(YOUTH,))
    def participants():
        """Residents who marked 'I'm interested' on this organization's approved events."""
        today = today_local()
        events = (Event.query.filter_by(proposer_id=g.user.id, status="approved")
                  .order_by(Event.event_date.desc()).all())

        selected = None
        wanted = request.args.get("event", type=int)
        if wanted:
            selected = next((e for e in events if e.id == wanted), None)
        if selected is None and events:
            # Default to the next upcoming event, or the most recent one when none is upcoming.
            upcoming = [e for e in events if e.event_date >= today]
            selected = min(upcoming, key=lambda e: e.event_date) if upcoming else events[0]

        rows, total, pages, page = [], 0, 1, 1
        if selected:
            query = (EventInterest.query.filter_by(event_id=selected.id)
                     .join(User, EventInterest.user_id == User.id)
                     .order_by(EventInterest.created_at.desc()))
            total = query.count()
            pages = max(1, -(-total // PER_PAGE))
            page = min(max(request.args.get("page", 1, type=int), 1), pages)
            rows = query.offset((page - 1) * PER_PAGE).limit(PER_PAGE).all()
        return render_template("participants.html", events=events, selected=selected, rows=rows,
                               total=total, page=page, pages=pages)
