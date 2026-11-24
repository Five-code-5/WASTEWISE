from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import flash, g, redirect, render_template, request, url_for

from shared.db import db
from shared.models import JUNKSHOP, MATERIALS, ShopListing, ShopMaterial
from shared.services import now_local
from shared.web import login_required


def get_listing(user):
    if user.listing is None:
        user.listing = ShopListing()
        db.session.commit()
    return user.listing


def parse_time(value):
    try:
        return datetime.strptime(value or "", "%H:%M").time()
    except ValueError:
        return None


def parse_price(value):
    """Decimal price, None when blank, or False when it is not a sensible number."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        price = Decimal(value)
    except InvalidOperation:
        return False
    return price.quantize(Decimal("0.01")) if price.is_finite() and 0 <= price <= 100000 else False


def register_listing(app):
    @app.route("/listing", methods=["GET", "POST"])
    @login_required(roles=(JUNKSHOP,))
    def listing():
        lst = get_listing(g.user)
        if request.method == "POST":
            org_name = (request.form.get("org_name") or "").strip()
            name = (request.form.get("name") or "").strip()
            opens, closes = request.form.get("opens_at"), request.form.get("closes_at")
            opens_t, closes_t = parse_time(opens), parse_time(closes)
            if not org_name or not name:
                flash("Shop name and contact person are required.", "error")
            elif bool(opens) != bool(closes) or (opens and (opens_t is None or closes_t is None)):
                flash("Set both opening and closing time, or leave both empty.", "error")
            elif opens_t and opens_t == closes_t:
                flash("Opening and closing time can't be the same.", "error")
            else:
                g.user.org_name = org_name[:120]
                g.user.name = name[:120]
                g.user.phone = (request.form.get("phone") or "").strip()[:30] or None
                g.user.address = (request.form.get("address") or "").strip()[:255] or None
                lst.opens_at, lst.closes_at = opens_t, closes_t
                lst.listed = request.form.get("listed") == "on"
                db.session.commit()
                flash("Listing saved.", "ok")
                return redirect(url_for("listing"))
        where = ", ".join(filter(None, [g.user.address, g.user.barangay and g.user.barangay.name, "Iligan City"]))
        return render_template("listing.html", lst=lst, now=now_local(), where=where)

    @app.route("/materials", methods=["GET", "POST"])
    @login_required(roles=(JUNKSHOP,))
    def materials():
        if request.method == "POST":
            rows, problem = [], None
            for i, material in enumerate(MATERIALS):
                if request.form.get(f"on_{i}") != "on":
                    continue
                price = parse_price(request.form.get(f"price_{i}"))
                if price is False:
                    problem = f"The price for {material} must be a number from 0 to 100,000."
                    break
                rows.append(ShopMaterial(shop_id=g.user.id, material=material, price_per_kg=price,
                                         note=(request.form.get(f"note_{i}") or "").strip()[:120] or None))
            if problem:
                flash(problem, "error")
            else:
                ShopMaterial.query.filter_by(shop_id=g.user.id).delete()
                db.session.add_all(rows)
                db.session.commit()
                flash("Materials saved. Residents can now filter by them.", "ok")
                return redirect(url_for("materials"))
        have = {m.material: m for m in g.user.shop_materials}
        return render_template("materials.html", materials=MATERIALS, have=have)
