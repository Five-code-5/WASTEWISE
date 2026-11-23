from flask import flash, g, redirect, render_template, request, url_for

from .db import db
from .services import today_local
from .web import login_required


def register_profile(app, roles):
    """Adds a /profile page for the given roles (name, phone, password)."""

    @app.route("/profile", methods=["GET", "POST"])
    @login_required(roles=roles)
    def profile():
        if request.method == "POST":
            if request.form.get("action") == "password":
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
        return render_template("staff_profile.html", today=today_local())