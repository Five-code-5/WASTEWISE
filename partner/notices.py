from flask import Response, abort, render_template

from shared.db import db
from shared.models import JUNKSHOP, PictureNotice
from shared.web import login_required


def register_notices(app):
    @app.get("/notices")
    @login_required(roles=(JUNKSHOP,))
    def notices():
        rows = PictureNotice.query.order_by(PictureNotice.created_at.desc()).limit(30).all()
        return render_template("notices.html", rows=rows)

    @app.get("/notice-photo/<int:notice_id>")
    @login_required(roles=(JUNKSHOP,))
    def notice_photo(notice_id):
        notice = db.get_or_404(PictureNotice, notice_id)
        if not notice.image_data:
            abort(404)
        return Response(notice.image_data, mimetype=notice.image_mime or "image/jpeg",
                        headers={"Cache-Control": "private, max-age=86400"})
