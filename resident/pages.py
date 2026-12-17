import calendar

from flask import flash, g, redirect, render_template, request, url_for

from shared.db import db
from shared.models import (JUNKSHOP, MATERIAL_SHORT, RESIDENT, WEEKDAYS, Barangay, Schedule, ShopListing,
                           ShopMaterial, ShopView, User)
from shared.services import get_prefs, month_grid, now_local, today_local, upcoming_pickups
from shared.web import login_required


FILTER_MATERIALS = ["Plastic", "Paper", "Metal", "Glass"]   # the chips on the Junk Shops page


def parse_month(value, today):
    try:
        year, month = (int(x) for x in (value or "").split("-"))
        if 1 <= month <= 12 and 2000 <= year <= 2100:
            return year, month
    except ValueError:
        pass
    return today.year, today.month


def shift(year, month, delta):
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def junkshops_for(user):
    """Approved, active, not hidden junk shops, the user's own barangay first."""
    return (User.query.outerjoin(Barangay).outerjoin(ShopListing)
            .filter(User.role == JUNKSHOP, User.approval == "approved", User.is_active.is_(True),
                    ShopListing.listed.isnot(False))
            .order_by((User.barangay_id == user.barangay_id).desc(), User.org_name))


def register_pages(app):
    @app.get("/schedule")
    @login_required(roles=(RESIDENT,))
    def schedule():
        today = today_local()
        year, month = parse_month(request.args.get("month"), today)
        rows = (Schedule.query.filter_by(barangay_id=g.user.barangay_id)
                .order_by(Schedule.weekday).all())
        prev_y, prev_m = shift(year, month, -1)
        next_y, next_m = shift(year, month, 1)
        upcoming = upcoming_pickups(rows, 4, today)
        return render_template(
            "schedule.html",
            weeks=month_grid(rows, year, month, today, firstweekday=6),
            month_label=f"{calendar.month_name[month]} {year}",
            prev_month=f"{prev_y}-{prev_m:02d}",
            next_month=f"{next_y}-{next_m:02d}",
            upcoming=upcoming,
            next_date=upcoming[0]["date"] if upcoming else None,
            pickup_days=[WEEKDAYS[r.weekday][:3] for r in rows],
            prefs=get_prefs(g.user),
            has_rows=bool(rows),
        )

    @app.get("/junkshops")
    @login_required(roles=(RESIDENT,))
    def junkshops():
        q = (request.args.get("q") or "").strip()[:80]
        m = request.args.get("m") if request.args.get("m") in FILTER_MATERIALS else None
        shops = junkshops_for(g.user)
        if q:
            like = f"%{q}%"
            shops = shops.filter(User.org_name.ilike(like) | User.address.ilike(like) | Barangay.name.ilike(like)
                                 | User.shop_materials.any(ShopMaterial.material.ilike(like)))
        if m:
            wanted = [full for full, short in MATERIAL_SHORT.items() if short == m]
            shops = shops.filter(User.shop_materials.any(ShopMaterial.material.in_(wanted) & ShopMaterial.accepted))
        shops = shops.all()
        wanted_id = request.args.get("shop", type=int)
        sel = next((s for s in shops if s.id == wanted_id), shops[0] if shops else None)
        if sel and wanted_id == sel.id:
            db.session.add(ShopView(shop_id=sel.id, viewer_id=g.user.id))   # the shop's "Resident views"
            db.session.commit()
        now = now_local()
        pins = [{"id": s.id, "name": s.org_name or s.name, "lat": s.listing.lat, "lng": s.listing.lng,
                 "open": bool(s.listing.is_open(now)), "where": s.barangay.name if s.barangay else "Iligan City",
                 "url": url_for("junkshops", shop=s.id, q=q or None, m=m)}
                for s in shops if s.listing and s.listing.lat is not None]
        return render_template("junkshops.html", shops=shops, sel=sel, q=q, m=m, pins=pins,
                               filters=FILTER_MATERIALS, now=now)

    @app.route("/profile", methods=["GET", "POST"])
    @login_required(roles=(RESIDENT,))
    def profile():
        barangays = Barangay.query.order_by(Barangay.name).all()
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
                barangay_id = request.form.get("barangay_id", type=int)
                if not name:
                    flash("Name cannot be empty.", "error")
                elif not db.session.get(Barangay, barangay_id or 0):
                    flash("Choose your barangay.", "error")
                else:
                    g.user.name = name
                    g.user.phone = (request.form.get("phone") or "").strip() or None
                    g.user.barangay_id = barangay_id
                    db.session.commit()
                    flash("Profile saved.", "ok")
            return redirect(url_for("profile"))
        return render_template("profile.html", barangays=barangays, prefs=get_prefs(g.user))
    