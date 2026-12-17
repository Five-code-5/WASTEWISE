"""cenro/accounts.py  (replaces the old file)

Accounts page: verify junk shops, create Organization and CENRO accounts.
Things that are new compared with the old file are marked  # NEW.
"""
import re
from pathlib import Path

from flask import abort, flash, g, redirect, render_template, request, send_file, session, url_for
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from shared.db import db
from shared.files import send_bytes
from shared.models import CENRO, JUNKSHOP, YOUTH, Event, EventInterest, User, utcnow
from shared.services import today_local
from shared.web import login_required

from .account_helpers import initials, make_temp_password, make_username, permit_path    # NEW

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# NEW: where the permit pictures/PDFs from the junk shop sign-up are kept (same folder for every site)
PERMIT_DIR = Path(__file__).resolve().parents[1] / "instance" / "permits"
# NEW: choices for "Organization type". Only saved if the User table gets an org_type column.
ORG_TYPES = ("Youth organization", "School", "NGO / civic group", "Faith-based group", "Government office", "Other")
SHOW = {"org": YOUTH, "shop": JUNKSHOP, "cenro": CENRO}                                 # NEW: which accounts to list
CREATABLE = (YOUTH, JUNKSHOP, CENRO)        # account roles that can be deleted from this page


def _remove_user_data(user):
    """Delete everything that points at this account, so the account itself can go."""
    # "Interested" taps on events this account proposed, then the events themselves.
    event_ids = [e.id for e in Event.query.filter_by(proposer_id=user.id).all()]
    if event_ids:
        db.session.execute(delete(EventInterest).where(EventInterest.event_id.in_(event_ids)))
    # Any other table with a link to this user (settings, listings, interests...).
    for table in reversed(db.metadata.sorted_tables):
        if table.name == "user":
            continue
        for fk in table.foreign_keys:
            if fk.column.table.name == "user" and fk.column.name == "id":
                db.session.execute(delete(table).where(fk.parent == user.id))


