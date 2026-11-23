from flask import render_template

from shared.models import JUNKSHOP, PictureNotice
from shared.web import login_required


def register_notices(app):
    @app.get("/notices")
    @login_required(roles=(JUNKSHOP,))
    def notices():
        rows = PictureNotice.query.order_by(PictureNotice.created_at.desc()).limit(30).all()
        return render_template("notices.html", rows=rows)