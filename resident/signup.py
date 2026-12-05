"""resident/signup.py  (proposed replacement)

One /register page now creates BOTH kinds of account:
  - Resident  (account_type = "resident")  -> logged in right away, as before
  - Junkshop  (account_type = "junkshop")  -> saved as "pending" until CENRO approves

Things that are NEW compared with the old file are marked  # NEW.
Please show this to your teammates before merging: it makes the resident
site create junkshop accounts too (they still sign in on the Partners site).
"""
import re
from datetime import datetime
from pathlib import Path

from flask import flash, redirect, render_template, request, session, url_for

from shared.db import db
from shared.models import JUNKSHOP, RESIDENT, Barangay, User
from shared.services import today_local

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PERMIT_EXTS = {".jpg", ".jpeg", ".png", ".pdf"}          # NEW
PERMIT_MAX_BYTES = 5 * 1024 * 1024                        # NEW  (5 MB)
# NEW: one folder for the whole project, so the CENRO site can open the permits too
PERMIT_DIR = Path(__file__).resolve().parents[1] / "instance" / "permits"


def _make_username(email):                                 # NEW
    """The design has no username box, so make one from the email (and keep it unique)."""
    base = re.sub(r"[^a-z0-9._-]", "", email.split("@")[0].lower())[:24]
    if len(base) < 3:
        base = (base + "shop")[:24]
    name, n = base, 1
    while User.query.filter_by(username=name).first():
        n += 1
        name = f"{base}{n}"
    return name


def register_signup(app):
    @app.route("/register", methods=["GET", "POST"])
    def register():
        barangays = Barangay.query.order_by(Barangay.name).all()
        is_shop = (request.form.get("account_type") or request.args.get("portal")) == "junkshop"  # NEW

        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            barangay = db.session.get(Barangay, request.form.get("barangay_id", type=int) or 0)
            problem = None

            if is_shop:                                                                  # NEW (whole block)
                org_name = (request.form.get("org_name") or "").strip()
                permit_no = (request.form.get("permit_no") or "").strip()[:80] or None
                try:
                    permit_expiry = datetime.strptime(request.form.get("permit_expiry") or "", "%Y-%m-%d").date()
                except ValueError:
                    permit_expiry = None
                permit = request.files.get("permit_file")
                ext = Path(permit.filename).suffix.lower() if permit and permit.filename else ""
                permit_bytes = permit.read(PERMIT_MAX_BYTES + 1) if ext in PERMIT_EXTS else b""

                if not org_name:
                    problem = "Shop name is required."
                elif not EMAIL_RE.match(email):
                    problem = "A valid email is required."
                elif barangay is None:
                    problem = "Choose the barangay of your shop."
                elif not permit_no or permit_expiry is None:
                    problem = "Permit number and expiry date are required."
                elif ext not in PERMIT_EXTS:
                    problem = "Upload your permit as a JPG, PNG or PDF."
                elif not permit_bytes or len(permit_bytes) > PERMIT_MAX_BYTES:
                    problem = "The permit file must be under 5 MB."
                elif len(password) < 8:
                    problem = "Password must be at least 8 characters."
                elif password != request.form.get("confirm"):
                    problem = "The two passwords don't match."
                elif User.query.filter_by(email=email).first():
                    problem = "That email is already registered."

                if problem:
                    flash(problem, "error")
                else:
                    user = User(name=org_name, username=_make_username(email), email=email,
                                role=JUNKSHOP, org_name=org_name, barangay_id=barangay.id,
                                permit_no=permit_no, permit_expiry=permit_expiry,
                                approval="pending")
                    user.set_password(password)
                    db.session.add(user)
                    db.session.commit()
                    # Keep the permit picture/PDF on disk, named after the account id.
                    # (CENRO's Accounts page opens it with the "View document" link.)
                    PERMIT_DIR.mkdir(parents=True, exist_ok=True)
                    (PERMIT_DIR / f"{user.id}{ext}").write_bytes(permit_bytes)
                    flash("Registration sent. CENRO will review your shop and permit. "
                          "You can sign in on the Partners portal once it is approved.", "ok")
                    return redirect(url_for("auth.login"))

            else:                                                                        # resident: same as before
                name = (request.form.get("name") or "").strip()
                phone = (request.form.get("phone") or "").strip() or None

                if not name:
                    problem = "Name is required."
                elif not EMAIL_RE.match(email):
                    problem = "A valid email is required."
                elif barangay is None:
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
                                barangay_id=barangay.id)
                    user.set_password(password)
                    db.session.add(user)
                    db.session.commit()
                    session.clear()
                    session["uid"] = user.id
                    return redirect(url_for("dashboard"))

        return render_template("register.html", barangays=barangays, form=request.form,
                               today=today_local())                                       # NEW: today
