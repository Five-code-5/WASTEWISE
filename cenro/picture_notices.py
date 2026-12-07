import secrets

from flask import flash, g, redirect, render_template, request, url_for

from shared.db import db
from shared.models import CENRO, MATERIALS, Barangay, PictureNotice
from shared.web import STATIC_DIR, login_required

UPLOAD_DIR = STATIC_DIR / "uploads"
MAX_BYTES = 5 * 1024 * 1024   # 5 MB


def image_ext(data):
    """Work out the real image type from the file's first bytes (no extra packages)."""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def register_picture_notices(app):
    app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES + 1024 * 1024
    try:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

    @app.route("/picture-notices", methods=["GET", "POST"])
    @login_required(roles=(CENRO,))
    def picture_notices():
        barangays = Barangay.query.order_by(Barangay.name).all()

        if request.method == "POST":
            title = (request.form.get("title") or "").strip()
            place = (request.form.get("place") or "").strip()
            note = (request.form.get("note") or "").strip()[:2000] or None
            barangay = db.session.get(Barangay, request.form.get("barangay_id", type=int) or 0)
            materials = [m for m in request.form.getlist("materials") if m in MATERIALS]
            photo = request.files.get("photo")
            data = photo.read(MAX_BYTES + 1) if photo and photo.filename else b""
            ext = image_ext(data) if data else None

            problem = None
            if not data:
                problem = "Choose a photo."
            elif len(data) > MAX_BYTES:
                problem = "The photo must be 5 MB or smaller."
            elif ext is None:
                problem = "The photo must be a JPG, PNG or WebP image."
            elif not title:
                problem = "Give the notice a title."
            elif not place:
                problem = "Say where the place or items are."

            if problem:
                flash(problem, "error")
            else:
                name = secrets.token_hex(12) + ext
                (UPLOAD_DIR / name).write_bytes(data)
                db.session.add(PictureNotice(
                    title=title[:120], place=place[:160], note=note,
                    barangay_id=barangay.id if barangay else None,
                    materials=",".join(materials), filename=name, created_by=g.user.id))
                db.session.commit()
                flash("Notice posted. Junk shops can see it now.", "ok")
            return redirect(url_for("picture_notices"))

        rows = PictureNotice.query.order_by(PictureNotice.created_at.desc()).limit(30).all()
        return render_template("picture_notices.html", rows=rows, barangays=barangays,
                               materials=MATERIALS)

    @app.post("/picture-notices/<int:notice_id>/delete")
    @login_required(roles=(CENRO,))
    def delete_picture_notice(notice_id):
        notice = db.get_or_404(PictureNotice, notice_id)
        (UPLOAD_DIR / notice.filename).unlink(missing_ok=True)
        db.session.delete(notice)
        db.session.commit()
        flash("Notice removed.", "ok")
        return redirect(url_for("picture_notices"))
