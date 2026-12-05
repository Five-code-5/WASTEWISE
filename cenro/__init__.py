from datetime import datetime, timedelta

from flask import Flask, Response, g, redirect, render_template, session, url_for

from shared.db import init_db
from shared.models import CENRO, JUNKSHOP, YOUTH, Barangay, Event, Schedule, User, utcnow
from shared.profile import register_profile
from shared.services import today_local
from shared.web import STATIC_DIR, login_required, register_web

from .accounts import register_accounts
from .dashboard_data import build_notifications, build_report, build_stats, report_csv   # NEW
from .events import register_event_approvals
from .picture_notices import register_picture_notices
from .profile_extras import read_switches, register_profile_extras                      # NEW
from .residents import register_residents
from .schedule import register_schedule

# (label, page name). A page only shows in the menu once it exists.
NAV = [
    ("Home", "dashboard"),
    ("Schedules", "schedule"),
    ("Event Approvals", "event_approvals"),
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
    register_profile_extras(app)                                                              # NEW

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

        # NEW: notes, trend lines, notifications and the six-month report
        now = utcnow()
        try:
            seen_at = datetime.fromisoformat(session["notif_seen"]) if "notif_seen" in session else None
        except ValueError:
            seen_at = None
        stats.update(build_stats(today, now))
        notifications, unread_count = build_notifications(now, seen_at, flags=read_switches(g.user))   # NEW: respects the Profile switches
        return render_template("dashboard.html", stats=stats, events=events,
                               accounts=accounts, upcoming=upcoming,
                               notifications=notifications, unread_count=unread_count,
                               report=build_report(today))

    # NEW: the "Mark all read" button on the dashboard
    @app.post("/notifications/read")
    @login_required(roles=(CENRO,))
    def notifications_read():
        session["notif_seen"] = utcnow().isoformat()
        return redirect(url_for("dashboard"))

    # NEW: the "Export" button on the report card (opens in Excel)
    @app.get("/report.csv")
    @login_required(roles=(CENRO,))
    def report_export():
        return Response(report_csv(build_report(today_local())), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=wastewise-report.csv"})

    return app
