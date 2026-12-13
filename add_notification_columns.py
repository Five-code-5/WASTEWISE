"""add_notification_columns.py  (optional, run ONCE, from the main project folder)

Adds the two columns the Profile switches need to the Preference table of an EXISTING database:
    python add_notification_columns.py
Make a copy of your database file first. Written for SQLite (the usual choice for a small Flask project).
"""
from sqlalchemy import inspect, text

from cenro import create_app
from shared.db import db

app = create_app()
with app.app_context():
    existing = {col["name"] for col in inspect(db.engine).get_columns("preference")}
    for name in ("notify_event_requests", "notify_shop_requests"):
        if name in existing:
            print(name, "is already there")
        else:
            db.session.execute(text(f"ALTER TABLE preference ADD COLUMN {name} BOOLEAN NOT NULL DEFAULT 1"))
            print("added", name)
    db.session.commit()
print("done")
