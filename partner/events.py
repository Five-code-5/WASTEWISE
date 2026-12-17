from datetime import datetime

from flask import flash, g, redirect, render_template, request, url_for
from sqlalchemy import func

from shared.db import db
from shared.models import MATERIALS, YOUTH, Barangay, Event, EventInterest
from shared.services import today_local
from shared.web import login_required

FILTERS = {"all": "All", "pending": "Pending approval", "approved": "Approved",
           "rejected": "Rejected", "past": "Past"}
PER_PAGE = 8


def interest_counts():
    """{event_id: number of residents interested}"""
    return dict(db.session.query(EventInterest.event_id, func.count(EventInterest.id))
                .group_by(EventInterest.event_id).all())


def _parse_12h(text):
    try:
        return datetime.strptime(text or "", "%I:%M %p")
    except ValueError:
        return None


def pretty_time(raw):
    """The time picker sends 24-hour text like 07:00. Store it as 7:00 AM. Other text is kept as typed."""
    try:
        return datetime.strptime(raw, "%H:%M").strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return raw


def to_picker_time(stored):
    """Stored '7:00 AM' -> '07:00' for the time picker. Text that is not a time gives ''."""
    parsed = _parse_12h(stored)
    return parsed.strftime("%H:%M") if parsed else ""


def read_event_form(form, today, keep_time=None):
    """Reads and checks the event form. Returns (fields, problem). problem is None when all is fine."""
    title = (form.get("title") or "").strip()
    description = (form.get("description") or "").strip()
    place = (form.get("place") or "").strip()
    raw_time = (form.get("time_note") or "").strip()
    time_note = pretty_time(raw_time)[:80] or None
    # An older event may hold free text like "morning". Keep it when the picker is left empty.
    if not raw_time and keep_time and _parse_12h(keep_time) is None:
        time_note = keep_time
    barangay = db.session.get(Barangay, form.get("barangay_id", type=int) or 0)
    try:
        event_date = datetime.strptime(form.get("event_date") or "", "%Y-%m-%d").date()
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

    recyclables = form.get("recyclables") if form.get("recyclables") in MATERIALS else None
    fields = {
        "title": title[:120], "description": description[:2000] or None, "place": place[:160],
        "barangay_id": barangay.id if barangay else None, "event_date": event_date, "time_note": time_note,
        "recyclables": recyclables,
        "quantity": ((form.get("quantity") or "").strip()[:60] or None) if recyclables else None,
    }
    return fields, problem


def register_events(app):
    @app.route("/events/new", methods=["GET", "POST"])
    @login_required(roles=(YOUTH,))
    def create_event():
        barangays = Barangay.query.order_by(Barangay.name).all()
        today = today_local()

        if request.method == "POST":
            fields, problem = read_event_form(request.form, today)
            if problem:
                flash(problem, "error")
            else:
                db.session.add(Event(**fields, status="pending", proposer_id=g.user.id))
                db.session.commit()
                flash("Event sent to CENRO for approval.", "ok")
                return redirect(url_for("my_events"))
        return render_template("event_form.html", barangays=barangays, today=today,
                               form=request.form, editing=False, event=None, materials=MATERIALS)

    @app.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
    @login_required(roles=(YOUTH,))
    def edit_event(event_id):
        event = db.get_or_404(Event, event_id)
        today = today_local()
        if event.proposer_id != g.user.id:
            flash("You can only change your own events.", "error")
            return redirect(url_for("my_events"))
        if event.event_date < today:
            flash("Past events can't be changed.", "error")
            return redirect(url_for("my_events"))

        barangays = Barangay.query.order_by(Barangay.name).all()
        if request.method == "POST":
            fields, problem = read_event_form(request.form, today, keep_time=event.time_note)
            if problem:
                flash(problem, "error")
            elif not any(getattr(event, key) != value for key, value in fields.items()):
                flash("Nothing was changed.", "ok")
                return redirect(url_for("my_events"))
            else:
                for key, value in fields.items():
                    setattr(event, key, value)
                if event.status != "pending":
                    # CENRO checks every change to an approved or rejected event again.
                    event.status = "pending"
                    event.review_note = None
                    event.reviewed_by = None
                    flash("Changes sent to CENRO for review.", "ok")
                else:
                    flash("Event updated.", "ok")
                db.session.commit()
                return redirect(url_for("my_events"))
            form = request.form
        else:
            form = {
                "title": event.title, "event_date": event.event_date.isoformat(),
                "time_note": to_picker_time(event.time_note), "place": event.place,
                "barangay_id": str(event.barangay_id or ""), "description": event.description or "",
                "recyclables": event.recyclables or "", "quantity": event.quantity or "",
            }
        return render_template("event_form.html", barangays=barangays, today=today,
                               form=form, editing=True, event=event, materials=MATERIALS)

    @app.get("/events")
    @login_required(roles=(YOUTH,))
    def my_events():
        show = request.args.get("show", "all")
        if show not in FILTERS:
            show = "all"
        today = today_local()
        rows = Event.query.filter_by(proposer_id=g.user.id)
        if show == "past":
            rows = rows.filter(Event.event_date < today)
        elif show != "all":
            rows = rows.filter(Event.status == show, Event.event_date >= today)
        total = rows.count()
        pages = max(1, -(-total // PER_PAGE))
        page = min(max(request.args.get("page", 1, type=int), 1), pages)
        rows = (rows.order_by(Event.created_at.desc())
                .offset((page - 1) * PER_PAGE).limit(PER_PAGE).all())
        return render_template("my_events.html", rows=rows, show=show, filters=FILTERS,
                               counts=interest_counts(), today=today, total=total,
                               page=page, pages=pages)

    @app.post("/events/<int:event_id>/delete")
    @login_required(roles=(YOUTH,))
    def delete_event(event_id):
        event = db.get_or_404(Event, event_id)
        if event.proposer_id != g.user.id:
            flash("You can only delete your own events.", "error")
        else:
            EventInterest.query.filter_by(event_id=event.id).delete()
            db.session.delete(event)
            db.session.commit()
            flash("Event deleted.", "ok")
        return redirect(url_for("my_events"))
