import re
from collections import defaultdict

from flask import flash, redirect, render_template, request, url_for

from shared.db import db
from shared.models import CENRO, RESIDENT, Barangay, EventInterest, Preference, User
from shared.web import login_required


def _name_key(u):
    return (u.barangay_id, re.sub(r"\s+", " ", (u.name or "").strip().lower()))


def register_residents(app):
    @app.get("/residents")
    @login_required(roles=(CENRO,))
    def residents():
        everyone = User.query.filter_by(role=RESIDENT).all()

        # Possible duplicates: same name in one barangay, or the same phone number.
        by_name, by_phone = defaultdict(list), defaultdict(list)
        for u in everyone:
            by_name[_name_key(u)].append(u.id)
            phone = re.sub(r"\D", "", u.phone or "")
            if phone:
                by_phone[phone].append(u.id)
        dups = set()
        for group in list(by_name.values()) + list(by_phone.values()):
            if len(group) > 1:
                dups.update(group)

        barangay_id = request.args.get("barangay", type=int)
        q = (request.args.get("q") or "").strip()
        only_dups = request.args.get("dup") == "1"

        query = User.query.filter_by(role=RESIDENT)
        if barangay_id:
            query = query.filter_by(barangay_id=barangay_id)
        if q:
            like = f"%{q}%"
            query = query.filter(db.or_(User.name.ilike(like), User.email.ilike(like),
                                        User.username.ilike(like)))
        rows = query.order_by(User.created_at.desc()).all()
        if only_dups:
            rows = [u for u in rows if u.id in dups]

        return render_template(
            "residents.html", rows=rows, dups=dups, total=len(everyone),
            barangays=Barangay.query.order_by(Barangay.name).all(),
            barangay_id=barangay_id, q=q, only_dups=only_dups)

    @app.post("/residents/<int:user_id>/delete")
    @login_required(roles=(CENRO,))
    def delete_resident(user_id):
        user = db.get_or_404(User, user_id)
        if user.role != RESIDENT:
            flash("Only resident accounts can be removed here.", "error")
            return redirect(url_for("residents"))
        EventInterest.query.filter_by(user_id=user.id).delete()
        Preference.query.filter_by(user_id=user.id).delete()
        name = user.name
        db.session.delete(user)
        db.session.commit()
        flash(f"Removed the account of {name}.", "ok")
        return redirect(url_for("residents"))