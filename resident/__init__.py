from flask import Flask, abort, g, redirect, render_template, request, url_for

from shared.db import db, init_db
from shared.models import RESIDENT, Barangay, Event, EventInterest, Schedule, ShopListing
from shared.profile import register_switches
from shared.services import get_prefs, next_pickup, now_local, today_local
from shared.web import STATIC_DIR, login_required, register_web

from .events import register_events
from .pages import junkshops_for, register_pages
from .signup import register_signup

# (label, page name). A page only shows in the menu once it exists.
NAV = [
    ("Home", "dashboard"),
    ("Schedule", "schedule"),
    ("Events", "events"),
    ("Junk Shops", "junkshops"),
    ("Profile", "profile"),
]
SWITCHES = ("remind_day_before", "remind_same_day", "notify_events")


def short_date(d):
    return d.strftime("%a, %b ") + str(d.day)


def reminders(user, prefs, nxt, events):
    """The Reminders card / bell. Built from existing data (there is no notifications table)."""
    items = []
    if nxt and nxt["status"] != "on_schedule" and prefs.notify_delays:
        items.append({"kind": "event", "icon": "info", "title": f"Collection {nxt['status_label'].lower()}",
                      "text": nxt["status_note"] or "Check the schedule for updates.", "href": url_for("schedule")})
    if nxt and prefs.remind_day_before:
        items.append({"kind": "leaf", "icon": "leaf", "title": "Segregate your waste before collection",
                      "text": f"Reminder · Collection on {short_date(nxt['date'])}", "href": url_for("schedule")})
    if events and prefs.notify_events:
        e = events[0]
        items.append({"kind": "event", "icon": "megaphone", "title": f"Event invitation: {e.title}",
                      "text": f"{short_date(e.event_date)} · {e.place}", "href": url_for("events") + f"#ev-{e.id}"})
    shop = (junkshops_for(user).filter(ShopListing.updated_at.isnot(None))
            .order_by(None).order_by(ShopListing.updated_at.desc()).first())
    if shop:
        took = [m.material.lower() for m in shop.shop_materials if m.accepted][:2]
        items.append({"kind": "shop", "icon": "store", "title": f"{shop.org_name or shop.name} updated its listing",
                      "text": ("Now accepting " + " and ".join(took)) if took else "See their hours and materials",
                      "href": url_for("junkshops", shop=shop.id)})
    return items[:3]


def create_app():
    app = Flask(__name__, static_folder=str(STATIC_DIR))
    init_db(app)
    register_web(app, key="resident", roles=(RESIDENT,), theme="green", brand="WasteWise",
                 portal_label="Resident", home_endpoint="dashboard", nav=NAV)
    register_signup(app)
    register_pages(app)
    register_events(app)
    register_switches(app, (RESIDENT,), SWITCHES)

    @app.context_processor
    def page_extras():
        # the "Barangay: ..." picker on most pages, and the number on the bell
        extras = {"barangays": lambda: Barangay.query.order_by(Barangay.name).all()}
        user = getattr(g, "user", None)
        if user is not None and request.endpoint != "dashboard":
            rows = Schedule.query.filter_by(barangay_id=user.barangay_id).all()
            events = (Event.query.filter(Event.status == "approved", Event.event_date >= today_local())
                      .order_by(Event.event_date, Event.id).limit(1).all())
            extras["bell_count"] = len(reminders(user, get_prefs(user), next_pickup(rows), events))
        return extras

    @app.post("/barangay")
    @login_required(roles=(RESIDENT,))
    def set_barangay():
        barangay = db.session.get(Barangay, request.form.get("barangay_id", type=int) or 0)
        if barangay is None:
            abort(400)
        g.user.barangay_id = barangay.id
        db.session.commit()
        nxt = request.form.get("next") or ""
        return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("dashboard"))

    @app.get("/")
    @login_required(roles=(RESIDENT,))
    def dashboard():
        rows = (Schedule.query.filter_by(barangay_id=g.user.barangay_id)
                .order_by(Schedule.weekday).all())
        nxt = next_pickup(rows)
        prefs = get_prefs(g.user)
        upcoming_events = (Event.query.filter(Event.status == "approved",
                                              Event.event_date >= today_local())
                           .order_by(Event.event_date, Event.id).limit(3).all())
        mine = {i.event_id for i in EventInterest.query.filter_by(user_id=g.user.id).all()}
        items = reminders(g.user, prefs, nxt, upcoming_events)
        return render_template("dashboard.html", nxt=nxt, prefs=prefs, upcoming_events=upcoming_events,
                               mine=mine, shops=junkshops_for(g.user).limit(3).all(), now=now_local(),
                               reminders=items, bell_count=len(items))

    return app
