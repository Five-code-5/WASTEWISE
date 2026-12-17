import secrets

from flask import abort, flash, g, redirect, render_template, request, url_for

from .db import db
from .files import read_upload
from .services import today_local
from .web import login_required


def _save_avatar(user, file):
    """Returns an error message, or None when the photo was saved."""
    data, mime, problem = read_upload(file)
    if problem:
        return "Choose a photo first." if problem == "Choose a file first." else problem
    user.avatar_data, user.avatar_mime = data, mime
    user.avatar = secrets.token_hex(8)   # new name, so browsers don't show the cached old photo
    return None


def register_profile(app, roles, templates=None):
    """Adds a /profile page for the given roles (name, phone, password, photo).
    templates is an optional {role: template name}. Other roles use staff_profile.html."""
    templates = templates or {}

    @app.route("/profile", methods=["GET", "POST"])
    @login_required(roles=roles)
    def profile():
        if request.method == "POST":
            action = request.form.get("action")
            if action == "password":
                current = request.form.get("current") or ""
                new = request.form.get("new") or ""
                if not g.user.check_password(current):
                    flash("Your current password is wrong.", "error")
                elif len(new) < 8:
                    flash("New password must be at least 8 characters.", "error")
                elif new != request.form.get("confirm"):
                    flash("The two new passwords don't match.", "error")
                else:
                    g.user.set_password(new)
                    db.session.commit()
                    flash("Password changed.", "ok")
            elif action == "avatar":
                problem = _save_avatar(g.user, request.files.get("avatar"))
                if problem:
                    flash(problem, "error")
                else:
                    db.session.commit()
                    flash("Profile photo updated.", "ok")
            elif action == "remove_avatar":
                g.user.avatar = g.user.avatar_data = g.user.avatar_mime = None
                db.session.commit()
                flash("Profile photo removed.", "ok")
            else:
                name = (request.form.get("name") or "").strip()
                if not name:
                    flash("Contact name cannot be empty.", "error")
                else:
                    g.user.name = name[:120]
                    g.user.phone = (request.form.get("phone") or "").strip()[:30] or None
                    db.session.commit()
                    flash("Profile saved.", "ok")
            return redirect(url_for("profile"))
        from .services import get_prefs
        return render_template(templates.get(g.user.role, "staff_profile.html"), today=today_local(),
                               prefs=get_prefs(g.user))


def register_switches(app, roles, keys):
    """POST /settings/switch flips one on/off setting (a Preference column, or a ShopListing one
    written as 'listing.<column>') and goes back to the page it came from."""
    from .models import ShopListing
    from .services import get_prefs

    @app.post("/settings/switch")
    @login_required(roles=roles)
    def toggle_switch():
        key = request.form.get("key", "")
        if key not in keys:
            abort(400)
        if key.startswith("listing."):
            target = g.user.listing or ShopListing(user_id=g.user.id)
            db.session.add(target)
            key = key.split(".", 1)[1]
        else:
            target = get_prefs(g.user)
        current = getattr(target, key)
        setattr(target, key, not (True if current is None else current))   # None = column default (on)
        db.session.commit()
        nxt = request.form.get("next") or ""
        return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("dashboard"))
