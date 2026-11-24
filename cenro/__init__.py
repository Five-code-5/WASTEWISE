from datetime import timedelta

from flask import Flask, render_template

from shared.db import init_db
from shared.models import CENRO, JUNKSHOP, YOUTH, Barangay, Event, Schedule, User
from shared.profile import register_profile
from shared.services import today_local
from shared.web import STATIC_DIR, login_required, register_web

from .accounts import register_accounts
from .events import register_event_approvals
from .picture_notices import register_picture_notices
from .residents import register_residents
from .schedule import register_schedule

# (label, page name). A page only shows in the menu once it exists.
NAV = [
    ("Home", "dashboard"),
    ("Schedules", "schedule"),
    ("Event Approvals", "event_approvals"),
    ("Picture notices", "picture_notices"),
    ("Residents", "residents"),
    ("Accounts", "accounts"),
    ("Profile", "profile"),
]


def create_app():
    app = Flask(__name__, static_folder=str(STATIC_DIR))
    init_db(app)
    register_web(app, key="cenro", roles=(CENRO,), theme="green", brand="Waste Wise",
                 portal_label="CENRO", home_endpoint="dashboard", nav=NAV)
    register_accounts(app)
    register_schedule(app)
    register_event_approvals(app)
    register_picture_notices(app)
    register_residents(app)
    register_profile(app, (CENRO,))

    @app.get("/")
    @login_required(roles=(CENRO,))
    def dashboard():
        partners = User.role.in_((YOUTH, JUNKSHOP))
        stats = {
            "schedules": Schedule.query.filter(Schedule.status != "cancelled").count(),
            "events_waiting": Event.query.filter_by(status="pending").count(),
            "shops_waiting": User.query.filter_by(role=JUNKSHOP, approval="pending").count(),
            "partners": User.query.filter(partners, User.approval == "approved").count(),
        }
        events = Event.query.filter_by(status="pending").order_by(Event.event_date).limit(4).all()
        accounts = (User.query.filter(partners, User.approval == "pending")
                    .order_by(User.created_at).limit(4).all())
        today = today_local()
        upcoming = sorted(((today + timedelta(days=(s.weekday - today.weekday()) % 7), s)
                           for s in Schedule.query.join(Barangay).all()),
                          key=lambda x: (x[0], x[1].barangay.name))[:4]
        return render_template("dashboard.html", stats=stats, events=events,
                               accounts=accounts, upcoming=upcoming)

    return app