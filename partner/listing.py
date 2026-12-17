from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import flash, g, redirect, render_template, request, url_for

from shared.db import db
from shared.files import read_upload
from shared.models import JUNKSHOP, MATERIALS, ShopListing, ShopMaterial, utcnow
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


def parse_point(lat, lng):
    """(lat, lng) from the map pin, or (None, None) when missing or not a real place."""
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return None, None
    return (lat, lng) if -90 <= lat <= 90 and -180 <= lng <= 180 else (None, None)


def time_choices():
    """Half-hour steps for the Opens at / Closes at pickers: [("07:30", "7:30 AM"), ...]"""
    out = []
    for h in range(24):
        for m in (0, 30):
            t = datetime(2000, 1, 1, h, m)
            out.append((t.strftime("%H:%M"), t.strftime("%I:%M %p").lstrip("0")))
    return out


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
                lst.lat, lst.lng = parse_point(request.form.get("lat"), request.form.get("lng"))
                photo = request.files.get("photo")
                if photo and photo.filename:
                    data, mime, problem = read_upload(photo)
                    if problem:
                        db.session.rollback()
                        flash(problem, "error")
                        return redirect(url_for("listing"))
                    lst.photo_data, lst.photo_mime, lst.photo_name = data, mime, photo.filename[-120:]
                lst.updated_at = utcnow()
                db.session.commit()
                flash("Listing saved.", "ok")
                return redirect(url_for("listing"))
        return render_template("listing.html", lst=lst, now=now_local(), times=time_choices())

    @app.route("/materials", methods=["GET", "POST"])
    @login_required(roles=(JUNKSHOP,))
    def materials():
        mine = {m.id: m for m in g.user.shop_materials}
        editing = mine.get(request.args.get("edit", type=int))
        if request.method == "POST":
            editing = mine.get(request.form.get("id", type=int))
            name = request.form.get("material")
            price = parse_price(request.form.get("price"))
            taken = {m.material for m in mine.values() if m is not editing}
            photo = request.files.get("photo")
            data = mime = None
            problem = None
            if name not in MATERIALS:
                problem = "Choose the material type."
            elif name in taken:
                problem = f"{name} is already on your list. Use its Edit button."
            elif price is False:
                problem = "The price must be a number from 0 to 100,000."
            elif photo and photo.filename:
                data, mime, problem = read_upload(photo)
            if problem:
                flash(problem, "error")
            else:
                row = editing or ShopMaterial(shop_id=g.user.id, accepted=True)
                row.material, row.price_per_kg = name, price
                row.note = (request.form.get("note") or "").strip()[:120] or None
                row.photo_title = (request.form.get("photo_title") or "").strip()[:120] or (
                    photo.filename[-120:] if data else row.photo_title)
                if data:
                    row.photo_data, row.photo_mime = data, mime
                db.session.add(row)
                get_listing(g.user).updated_at = utcnow()   # residents see "updated its listing"
                db.session.commit()
                flash("Material saved." if editing else "Material added.", "ok")
                return redirect(url_for("materials"))
        free = [m for m in MATERIALS if m not in {x.material for x in mine.values()} or (editing and m == editing.material)]
        return render_template("materials.html", rows=g.user.shop_materials, editing=editing, free=free,
                               form=request.form)

    @app.post("/materials/<int:material_id>/toggle")
    @login_required(roles=(JUNKSHOP,))
    def toggle_material(material_id):
        row = ShopMaterial.query.filter_by(id=material_id, shop_id=g.user.id).first_or_404()
        row.accepted = not row.accepted
        get_listing(g.user).updated_at = utcnow()
        db.session.commit()
        return redirect(url_for("materials"))

    @app.post("/materials/<int:material_id>/delete")
    @login_required(roles=(JUNKSHOP,))
    def delete_material(material_id):
        row = ShopMaterial.query.filter_by(id=material_id, shop_id=g.user.id).first_or_404()
        db.session.delete(row)
        db.session.commit()
        flash(f"Removed {row.material}.", "ok")
        return redirect(url_for("materials"))
