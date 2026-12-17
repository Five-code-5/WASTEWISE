"""Junk shop pages: Home numbers/notifications, Verification, and the shop's files."""
from datetime import timedelta

from flask import abort, flash, g, redirect, render_template, request, session, url_for

from shared.db import db
from shared.files import DOCUMENTS, read_upload, send_bytes
from shared.models import JUNKSHOP, ShopMaterial, ShopView, utcnow
from shared.services import now_local, today_local
from shared.web import login_required

from .listing import get_listing


def short_day(when):
    return when.strftime("%b ") + str(when.day)


def views_by_day(shop_id, days=7):
    """Resident views per day, oldest first, for the last `days` days."""
    start = utcnow() - timedelta(days=days)
    stamps = [v.created_at for v in ShopView.query.filter(ShopView.shop_id == shop_id, ShopView.created_at >= start)]
    counts = [0] * days
    for t in stamps:
        counts[min(days - 1, int((t - start).total_seconds() // 86400))] += 1
    return counts


def home_numbers(user, lst, now, today):
    week = utcnow() - timedelta(days=7)
    this_week = ShopView.query.filter(ShopView.shop_id == user.id, ShopView.created_at >= week).count()
    last_week = ShopView.query.filter(ShopView.shop_id == user.id, ShopView.created_at >= week - timedelta(days=7),
                                      ShopView.created_at < week).count()
    change = f"{(this_week - last_week) * 100 // last_week:+d}%" if last_week else ""
    accepted = [m for m in user.shop_materials if m.accepted]
    new_mats = sum(1 for m in accepted if m.created_at and m.created_at >= week)
    is_open = lst.is_open(now)
    state = {"approved": "Verified", "pending": "Pending", "rejected": "Rejected"}.get(user.approval, user.approval)
    hours = lst.hours_text(now)
    return {
        "verify": {"value": state, "delta": short_day(user.reviewed_at) if user.reviewed_at else "",
                   "sub": "Approved by CENRO" if user.approval == "approved" else
                          "Waiting for CENRO" if user.approval == "pending" else "See CENRO notes"},
        "status": {"value": "Open" if is_open else "Closed",
                   "delta": hours.replace("Open until", "Until") if hours else "",
                   "sub": "Shown to residents" if lst.listed and user.approval == "approved" else "Hidden from residents"},
        "materials": {"value": len(accepted), "delta": f"+{new_mats} this week" if new_mats else ""},
        "views": {"value": this_week, "delta": change, "series": views_by_day(user.id)},
    }


def shop_notifications(user, lst, today, views):
    from . import time_ago

    items = []
    recent = utcnow() - timedelta(days=7)
    if user.approval == "approved" and user.reviewed_at:
        items.append({"kind": "shield", "icon": "shield", "title": "Permit verified by CENRO",
                      "when": short_day(user.reviewed_at), "at": user.reviewed_at})
    elif user.approval == "rejected":
        items.append({"kind": "event", "icon": "info", "title": "CENRO asked for changes",
                      "when": user.review_note or "See the Verification page", "at": user.reviewed_at})
    else:
        items.append({"kind": "event", "icon": "shield", "title": "Permit waiting for CENRO review",
                      "when": short_day(user.permit_sent_at or user.created_at), "at": None})
    if lst.updated_at:
        items.append({"kind": "event", "icon": "store", "title": "Listing updated",
                      "when": "Materials and hours · " + time_ago(lst.updated_at), "at": lst.updated_at})
    if user.permit_expiry and (user.permit_expiry - today).days <= 60:
        items.append({"kind": "info", "icon": "info", "title": "Permit renewal reminder",
                      "when": f"Your permit expires on {short_day(user.permit_expiry)}", "at": None})
    if views["value"]:
        change = views["delta"]
        items.append({"kind": "search", "icon": "search", "title": f"{views['value']} resident views this week",
                      "when": (f"Up {change[1:]} from last week" if change.startswith("+") else
                               f"Down {change[1:]} from last week" if change.startswith("-") else "Residents found your shop"),
                      "at": None})
    seen = session.get("notif_seen")
    for n in items:   # new = from the last 7 days and after the last "Mark all read"
        n["unread"] = bool(n["at"] and n["at"] >= recent and (not seen or n["at"].isoformat() > seen))
    return items[:4]


def register_shop(app):
    app.context_processor(bell_count)

    @app.post("/notifications/read")
    @login_required(roles=(JUNKSHOP,))
    def notifications_read():
        session["notif_seen"] = utcnow().isoformat()
        return redirect(url_for("dashboard"))

    @app.get("/verification")
    @login_required(roles=(JUNKSHOP,))
    def verification():
        u = g.user
        history = [("Account created", u.created_at)]
        if u.permit_sent_at:
            history.append(("Permit submitted", u.permit_sent_at))
        if u.reviewed_at:
            history.append(("Verified by CENRO" if u.approval == "approved" else "CENRO asked for changes", u.reviewed_at))
        history = [h for _, h in sorted(enumerate(history), key=lambda ih: (ih[1][1], ih[0]), reverse=True)]   # newest first, later step first on ties
        return render_template("verification.html", history=history, today=today_local())

    @app.post("/verification")
    @login_required(roles=(JUNKSHOP,))
    def resubmit_permit():
        u = g.user
        file = request.files.get("permit_file")
        if file and file.filename:
            data, mime, problem = read_upload(file, DOCUMENTS)
            if problem:
                flash(problem, "error")
                return redirect(url_for("verification"))
            u.permit_data, u.permit_mime, u.permit_name = data, mime, file.filename.rsplit("/", 1)[-1][:120]
        elif request.form.get("action") != "resubmit":
            flash("Choose a file first.", "error")
            return redirect(url_for("verification"))
        u.permit_sent_at = utcnow()
        # Only approved shops can sign in, so the account stays approved (setting it to pending would
        # lock the shop out). The page shows "Waiting for CENRO" until CENRO reviews it again.
        u.reviewed_at = None
        db.session.commit()
        flash("Permit sent to CENRO for review.", "ok")
        return redirect(url_for("verification"))

    @app.get("/verification/permit")
    @login_required(roles=(JUNKSHOP,))
    def my_permit():
        if not g.user.permit_mime:
            abort(404)
        return send_bytes(g.user.permit_data, g.user.permit_mime, g.user.permit_name)

    @app.get("/listing/photo/<int:shop_id>")
    def shop_photo(shop_id):
        from shared.models import ShopListing
        lst = ShopListing.query.filter_by(user_id=shop_id).first()
        if not lst or not lst.photo_mime:
            abort(404)
        return send_bytes(lst.photo_data, lst.photo_mime)

    @app.get("/materials/<int:material_id>/photo")
    def material_photo(material_id):
        m = db.get_or_404(ShopMaterial, material_id)
        if not m.photo_mime:
            abort(404)
        return send_bytes(m.photo_data, m.photo_mime)


def bell_count():
    """Unread notifications for the bell on every junk shop page."""
    u = getattr(g, "user", None)
    if u is None or u.role != JUNKSHOP or request.endpoint == "dashboard":
        return {}
    lst = get_listing(u)
    nums = home_numbers(u, lst, now_local(), today_local())
    return {"bell_count": sum(1 for n in shop_notifications(u, lst, today_local(), nums["views"]) if n["unread"])}


def shop_home():
    u = g.user
    lst = get_listing(u)
    now, today = now_local(), today_local()
    nums = home_numbers(u, lst, now, today)
    notes = shop_notifications(u, lst, today, nums["views"])
    return render_template("dashboard_junkshop.html", lst=lst, now=now, today=today, nums=nums,
                           notifications=notes, bell_count=sum(1 for n in notes if n["unread"]))
