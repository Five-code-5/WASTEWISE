import secrets
from functools import wraps
from pathlib import Path

from flask import (Blueprint, abort, flash, g, redirect, render_template, request,
                   session, url_for)

from .db import db
from .files import send_bytes
from .models import User

STATIC_DIR = Path(__file__).resolve().parent / "static"


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def check_csrf():
    sent = request.form.get("_csrf", "")
    if not sent or not secrets.compare_digest(sent, session.get("_csrf", "")):
        abort(400, "Invalid form token. Reload the page and try again.")


def login_required(roles=None):
    """Page needs a logged-in user, optionally with one of the given roles."""
    def deco(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            uid = session.get("uid")
            user = db.session.get(User, uid) if uid else None
            if (not user or not user.is_active or user.approval != "approved"
                    or (roles and user.role not in roles)):
                session.pop("uid", None)
                return redirect(url_for("auth.login", next=request.path))
            g.user = user
            return f(*args, **kwargs)
        return wrapper
    return deco


def _pick(value, user):
    """A setting can be one value, or a dict by role with a 'default' entry."""
    if isinstance(value, dict):
        role = user.role if user else None
        return value.get(role, value.get("default"))
    return value


def register_web(app, *, key, roles, theme, brand, portal_label, home_endpoint, nav,
                 portal_roles=None):
    """Adds /login, /logout, CSRF protection and the shared layout settings to one site.

    theme, portal_label and nav may each be a dict keyed by role (plus 'default').
    portal_roles maps a login-page portal name to the role that may use it.
    """
    # Cookies are shared between ports on 127.0.0.1, so each site gets its own cookie name.
    app.config["SESSION_COOKIE_NAME"] = f"wastewise_{key}"
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    bp = Blueprint("auth", __name__, template_folder="templates")

    @bp.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            who = (request.form.get("email") or request.form.get("username") or "").strip().lower()
            user = User.query.filter((User.email == who) | (User.username == who)).first()
            password_ok = bool(user) and user.check_password(request.form.get("password") or "")
            wanted = portal_roles.get(request.form.get("portal")) if portal_roles else None

            if password_ok and user.is_active and user.role in roles and (wanted is None or user.role == wanted):
                if user.approval == "approved":
                    session.clear()
                    session["uid"] = user.id
                    nxt = request.args.get("next") or ""
                    if not nxt.startswith("/") or nxt.startswith("//"):
                        nxt = url_for(home_endpoint)
                    return redirect(nxt)
                if user.approval == "pending":
                    flash("Your account is waiting for CENRO approval. Please check back later.", "error")
                else:
                    flash("CENRO did not approve this account. Please contact CENRO.", "error")
            else:
                flash("Wrong email or password, or you picked the wrong portal." if portal_roles
                      else "Wrong email or password.", "error")
        return render_template("login.html")

    @bp.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("auth.login"))

    @bp.get("/photo/<int:user_id>/<token>")
    def avatar(user_id, token):
        """A profile photo (logged-in users only). token changes with every new photo."""
        if not session.get("uid"):
            abort(404)
        user = db.session.get(User, user_id)
        if not user or not user.avatar_data or user.avatar != token:
            abort(404)
        return send_bytes(user.avatar_data, user.avatar_mime)

    app.register_blueprint(bp)

    @app.before_request
    def protect_forms():
        if request.method == "POST":
            check_csrf()

    @app.context_processor
    def inject():
        user = getattr(g, "user", None)
        return {
            "csrf_token": csrf_token,
            "theme": _pick(theme, user),
            "brand": brand,
            "portal_label": _pick(portal_label, user),
            "home_endpoint": home_endpoint,
            "nav": _pick(nav, user) or [],
            # lets the menu hide pages that are not built yet
            "has_ep": lambda ep: ep in app.view_functions,
        }