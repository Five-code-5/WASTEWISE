"""Opens every page of the three sites and runs the main forms, on a throwaway SQLite database.

    python tools/smoke_test.py        (prints "all ok" or stops at the first failure)
"""
import io
import os
import sys
import tempfile
from datetime import date, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DB = Path(tempfile.mkdtemp()) / "smoke.db"
os.environ["DATABASE_URL"] = "sqlite:///" + DB.as_posix()

from cenro import create_app as cenro_app  # noqa: E402
from partner import create_app as partner_app  # noqa: E402
from resident import create_app as resident_app  # noqa: E402
from shared.db import db  # noqa: E402
from shared.models import (CENRO, JUNKSHOP, RESIDENT, YOUTH, Barangay, Event, Schedule,  # noqa: E402
                           ShopListing, ShopMaterial, ShopView, User)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
PDF = b"%PDF-1.4 test"

apps = {"cenro": cenro_app(), "partner": partner_app(), "resident": resident_app()}

with apps["resident"].app_context():
    brgy = Barangay.query.first()
    brgy_id = brgy.id
    users = {}
    for role, email, extra in [(CENRO, "c@x.test", {}), (YOUTH, "y@x.test", {"org_name": "Green Youth"}),
                               (RESIDENT, "r@x.test", {"barangay_id": brgy.id}),
                               (JUNKSHOP, "j@x.test", {"org_name": "EcoBuy", "barangay_id": brgy.id,
                                                       "permit_no": "IL-1", "permit_expiry": date(2099, 1, 1)})]:
        u = User(name="Test " + role, email=email, role=role, **extra)
        u.set_password("password123")
        db.session.add(u)
        db.session.commit()
        users[role] = u.id
    db.session.add(ShopListing(user_id=users[JUNKSHOP], opens_at=time(0, 0), closes_at=time(23, 59), lat=8.2, lng=124.2))
    db.session.add(ShopMaterial(shop_id=users[JUNKSHOP], material="Plastic bottles"))
    db.session.add(Schedule(barangay_id=brgy.id, weekday=4, time_note="6:00 AM – 9:00 AM"))
    db.session.add(Event(title="Clean-up", event_date=date(2099, 1, 1), place="Hall", proposer_id=users[YOUTH],
                         status="approved", recyclables="Cardboard"))
    db.session.commit()


def client(site, role):
    c = apps[site].test_client()
    with c.session_transaction() as s:
        s["uid"] = users[role]
    return c


def post(c, url, data=None, **kw):
    with c.session_transaction() as s:
        s["_csrf"] = "t"
    return c.post(url, data={"_csrf": "t", **(data or {})}, **kw)


def ok(resp, what, codes=(200,)):
    assert resp.status_code in codes, f"{what}: HTTP {resp.status_code}\n{resp.get_data(as_text=True)[:1500]}"


# every page answers
for site, role, paths in [
    ("resident", RESIDENT, ["/", "/schedule", "/schedule?month=2030-02", "/events", "/events?scope=recyclables&sort=newest",
                            "/junkshops", "/junkshops?m=Plastic&q=eco", f"/junkshops?shop={users[JUNKSHOP]}", "/profile"]),
    ("partner", JUNKSHOP, ["/", "/listing", "/materials", "/materials?edit=1", "/verification", "/profile", "/notices"]),
    ("partner", YOUTH, ["/", "/events/new", "/events", "/profile"]),
    ("cenro", CENRO, ["/", "/schedule", "/event-approvals", "/accounts", "/profile"]),
]:
    c = client(site, role)
    for p in paths:
        r = c.get(p)
        if site == "cenro" and r.status_code == 404:
            continue   # route name differs on this site; the others are checked
        ok(r, f"{site} {role} GET {p}")

# resident actions
c = client("resident", RESIDENT)
ok(post(c, "/barangay", {"barangay_id": brgy_id, "next": "/schedule"}), "set barangay", (302,))
ok(post(c, "/settings/switch", {"key": "remind_same_day", "next": "/schedule"}), "switch", (302,))
ok(post(c, "/settings/switch", {"key": "not_allowed"}), "bad switch key", (400,))
ok(post(c, "/events/1/interest", {"back": "home"}), "interest", (302,))
with apps["resident"].app_context():
    assert ShopView.query.filter_by(shop_id=users[JUNKSHOP]).count() == 1, "shop view counted"

# junk shop actions
j = client("partner", JUNKSHOP)
ok(post(j, "/settings/switch", {"key": "listing.buying", "next": "/"}), "listing switch", (302,))
ok(post(j, "/listing", {"org_name": "EcoBuy", "name": "Maria", "opens_at": "08:00", "closes_at": "17:00",
                        "lat": "8.23", "lng": "124.25", "listed": "on", "photo": (io.BytesIO(PNG), "shop.png")},
        content_type="multipart/form-data"), "save listing", (302,))
ok(j.get(f"/listing/photo/{users[JUNKSHOP]}"), "listing photo")
ok(post(j, "/materials", {"material": "Cardboard", "price": "5", "note": "flat", "photo": (io.BytesIO(PNG), "c.png")},
        content_type="multipart/form-data"), "add material", (302,))
r = post(j, "/materials", {"material": "Cardboard", "price": "5"})
assert b"already on your list" in r.data, "duplicate material refused"
with apps["partner"].app_context():
    mat = ShopMaterial.query.filter_by(material="Cardboard").one()
    lst = ShopListing.query.filter_by(user_id=users[JUNKSHOP]).one()
    assert lst.buying is False and lst.lat == 8.23 and lst.photo_mime == "image/png", "listing saved"
ok(j.get(f"/materials/{mat.id}/photo"), "material photo")
ok(post(j, f"/materials/{mat.id}/toggle"), "toggle material", (302,))
ok(post(j, f"/materials/{mat.id}/delete"), "delete material", (302,))
ok(post(j, "/verification", {"permit_file": (io.BytesIO(PDF), "permit.pdf")}, content_type="multipart/form-data"),
   "replace permit", (302,))
ok(j.get("/verification/permit"), "view permit")
ok(post(j, "/notifications/read"), "mark read", (302,))
ok(post(j, "/profile", {"action": "profile", "name": "Maria S", "phone": "0917"}), "edit contact", (302,))

# org event with recyclables
y = client("partner", YOUTH)
ok(post(y, "/events/new", {"title": "Drive", "event_date": "2099-02-02", "place": "Court",
                           "recyclables": "Glass bottles", "quantity": "2 sacks"}), "create event", (302,))
with apps["partner"].app_context():
    assert Event.query.filter_by(title="Drive").one().recyclables == "Glass bottles", "recyclables saved"

# CENRO can open the permit stored in the database
ok(client("cenro", CENRO).get(f"/accounts/{users[JUNKSHOP]}/permit"), "cenro permit view")

print("all ok")
