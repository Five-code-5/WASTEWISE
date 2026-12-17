import os
import ssl
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

ROOT = Path(__file__).resolve().parent.parent

STARTER_BARANGAYS = ["Poblacion", "Santa Filomena", "Santo Rosario", "Tibanga", "Puga-an", "Palao"]


def _load_env_file():
    """Read KEY=VALUE lines from .env (local use). Real environment variables win."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _database_uri():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        return "sqlite:///" + (ROOT / "wastewise.db").as_posix()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+pg8000://" + url[len("postgresql://"):]
    if not url.startswith("postgresql"):
        return url   # urlunsplit would turn sqlite:///C:/x into sqlite:/C:/x
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query)
             if k not in ("sslmode", "channel_binding")]
    return urlunsplit(parts._replace(query=urlencode(query)))


def _starter_data():
    """First start only: add the barangays, and the CENRO admin if ADMIN_PASSWORD is set."""
    from .models import CENRO, Barangay, User

    try:
        for name in STARTER_BARANGAYS:
            if not Barangay.query.filter_by(name=name).first():
                db.session.add(Barangay(name=name))
        db.session.commit()

        password = os.environ.get("ADMIN_PASSWORD", "").strip()
        email = os.environ.get("ADMIN_EMAIL", "cenro.admin@wastewise.local").strip()
        if password and not User.query.filter_by(email=email).first():
            admin = User(name="CENRO Admin", email=email, role=CENRO)
            admin.set_password(password)
            db.session.add(admin)
            db.session.commit()
    except Exception:
        db.session.rollback()


def _sql_default(column):
    default = column.default.arg if column.default is not None and column.default.is_scalar else None
    if isinstance(default, bool):
        return " DEFAULT " + ("TRUE" if default else "FALSE")
    if isinstance(default, (int, float)):
        return f" DEFAULT {default}"
    if isinstance(default, str):
        return " DEFAULT '" + default.replace("'", "''") + "'"
    return ""


def _add_missing_columns():
    """create_all() makes new tables but never adds columns to old ones, so an existing
    database (the online one on Vercel) would break on every new field. Add them here."""
    from sqlalchemy import inspect, text

    found = inspect(db.engine)
    for table in db.metadata.sorted_tables:
        if not found.has_table(table.name):
            continue
        have = {c["name"] for c in found.get_columns(table.name)}
        for column in table.columns:
            if column.name in have:
                continue
            kind = column.type.compile(dialect=db.engine.dialect)
            try:
                db.session.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {kind}{_sql_default(column)}'))
                db.session.commit()
            except Exception:
                db.session.rollback()   # another server instance added it at the same moment


def _rename_old_materials():
    from .models import OLD_MATERIAL_NAMES, ShopMaterial

    try:
        for old, new in OLD_MATERIAL_NAMES.items():
            ShopMaterial.query.filter_by(material=old).update({"material": new})
        db.session.commit()
    except Exception:
        db.session.rollback()


def init_db(app):
    _load_env_file()
    uri = _database_uri()
    app.config["SQLALCHEMY_DATABASE_URI"] = uri
    if uri.startswith("postgresql"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "connect_args": {"ssl_context": ssl.create_default_context()},
            "pool_pre_ping": True,
            "pool_recycle": 240,
        }
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    db.init_app(app)
    with app.app_context():
        db.create_all()
        _add_missing_columns()
        _rename_old_materials()
        _starter_data()
