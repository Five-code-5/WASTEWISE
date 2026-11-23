import re

from flask import abort, flash, redirect, render_template, request, url_for

from shared.db import db
from shared.models import CENRO, JUNKSHOP, RESIDENT, ROLE_LABELS, YOUTH, Barangay, User
from shared.services import today_local
from shared.web import login_required

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,30}$")
CREATABLE = (YOUTH, JUNKSHOP)   # accounts CENRO manages


def register_accounts(app):
    @app.route("/accounts", methods=["GET", "POST"])
    @login_required(roles=(CENRO,))
    def accounts():
        barangays = Barangay.query.order_by(Barangay.name).all()

        if request.method == "POST":
            name = (request.form.get("name") or "").strip()
            username = (request.form.get("username") or "").strip().lower()
            email = (request.form.get("email") or "").strip().lower()
            role = request.form.get("role")
            org_name = (request.form.get("org_name") or "").strip()
            phone = (request.form.get("phone") or "").strip() or None
            password = request.form.get("password") or ""
            barangay_id = request.form.get("barangay_id", type=int)

            problem = None
            if not name:
                problem = "Contact person name is required."
            elif not USERNAME_RE.match(username):
                problem = "Username must be 3 to 30 letters, numbers, dots, dashes or underscores."
            elif not EMAIL_RE.match(email):
                problem = "A valid email is required."
            elif role not in CREATABLE:
                problem = "Choose a role."
            elif not org_name:
                problem = "Organization or shop name is required."
            elif role == JUNKSHOP and not db.session.get(Barangay, barangay_id or 0):
                problem = "A junk shop needs a barangay."
            elif len(password) < 8:
                problem = "Password must be at least 8 characters."
            elif User.query.filter_by(email=email).first():
                problem = "That email already exists."
            elif User.query.filter_by(username=username).first():
                problem = "That username is taken."

            if problem:
                flash(problem, "error")
            else:
                user = User(name=name, username=username, email=email, phone=phone, role=role,
                            org_name=org_name, approval="approved",
                            barangay_id=barangay_id if db.session.get(Barangay, barangay_id or 0) else None)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                flash("Account created. Share the username and temporary password with them.", "ok")
            return redirect(url_for("accounts"))

        show = request.args.get("role", "all")
        q = User.query.filter(User.role.in_(CREATABLE), User.approval == "approved")
        if show in CREATABLE:
            q = q.filter_by(role=show)
        rows = q.order_by(User.role, User.org_name).all()
        pending = (User.query.filter(User.role.in_(CREATABLE), User.approval != "approved")
                   .order_by(User.created_at.desc()).all())
        return render_template(
            "accounts.html", rows=rows, pending=pending, barangays=barangays, show=show,
            creatable=[(r, ROLE_LABELS[r]) for r in CREATABLE],
            resident_count=User.query.filter_by(role=RESIDENT).count(),
            today=today_local(),
        )

    @app.post("/accounts/<int:user_id>/review")
    @login_required(roles=(CENRO,))
    def review_account(user_id):
        user = db.get_or_404(User, user_id)
        action = request.form.get("action")
        if user.role not in CREATABLE or user.approval == "approved":
            flash("That account isn't waiting for approval.", "error")
        elif action == "approve":
            state = user.permit_state(today_local()) if user.role == JUNKSHOP else "valid"
            if state != "valid":
                flash(f"Cannot approve: the business permit is {state}.", "error")
            else:
                user.approval = "approved"
                db.session.commit()
                flash("Account approved. They can sign in now.", "ok")
        elif action == "reject":
            user.approval = "rejected"
            db.session.commit()
            flash("Account rejected.", "ok")
        else:
            abort(400)
        return redirect(url_for("accounts"))

    @app.post("/accounts/<int:user_id>/toggle")
    @login_required(roles=(CENRO,))
    def toggle_account(user_id):
        user = db.get_or_404(User, user_id)
        if user.role not in CREATABLE:
            flash("That account can't be changed here.", "error")
        else:
            user.is_active = not user.is_active
            db.session.commit()
            flash("Account updated.", "ok")
        return redirect(url_for("accounts"))