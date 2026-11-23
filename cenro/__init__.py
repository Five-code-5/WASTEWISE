from flask import Flask, render_template

from shared.db import db, init_db
from shared.models import CENRO, JUNKSHOP, RESIDENT, YOUTH, Barangay, Event, Schedule, User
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
    ("Dashboard", "dashboard"),
    ("Schedule", "schedule"),
    ("Event approvals", "event_approvals"),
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
        stats = {
            "residents": User.query.filter_by(role=RESIDENT).count(),
            "junkshops": User.query.filter_by(role=JUNKSHOP, approval="approved").count(),
            "partners": User.query.filter_by(role=YOUTH, approval="approved").count(),
            "barangays": Barangay.query.count(),
            "events_waiting": Event.query.filter_by(status="pending").count(),
        }
        return render_template("dashboard.html", stats=stats)

    return app