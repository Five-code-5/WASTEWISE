from datetime import timedelta

from flask import Flask, g, render_template
from sqlalchemy import func

from shared.db import db, init_db
from shared.models import JUNKSHOP, YOUTH, Event, EventInterest, utcnow
from shared.services import today_local
from shared.profile import register_profile, register_switches
from shared.web import STATIC_DIR, login_required, register_web

from .events import interest_counts, register_events
from .listing import register_listing
from .notices import register_notices
from .participants import register_participants
from .shop import register_shop, shop_home
from .signup import register_signup

# Menus by role. A page only shows once it exists.
NAV = {
    "default": [],
    YOUTH: [
        ("Home", "dashboard"),
        ("Create Event", "create_event"),
        ("My Events", "my_events"),
        ("Participants", "participants"),
        ("Profile", "profile"),
    ],
    JUNKSHOP: [   # the first five are the top bar of the design, the rest go under "More"
        ("Home", "dashboard"),
        ("My Listing", "listing"),
        ("Materials", "materials"),
        ("Verification", "verification"),
        ("Profile", "profile"),
        ("Notices", "notices"),
    ],
}


def time_ago(when):
    secs = int((utcnow() - when).total_seconds())
    if secs < 3600:
        return f"{max(secs // 60, 1)} min ago"
    if secs < 86400:
        hours = secs // 3600
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = secs // 86400
    return "Yesterday" if days == 1 else f"{days} days ago"


def org_notifications(user):
    """Built from existing tables. There is no notifications table yet."""
    items = []
    since = utcnow() - timedelta(days=7)
    rows = (db.session.query(Event.title, func.count(EventInterest.id), func.max(EventInterest.created_at))
            .join(EventInterest, EventInterest.event_id == Event.id)
            .filter(Event.proposer_id == user.id, EventInterest.created_at >= since)
            .group_by(Event.id, Event.title)
            .order_by(func.max(EventInterest.created_at).desc())
            .limit(3).all())
    for title, total, last in rows:
        items.append({"kind": "interest", "title": f"{total} resident{'s are' if total != 1 else ' is'} interested",
                      "text": title, "when": time_ago(last)})
    reviewed = (Event.query.filter(Event.proposer_id == user.id, Event.status.in_(("approved", "rejected")))
                .order_by(Event.id.desc()).limit(3).all())
    for e in reviewed:
        if e.status == "approved":
            items.append({"kind": "approved", "title": "Event approved by CENRO", "text": e.title, "when": None})
        else:
            note = f"CENRO note: {e.review_note}" if e.review_note else e.title
            items.append({"kind": "changes", "title": "Event needs changes", "text": note, "when": None})
    return items[:4]


def create_app():
    app = Flask(__name__, static_folder=str(STATIC_DIR))
    init_db(app)
    register_web(
        app, key="partner", roles=(YOUTH, JUNKSHOP), brand="WasteWise",
        theme={"default": "green", YOUTH: "yellow", JUNKSHOP: "orange"},
        portal_label={"default": "Organization and Junk shop", YOUTH: "Organization", JUNKSHOP: "Junk shop"},
        home_endpoint="dashboard", nav=NAV,
        portal_roles={"icydo": YOUTH, "junkshop": JUNKSHOP})
    register_events(app)
    register_signup(app)
    register_participants(app)
    register_notices(app)
    register_listing(app)
    register_profile(app, (YOUTH, JUNKSHOP), templates={YOUTH: "profile_org.html", JUNKSHOP: "profile_shop.html"})
    register_shop(app)
    register_switches(app, (JUNKSHOP,), ("listing.open_now", "listing.buying", "listing.listed",
                                         "notify_verification", "notify_listing"))

    @app.get("/")
    @login_required(roles=(YOUTH, JUNKSHOP))
    def dashboard():
        if g.user.role == YOUTH:
            today = today_local()
            week_ago = utcnow() - timedelta(days=7)
            month_start = today.replace(day=1)
            mine = Event.query.filter_by(proposer_id=g.user.id)
            stats = {
                "upcoming": mine.filter(Event.status == "approved", Event.event_date >= today).count(),
                "pending": mine.filter_by(status="pending").count(),
                "interested": EventInterest.query.join(Event).filter(Event.proposer_id == g.user.id).count(),
            }
            deltas = {
                "upcoming": mine.filter(Event.status == "approved", Event.event_date >= today,
                                        Event.event_date >= month_start,
                                        Event.created_at >= utcnow().replace(day=1, hour=0, minute=0, second=0)).count(),
                "pending": mine.filter(Event.status == "pending", Event.created_at >= week_ago).count(),
                "interested": EventInterest.query.join(Event).filter(
                    Event.proposer_id == g.user.id, EventInterest.created_at >= week_ago).count(),
            }
            upcoming = (mine.filter(Event.status != "rejected", Event.event_date >= today)
                        .order_by(Event.event_date).limit(4).all())
            return render_template("dashboard_org.html", stats=stats, deltas=deltas, upcoming=upcoming,
                                   counts=interest_counts(), notifications=org_notifications(g.user))
        return shop_home()

    return app
