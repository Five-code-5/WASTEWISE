import secrets
from pathlib import Path

from flask import flash, g, redirect, render_template, request, url_for

from .db import db
from .services import today_local
from .web import STATIC_DIR, login_required

# Profile photos: JPG or PNG, up to 5 MB. The file type is checked from the file's first bytes,
# not from its name, and the saved name is random.
AVATAR_MAX = 5 * 1024 * 1024
AVATAR_TYPES = {b"\xff\xd8\xff": ".jpg", b"\x89PNG\r\n\x1a\n": ".png"}


def _avatar_dir():
    folder = Path(STATIC_DIR) / "uploads" / "avatars"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _delete_avatar_file(user):
    if user.avatar:
        (_avatar_dir() / Path(user.avatar).name).unlink(missing_ok=True)


def _save_avatar(user, file):
    """Returns an error message, or None when the photo was saved."""
    data = file.stream.read(AVATAR_MAX + 1) if file else b""
    if not data:
        return "Choose a photo first."
    if len(data) > AVATAR_MAX:
        return "The photo must be 5 MB or smaller."
    ext = next((e for magic, e in AVATAR_TYPES.items() if data.startswith(magic)), None)
    if ext is None:
        return "Use a JPG or PNG photo."
    name = secrets.token_hex(16) + ext
    (_avatar_dir() / name).write_bytes(data)
    _delete_avatar_file(user)
    user.avatar = name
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
                _delete_avatar_file(g.user)
                g.user.avatar = None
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
        return render_template(templates.get(g.user.role, "staff_profile.html"), today=today_local())
