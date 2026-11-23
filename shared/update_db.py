"""Run once: python update_db.py  (adds the new account columns, keeps all your data)."""
from flask import Flask
from sqlalchemy import inspect, text

from shared.db import db, init_db
from shared.models import User

app = Flask(__name__)
init_db(app)

NEW_COLUMNS = {
    "username": "VARCHAR(60)",
    "address": "VARCHAR(255)",
    "permit_no": "VARCHAR(80)",
    "permit_expiry": "DATE",
    "approval": "VARCHAR(10) NOT NULL DEFAULT 'approved'",
}

with app.app_context():
    existing = [c["name"] for c in inspect(db.engine).get_columns("user")]
    for name, kind in NEW_COLUMNS.items():
        if name not in existing:
            db.session.execute(text(f'ALTER TABLE "user" ADD COLUMN {name} {kind}'))
            print("Added column", name)
    db.session.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS ix_user_username ON "user" (username)'))
    db.session.commit()

    # give every existing account a username made from its email
    for user in User.query.filter(User.username.is_(None)).all():
        base = user.email.split("@")[0].lower()
        name, n = base, 2
        while User.query.filter_by(username=name).first():
            name, n = f"{base}{n}", n + 1
        user.username = name
    db.session.commit()

    print()
    for user in User.query.order_by(User.id).all():
        print(f"{user.username:20} {user.email:35} {user.role:10} {user.approval}")