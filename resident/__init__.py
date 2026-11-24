from flask import Flask, g, render_template

from shared.db import init_db
from shared.models import RESIDENT, Event, EventInterest, Schedule
from shared.services import get_prefs, next_pickup, today_local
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


def create_app():
    app = Flask(__name__, static_folder=str(STATIC_DIR))
    init_db(app)
    register_web(app, key="resident", roles=(RESIDENT,), theme="green", brand="Waste Wise",
                 portal_label="Resident", home_endpoint="dashboard", nav=NAV)
    register_signup(app)
    register_pages(app)
    register_events(app)

    @app.get("/")
    @login_required(roles=(RESIDENT,))
    def dashboard():
        rows = (Schedule.query.filter_by(barangay_id=g.user.barangay_id)
                .order_by(Schedule.weekday).all())
        upcoming_events = (Event.query.filter(Event.status == "approved",
                                              Event.event_date >= today_local())
                           .order_by(Event.event_date, Event.id).limit(3).all())
        mine = {i.event_id for i in EventInterest.query.filter_by(user_id=g.user.id).all()}
        return render_template("dashboard.html", rows=rows, nxt=next_pickup(rows),
                               prefs=get_prefs(g.user), upcoming_events=upcoming_events,
                               mine=mine, shops=junkshops_for(g.user).limit(3).all())

    return app