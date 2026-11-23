"""Run once: python seed.py  (creates the barangays and the first CENRO admin)."""
from flask import Flask

from shared.db import db, init_db
from shared.models import CENRO, Barangay, User

STARTER_BARANGAYS = ["Poblacion", "Santa Filomena", "Santo Rosario", "Tibanga", "Puga-an", "Palao"]
ADMIN_EMAIL = "cenro.admin@wastewise.local"
ADMIN_PASSWORD = "admin123"   # prototype only, change before the real pilot

app = Flask(__name__)
init_db(app)

with app.app_context():
    for name in STARTER_BARANGAYS:
        if not Barangay.query.filter_by(name=name).first():
            db.session.add(Barangay(name=name))
    db.session.commit()

    if User.query.filter_by(email=ADMIN_EMAIL).first():
        print("CENRO admin already exists. Nothing changed.")
    else:
        admin = User(name="CENRO Admin", email=ADMIN_EMAIL, role=CENRO)
        admin.set_password(ADMIN_PASSWORD)
        db.session.add(admin)
        db.session.commit()
        print("Created the CENRO admin.")
        print("  Email:   ", ADMIN_EMAIL)
        print("  Password:", ADMIN_PASSWORD)
    print("Barangays in database:", Barangay.query.count())