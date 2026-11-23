import re

from flask import flash, redirect, render_template, request, session, url_for

from shared.db import db
from shared.models import RESIDENT, Barangay, User

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def register_signup(app):
    @app.route("/register", methods=["GET", "POST"])
    def register():
        barangays = Barangay.query.order_by(Barangay.name).all()
        if request.method == "POST":
            name = (request.form.get("name") or "").strip()
            email = (request.form.get("email") or "").strip().lower()
            phone = (request.form.get("phone") or "").strip() or None
            password = request.form.get("password") or ""
            barangay_id = request.form.get("barangay_id", type=int)

            problem = None
            if not name:
                problem = "Name is required."
            elif not EMAIL_RE.match(email):
                problem = "A valid email is required."
            elif not db.session.get(Barangay, barangay_id or 0):
                problem = "Please choose your barangay."
            elif len(password) < 8:
                problem = "Password must be at least 8 characters."
            elif password != request.form.get("confirm"):
                problem = "The two passwords don't match."
            elif User.query.filter_by(email=email).first():
                problem = "That email is already registered."

            if problem:
                flash(problem, "error")
            else:
                user = User(name=name, email=email, phone=phone, role=RESIDENT,
                            barangay_id=barangay_id)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                session.clear()
                session["uid"] = user.id
                return redirect(url_for("dashboard"))
        return render_template("register.html", barangays=barangays, form=request.form)