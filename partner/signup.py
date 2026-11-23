import re
from datetime import datetime

from flask import flash, redirect, render_template, request, url_for

from shared.db import db
from shared.models import JUNKSHOP, YOUTH, Barangay, User
from shared.services import today_local

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,30}$")


def register_signup(app):
    @app.route("/register", methods=["GET", "POST"])
    def register():
        portal = "junkshop" if request.args.get("portal") == "junkshop" else "icydo"
        role = JUNKSHOP if portal == "junkshop" else YOUTH
        barangays = Barangay.query.order_by(Barangay.name).all()
        today = today_local()

        if request.method == "POST":
            org_name = (request.form.get("org_name") or "").strip()
            name = (request.form.get("name") or "").strip()
            username = (request.form.get("username") or "").strip().lower()
            email = (request.form.get("email") or "").strip().lower()
            phone = (request.form.get("phone") or "").strip() or None
            password = request.form.get("password") or ""
            barangay = db.session.get(Barangay, request.form.get("barangay_id", type=int) or 0)
            address = (request.form.get("address") or "").strip()[:255] or None
            permit_no = (request.form.get("permit_no") or "").strip()[:80] or None
            try:
                permit_expiry = datetime.strptime(request.form.get("permit_expiry") or "", "%Y-%m-%d").date()
            except ValueError:
                permit_expiry = None

            problem = None
            if not org_name:
                problem = "Shop name is required." if role == JUNKSHOP else "Organization name is required."
            elif not name:
                problem = "Contact person is required."
            elif not USERNAME_RE.match(username):
                problem = "Username must be 3 to 30 letters, numbers, dots, dashes or underscores."
            elif not EMAIL_RE.match(email):
                problem = "A valid email is required."
            elif role == JUNKSHOP and barangay is None:
                problem = "Choose the barangay of your shop."
            elif role == JUNKSHOP and (not permit_no or permit_expiry is None):
                problem = "Business permit number and expiry date are required."
            elif len(password) < 8:
                problem = "Password must be at least 8 characters."
            elif password != request.form.get("confirm"):
                problem = "The two passwords don't match."
            elif User.query.filter_by(email=email).first():
                problem = "That email is already registered."
            elif User.query.filter_by(username=username).first():
                problem = "That username is taken."

            if problem:
                flash(problem, "error")
            else:
                user = User(name=name, username=username, email=email, phone=phone, role=role,
                            org_name=org_name, barangay_id=barangay.id if barangay else None,
                            address=address if role == JUNKSHOP else None,
                            permit_no=permit_no if role == JUNKSHOP else None,
                            permit_expiry=permit_expiry if role == JUNKSHOP else None,
                            approval="pending")
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                flash("Registration sent. CENRO will review it. You can sign in once it is approved.", "ok")
                return redirect(url_for("auth.login", portal=portal))
        return render_template("register.html", portal=portal, barangays=barangays,
                               form=request.form, today=today)