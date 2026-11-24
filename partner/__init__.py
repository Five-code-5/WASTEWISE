from flask import Flask, g, render_template

from shared.db import init_db
from shared.models import JUNKSHOP, YOUTH, Event, EventInterest, PictureNotice
from shared.services import now_local, today_local
from shared.profile import register_profile
from shared.web import STATIC_DIR, login_required, register_web

from .events import interest_counts, register_events
from .listing import get_listing, register_listing
from .notices import register_notices
from .participants import register_participants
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
    JUNKSHOP: [
        ("Home", "dashboard"),
        ("My Listing", "listing"),
        ("Materials", "materials"),
        ("Notices", "notices"),
        ("Clean-up events", "events"),
        ("Profile", "profile"),
    ],
}


def create_app():
    app = Flask(__name__, static_folder=str(STATIC_DIR))
    init_db(app)
    register_web(
        app, key="partner", roles=(YOUTH, JUNKSHOP), brand="Waste Wise",
        theme={"default": "green", YOUTH: "yellow", JUNKSHOP: "orange"},
        portal_label={"default": "Youth Dep. and Junk shop", YOUTH: "Youth Dep.", JUNKSHOP: "Junk shop"},
        home_endpoint="dashboard", nav=NAV,
        portal_roles={"icydo": YOUTH, "junkshop": JUNKSHOP})
    register_events(app)
    register_signup(app)
    register_participants(app)
    register_notices(app)
    register_listing(app)
    register_profile(app, (YOUTH, JUNKSHOP))

    @app.get("/")
    @login_required(roles=(YOUTH, JUNKSHOP))
    def dashboard():
        if g.user.role == YOUTH:
            today = today_local()
            mine = Event.query.filter_by(proposer_id=g.user.id)
            stats = {
                "upcoming": mine.filter(Event.status == "approved", Event.event_date >= today).count(),
                "pending": mine.filter_by(status="pending").count(),
                "interested": EventInterest.query.join(Event).filter(Event.proposer_id == g.user.id).count(),
            }
            upcoming = (mine.filter(Event.status != "rejected", Event.event_date >= today)
                        .order_by(Event.event_date).limit(5).all())
            return render_template("dashboard_youth.html", stats=stats, upcoming=upcoming,
                                   counts=interest_counts())
        latest = PictureNotice.query.order_by(PictureNotice.created_at.desc()).limit(3).all()
        today = today_local()
        return render_template("dashboard_junkshop.html", latest=latest, lst=get_listing(g.user),
                               now=now_local(), today=today, permit=g.user.permit_state(today))

    return app