def register_accounts(app):
    def page(tab="org", form=None):
        show = request.args.get("show", "org")
        if show not in SHOW:
            show = "org"
        today = today_local()
        # everything that is waiting (or was rejected) - junk shops, and any organization that registered itself
        pending = (User.query.filter(User.role.in_((YOUTH, JUNKSHOP)), User.approval != "approved")
                   .order_by(User.created_at.desc()).all())
        rows = (User.query.filter_by(role=SHOW[show], approval="approved")
                .order_by(User.org_name, User.name).all())
        has_doc = {u.id for u in pending if u.role == JUNKSHOP and (u.permit_mime or permit_path(PERMIT_DIR, u.id))}
        return render_template("accounts.html", pending=pending, rows=rows, show=show, tab=tab,
                               form=form or {}, org_types=ORG_TYPES, has_org_type=hasattr(User, "org_type"),
                               has_doc=has_doc, today=today, initials=initials,
                               created=session.pop("new_account", None))

    @app.route("/accounts", methods=["GET", "POST"])
    @login_required(roles=(CENRO,))
    def accounts():
        if request.method == "GET":
            return page(tab="cenro" if request.args.get("tab") == "cenro" else "org")

        kind = "cenro" if request.form.get("account_type") == "cenro" else "org"
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        phone = (request.form.get("phone") or "").strip() or None
        org_name = (request.form.get("org_name") or "").strip()
        position = (request.form.get("position") or "").strip()
        org_type = request.form.get("org_type") or ""

        problem = None
        if kind == "org" and not org_name:
            problem = "Organization name is required."
        elif not name:
            problem = "Contact person name is required." if kind == "org" else "Full name is required."
        elif not EMAIL_RE.match(email):
            problem = "A valid email is required."
        elif kind == "org" and hasattr(User, "org_type") and org_type not in ORG_TYPES:
            problem = "Choose an organization type."
        elif User.query.filter_by(email=email).first():
            problem = "That email already exists."

        if problem:
            flash(problem, "error")
            return page(tab=kind, form=request.form)        # shown again with what you typed

        password = make_temp_password()                       # NEW: generated, not typed
        user = User(name=name, email=email, phone=phone, role=CENRO if kind == "cenro" else YOUTH,
                    username=make_username(email, lambda u: User.query.filter_by(username=u).first() is not None),
                    # CENRO officers have no organization, so their position is kept in org_name
                    org_name=(position or None) if kind == "cenro" else org_name,
                    approval="approved")
        if kind == "org" and hasattr(User, "org_type"):
            user.org_type = org_type
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        # shown ONCE on the next page, then forgotten
        session["new_account"] = {"label": org_name if kind == "org" else name, "email": email, "password": password}
        return redirect(url_for("accounts", tab=kind))

    @app.post("/accounts/<int:user_id>/review")
    @login_required(roles=(CENRO,))
    def review_account(user_id):
        user = db.get_or_404(User, user_id)
        action = request.form.get("action")
        if user.role not in (YOUTH, JUNKSHOP) or user.approval == "approved":
            flash("That account isn't waiting for approval.", "error")
        elif action == "approve":
            state = user.permit_state(today_local()) if user.role == JUNKSHOP else "valid"
            if state != "valid":
                flash(f"Cannot approve: the business permit is {state}.", "error")
            else:
                user.approval = "approved"
                user.reviewed_at = utcnow()
                user.review_note = (request.form.get("note") or "").strip()[:255] or None
                db.session.commit()
                flash("Account approved. They can sign in now.", "ok")
        elif action == "reject":
            user.approval = "rejected"
            user.reviewed_at = utcnow()
            user.review_note = (request.form.get("note") or "").strip()[:255] or None
            db.session.commit()
            flash("Account rejected.", "ok")
        else:
            abort(400)
        return redirect(url_for("accounts"))

    @app.post("/accounts/<int:user_id>/toggle")
    @login_required(roles=(CENRO,))
    def toggle_account(user_id):
        user = db.get_or_404(User, user_id)
        if user.role not in (YOUTH, JUNKSHOP, CENRO):                 # NEW: CENRO accounts can be switched too
            flash("That account can't be changed here.", "error")
        elif user.id == g.user.id:                                      # NEW: don't lock yourself out
            flash("You can't disable your own account.", "error")
        else:
            user.is_active = not user.is_active
            db.session.commit()
            flash("Account updated.", "ok")
        return redirect(url_for("accounts", show=request.form.get("show") or None))

    # NEW: the "View document" link - opens the permit a junk shop uploaded
    @app.get("/accounts/<int:user_id>/permit")
    @login_required(roles=(CENRO,))
    def account_permit(user_id):
        user = db.get_or_404(User, user_id)
        if user.role == JUNKSHOP and user.permit_mime:
            return send_bytes(user.permit_data, user.permit_mime, user.permit_name)
        path = permit_path(PERMIT_DIR, user.id) if user.role == JUNKSHOP else None   # older uploads on disk
        if path is None:
            abort(404)
        return send_file(path)

    # From main: delete an account (and its records) after it is disabled or still pending
    @app.post("/accounts/<int:user_id>/delete")
    @login_required(roles=(CENRO,))
    def delete_account(user_id):
        user = db.get_or_404(User, user_id)
        if user.role not in CREATABLE:
            flash("That account can't be deleted here.", "error")
        elif user.id == g.user.id:
            flash("You can't delete your own account.", "error")
        elif user.approval == "approved" and user.is_active:
            flash("Disable the account first, then you can delete it.", "error")
        else:
            label = user.org_name or user.name
            try:
                _remove_user_data(user)
                db.session.delete(user)
                db.session.commit()
                flash(f"Deleted the account of {label}.", "ok")
            except IntegrityError:
                db.session.rollback()
                flash("This account still has linked records, so it can't be deleted.", "error")
        return redirect(url_for("accounts"))
