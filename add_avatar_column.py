"""Run once: python add_avatar_column.py  (adds the avatar column to the user table, keeps all your data)."""
from flask import Flask
from sqlalchemy import inspect, text

from shared.db import db, init_db

app = Flask(__name__)
init_db(app)

with app.app_context():
    existing = [c["name"] for c in inspect(db.engine).get_columns("user")]
    if "avatar" in existing:
        print("Column avatar already exists")
    else:
        db.session.execute(text('ALTER TABLE "user" ADD COLUMN avatar VARCHAR(80)'))
        db.session.commit()
        print("Added column avatar")
