from flask import Flask, g, render_template

from shared.db import init_db
from shared.models import JUNKSHOP, YOUTH, Event, PictureNotice
from shared.services import today_local
from shared.profile import register_profile
from shared.web import STATIC_DIR, login_required, register_web

from .events import register_events
from .notices import register_notices
from .participants import register_participants
from .signup import register_signup

# Menus by role. A page only shows once it exists.
NAV = {
    "default": [],
    YOUTH: [
        ("Dashboard", "dashboard"),
        ("Create event", "create_event"),
        ("My events", "my_events"),
        ("Participants", "participants"),
        ("Profile", "profile"),
    ],
    JUNKSHOP: [
        ("Dashboard", "dashboard"),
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
    register_profile(app, (YOUTH, JUNKSHOP))

    @app.get("/")
    @login_required(roles=(YOUTH, JUNKSHOP))
    def dashboard():
        if g.user.role == YOUTH:
            mine = Event.query.filter_by(proposer_id=g.user.id)
            stats = {
                "total": mine.count(),
                "pending": mine.filter_by(status="pending").count(),
                "approved": mine.filter_by(status="approved").count(),
            }
            upcoming = (mine.filter_by(status="approved")
                        .filter(Event.event_date >= today_local())
                        .order_by(Event.event_date).limit(5).all())
            return render_template("dashboard_youth.html", stats=stats, upcoming=upcoming)
        latest = PictureNotice.query.order_by(PictureNotice.created_at.desc()).limit(3).all()
        return render_template("dashboard_junkshop.html", latest=latest)

    return app