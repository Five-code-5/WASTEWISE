"""cenro/profile_extras.py  (new file)

The two notification switches on the CENRO Profile page:
  - "Event approval requests"
  - "Junk shop verification requests"
They decide which items appear in the dashboard's Notifications list.

IMPORTANT: your database has nowhere to save these yet. Until two columns are added to the
Preference table, the switches show as ON and cannot be changed (everything is shown).
See the two-step setup in the message that came with this file.
"""
from flask import abort, flash, g, redirect, request, url_for

from shared.db import db
from shared.models import CENRO, Preference
from shared.web import login_required

# switch name on the page  ->  column in the Preference table
COLUMNS = {"event_requests": "notify_event_requests", "shop_requests": "notify_shop_requests"}


def switches_available():
    """True once the two columns exist on the Preference model."""
    return all(hasattr(Preference, col) for col in COLUMNS.values())


def read_switches(user):
    """{'event_requests': True, 'shop_requests': True}.  Both stay True until someone turns one off."""
    flags = {name: True for name in COLUMNS}
    if switches_available():
        pref = Preference.query.filter_by(user_id=user.id).first()
        if pref is not None:
            for name, col in COLUMNS.items():
                value = getattr(pref, col)
                flags[name] = True if value is None else bool(value)
    return flags


def register_profile_extras(app):
    # lets staff_profile.html ask for the switches (only run when that page needs them)
    @app.context_processor
    def profile_helpers():
        return {"switches_available": switches_available,
                "profile_switches": lambda: read_switches(g.user)}

    @app.post("/profile/notifications")
    @login_required(roles=(CENRO,))
    def profile_notifications():
        name = request.form.get("key")
        if name not in COLUMNS:
            abort(400)
        if not switches_available():
            flash("Notification settings can't be saved yet. Ask a teammate to add the two columns.", "error")
            return redirect(url_for("profile"))
        pref = Preference.query.filter_by(user_id=g.user.id).first()
        if pref is None:
            pref = Preference(user_id=g.user.id)
            db.session.add(pref)
        column = COLUMNS[name]
        current = getattr(pref, column)
        setattr(pref, column, not (True if current is None else bool(current)))
        db.session.commit()
        return redirect(url_for("profile"))
