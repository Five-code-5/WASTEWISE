"""Reset one account's password.

  python reset_password.py                          lists the accounts
  python reset_password.py <username or email> <new password>
"""
import sys

from flask import Flask

from shared.db import db, init_db
from shared.models import User

app = Flask(__name__)
init_db(app)

with app.app_context():
    if len(sys.argv) != 3:
        print(__doc__)
        for user in User.query.order_by(User.id).all():
            print(f"{user.username or '-':20} {user.email:35} {user.role}")
        sys.exit(0)

    key = sys.argv[1].strip().lower()
    new = sys.argv[2]
    user = User.query.filter((db.func.lower(User.username) == key) | (db.func.lower(User.email) == key)).first()
    if user is None:
        print(f"No account with the username or email '{sys.argv[1]}'. Run the script with no arguments to see the list.")
        sys.exit(1)
    if len(new) < 8:
        print("The new password must be at least 8 characters.")
        sys.exit(1)

    user.set_password(new)
    db.session.commit()
    print(f"Password changed for {user.username or user.email} ({user.role}).")
