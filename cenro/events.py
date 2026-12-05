"""cenro/events.py  (replaces the old file)

Event approvals page.  New compared with the old file are marked  # NEW.
"""
from flask import abort, flash, g, redirect, render_template, request, url_for

from shared.db import db
from shared.models import CENRO, Event
from shared.services import today_local
from shared.web import login_required

STATUSES = ("pending", "approved", "rejected")
FILTERS = STATUSES + ("all",)                                   # NEW: "All" button


def register_event_approvals(app):
    @app.get("/event-approvals")
    @login_required(roles=(CENRO,))
    def event_approvals():
        status = request.args.get("status", "pending")
        if status not in FILTERS:
            status = "pending"
        counts = {s: Event.query.filter_by(status=s).count() for s in STATUSES}
        counts["all"] = sum(counts.values())
        query = Event.query if status == "all" else Event.query.filter_by(status=status)
        rows = query.order_by(Event.event_date, Event.id).all()
        wanted_id = request.args.get("id", type=int)
        selected = next((e for e in rows if e.id == wanted_id), None) or (rows[0] if rows else None)
        return render_template("event_approvals.html", status=status, counts=counts,
                               rows=rows, selected=selected, today=today_local())

    @app.post("/event-approvals/<int:event_id>/review")
    @login_required(roles=(CENRO,))
    def review_event(event_id):
        event = db.get_or_404(Event, event_id)
        action = request.form.get("action")
        note = (request.form.get("note") or "").strip()[:255] or None
        view = request.form.get("view")                                 # NEW: stay on the same tab
        if view not in FILTERS:
            view = "pending"

        if event.status != "pending":
            flash("That event was already decided.", "error")
        elif action == "approve":
            if event.event_date < today_local():
                flash("Cannot approve: the event date has already passed.", "error")
            else:
                event.status, event.review_note, event.reviewed_by = "approved", note, g.user.id
                db.session.commit()
                flash("Event approved. Residents will be able to see it.", "ok")
        elif action == "reject":
            if not note:
                flash("Write a short reason so the organizer knows why.", "error")
            else:
                event.status, event.review_note, event.reviewed_by = "rejected", note, g.user.id
                db.session.commit()
                flash("Event rejected. The organizer can see your reason.", "ok")
        elif action == "changes":                                        # NEW: "Request changes"
            # There is no "changes requested" status in the database, so the event stays
            # pending and the note is saved as the CENRO note. The page shows it as
            # "Changes requested" until it is approved or rejected.
            if not note:
                flash("Write what the organizer should change.", "error")
            else:
                event.review_note, event.reviewed_by = note, g.user.id
                db.session.commit()
                flash("Changes requested. The organizer can see your note.", "ok")
        else:
            abort(400)
        return redirect(url_for("event_approvals", status=view, id=event.id))
