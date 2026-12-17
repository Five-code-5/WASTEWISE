from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from .db import db

# Four kinds of accounts. Each website only lets its own roles in.
CENRO, YOUTH, JUNKSHOP, RESIDENT = "cenro", "youth", "junkshop", "resident"
ROLE_LABELS = {
    CENRO: "CENRO admin",
    YOUTH: "Youth Dep. / Partner",
    JUNKSHOP: "Junk shop",
    RESIDENT: "Resident",
}

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
STATUS_LABELS = {"on_schedule": "On schedule", "delayed": "Delayed", "cancelled": "Cancelled"}
EVENT_STATUS_LABELS = {"pending": "Waiting for CENRO", "approved": "Approved", "rejected": "Not approved"}


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Barangay(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    username = db.Column(db.String(60), unique=True, index=True)
    phone = db.Column(db.String(30))
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    org_name = db.Column(db.String(120))          # partner organization or shop name
    barangay_id = db.Column(db.Integer, db.ForeignKey("barangay.id"))
    address = db.Column(db.String(255))
    permit_no = db.Column(db.String(80))
    permit_expiry = db.Column(db.Date)
    approval = db.Column(db.String(10), nullable=False, default="approved")  # approved / pending / rejected
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    avatar = db.Column(db.String(80))     # profile photo file name (also a cache-busting token)
    # Files are kept in the database: Vercel can't write to disk.
    avatar_data = db.deferred(db.Column(db.LargeBinary))
    avatar_mime = db.Column(db.String(30))
    permit_data = db.deferred(db.Column(db.LargeBinary))
    permit_mime = db.Column(db.String(30))
    permit_name = db.Column(db.String(120))       # file name the shop uploaded
    permit_sent_at = db.Column(db.DateTime)       # last time a permit was submitted
    reviewed_at = db.Column(db.DateTime)          # last CENRO approve/reject
    review_note = db.Column(db.String(255))       # CENRO's note to the junk shop

    barangay = db.relationship("Barangay")

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

    @property
    def role_label(self):
        return ROLE_LABELS.get(self.role, self.role)

    @property
    def initials(self):
        parts = (self.org_name or self.name or "?").split()
        return "".join(p[0] for p in parts[:2]).upper()

    def permit_state(self, today):
        """'missing', 'expired' or 'valid'. CENRO checks this before approving a junk shop."""
        if not self.permit_no or not self.permit_expiry:
            return "missing"
        return "expired" if self.permit_expiry < today else "valid"


class Schedule(db.Model):
    """One pickup day for one barangay. A barangay can have several rows."""
    __table_args__ = (db.UniqueConstraint("barangay_id", "weekday", name="uq_schedule_day"),)

    id = db.Column(db.Integer, primary_key=True)
    barangay_id = db.Column(db.Integer, db.ForeignKey("barangay.id"), nullable=False)
    weekday = db.Column(db.Integer, nullable=False)              # Monday = 0
    time_note = db.Column(db.String(120))
    status = db.Column(db.String(20), nullable=False, default="on_schedule")
    status_note = db.Column(db.String(255))                      # shown to residents when delayed or cancelled
    memo_ref = db.Column(db.String(80)) 
    collects = db.Column(db.String(300))                         # CENRO memo reference
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    updated_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    barangay = db.relationship("Barangay")

    @property
    def weekday_name(self):
        return WEEKDAYS[self.weekday]

    @property
    def status_label(self):
        return STATUS_LABELS.get(self.status, self.status)


class Preference(db.Model):
    """Reminder settings for one user (shown on the Resident Schedule page)."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), unique=True, nullable=False)
    remind_day_before = db.Column(db.Boolean, nullable=False, default=True)
    notify_delays = db.Column(db.Boolean, nullable=False, default=True)
    notify_events = db.Column(db.Boolean, nullable=False, default=True)
    notify_event_requests = db.Column(db.Boolean, nullable=False, default=True)
    notify_shop_requests = db.Column(db.Boolean, nullable=False, default=True)
    remind_same_day = db.Column(db.Boolean, nullable=False, default=True)       # resident
    notify_verification = db.Column(db.Boolean, nullable=False, default=True)   # junk shop
    notify_listing = db.Column(db.Boolean, nullable=False, default=True)        # junk shop


class Event(db.Model):
    """A clean-up event proposed by a Youth Dep. / partner and approved by CENRO."""
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    place = db.Column(db.String(160), nullable=False)
    barangay_id = db.Column(db.Integer, db.ForeignKey("barangay.id"))   # None = whole city
    event_date = db.Column(db.Date, nullable=False)
    time_note = db.Column(db.String(80))
    status = db.Column(db.String(10), nullable=False, default="pending")
    review_note = db.Column(db.String(255))
    proposer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    recyclables = db.Column(db.String(40))    # material residents may bring, None = not needed
    quantity = db.Column(db.String(60))

    barangay = db.relationship("Barangay")
    proposer = db.relationship("User", foreign_keys=[proposer_id])

    @property
    def status_label(self):
        return EVENT_STATUS_LABELS.get(self.status, self.status)

class EventInterest(db.Model):
    """A resident who marked 'I'm interested' on an approved event."""
    __table_args__ = (db.UniqueConstraint("event_id", "user_id", name="uq_event_interest"),)

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("event.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    event = db.relationship("Event")
    user = db.relationship("User")

# Materials junk shops can list, and the short name used on chips and filters.
MATERIALS = ["Plastic bottles", "Paper and newspapers", "Metal scraps", "Glass bottles", "Cardboard", "Aluminum cans",
             "Copper and brass", "E-waste", "Other"]
MATERIAL_SHORT = {"Plastic bottles": "Plastic", "Paper and newspapers": "Paper", "Metal scraps": "Metal",
                  "Glass bottles": "Glass", "Cardboard": "Cardboard", "Aluminum cans": "Cans",
                  "Copper and brass": "Copper", "E-waste": "E-waste", "Other": "Other"}
# Names used before the hi-fi redesign, renamed once at start-up (shared/db.py).
OLD_MATERIAL_NAMES = {"PET bottles": "Plastic bottles", "Metal": "Metal scraps", "Cans": "Aluminum cans",
                      "Paper/Cardboard": "Paper and newspapers"}


class PictureNotice(db.Model):
    """A photo notice from CENRO about a place or collected items useful to junk shops."""
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    note = db.Column(db.Text)
    place = db.Column(db.String(160), nullable=False)
    barangay_id = db.Column(db.Integer, db.ForeignKey("barangay.id"))   # None = whole city
    materials = db.Column(db.String(255), nullable=False, default="")   # comma separated
    filename = db.Column(db.String(80), nullable=False)
    image_data = db.deferred(db.Column(db.LargeBinary))   # the photo itself, stored in the database
    image_mime = db.Column(db.String(30))
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    barangay = db.relationship("Barangay")

    @property
    def materials_list(self):
        return [m for m in (self.materials or "").split(",") if m]

def _clock(t):
    return t.strftime("%I:%M %p").lstrip("0")


class ShopListing(db.Model):
    """What residents see about a junk shop besides its account details. One row per shop."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), unique=True, nullable=False)
    opens_at = db.Column(db.Time)
    closes_at = db.Column(db.Time)
    listed = db.Column(db.Boolean, nullable=False, default=True)   # the shop can hide itself
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    open_now = db.Column(db.Boolean, nullable=False, default=True)  # "Currently open" switch: off = closed today
    buying = db.Column(db.Boolean, nullable=False, default=True)    # "Currently buying" switch
    lat = db.Column(db.Float)                                       # map pin
    lng = db.Column(db.Float)
    photo_data = db.deferred(db.Column(db.LargeBinary))
    photo_mime = db.Column(db.String(30))
    photo_name = db.Column(db.String(120))

    def is_open(self, now):
        """True/False, or None when no hours are set."""
        if self.open_now is False:
            return False
        if not self.opens_at or not self.closes_at:
            return None
        if self.opens_at <= self.closes_at:
            return self.opens_at <= now < self.closes_at
        return now >= self.opens_at or now < self.closes_at   # open past midnight

    def hours_text(self, now):
        state = self.is_open(now)
        if state is None:
            return ""
        if state:
            return f"Open until {_clock(self.closes_at)}"
        return f"Opens at {_clock(self.opens_at)}" if self.opens_at and self.open_now is not False else "Closed today"


class ShopMaterial(db.Model):
    """One material a junk shop accepts, with an optional price."""
    __table_args__ = (db.UniqueConstraint("shop_id", "material", name="uq_shop_material"),)

    id = db.Column(db.Integer, primary_key=True)
    shop_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    material = db.Column(db.String(40), nullable=False)          # one of MATERIALS
    price_per_kg = db.Column(db.Numeric(10, 2))
    note = db.Column(db.String(120))
    accepted = db.Column(db.Boolean, nullable=False, default=True)   # off = listed but not buying now
    photo_title = db.Column(db.String(120))
    photo_data = db.deferred(db.Column(db.LargeBinary))
    photo_mime = db.Column(db.String(30))
    created_at = db.Column(db.DateTime, default=utcnow)

    @property
    def short(self):
        return MATERIAL_SHORT.get(self.material, self.material)


class ShopView(db.Model):
    """A resident opened a junk shop's details (the "Resident views" number)."""
    id = db.Column(db.Integer, primary_key=True)
    shop_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    viewer_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)


User.listing = db.relationship(ShopListing, uselist=False)
User.shop_materials = db.relationship(ShopMaterial, order_by=ShopMaterial.id)
