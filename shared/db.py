import os
from pathlib import Path

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

BASE_DIR = Path(__file__).resolve().parent.parent


def init_db(app):
    """Connect a Flask app to the shared database file in the project root."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        url = "sqlite:///" + (BASE_DIR / "wastewise.db").as_posix()
    elif url.startswith("postgres://"):  # Neon later
        url = url.replace("postgres://", "postgresql://", 1)

    app.config["SQLALCHEMY_DATABASE_URI"] = url
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    db.init_app(app)

    from . import models  # noqa: F401  (makes sure every table is known)
    with app.app_context():
        db.create_all()