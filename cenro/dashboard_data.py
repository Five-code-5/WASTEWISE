"""cenro/dashboard_data.py  (new file)

Fills the parts of the new CENRO dashboard that had no data yet:
  - the small "+N this month" notes and trend lines on the four number cards
  - the Notifications list and the bell badge
  - the 6-month "Detailed report" chart (and its CSV download)

Everything is worked out from tables you already have (events, users, schedules).
Two honest limits of the current database:
  * It does not store WHEN an event or a junk shop was approved, only when it was
    submitted. So the report counts requests by the month they were submitted.
  * It does not store which notifications CENRO has read. "Mark all read" is
    remembered in the browser session instead (see notifications_read in __init__.py).
If you want exact approval dates later, add reviewed_at / approved_at columns.
"""
import csv
import io
from calendar import month_abbr, month_name
from datetime import date, datetime, time, timedelta

from shared.models import JUNKSHOP, YOUTH, Event, Schedule, User

# created_at / updated_at are saved in UTC. The Philippines is UTC+8.
LOCAL_OFFSET = timedelta(hours=8)
PARTNER_ROLES = (YOUTH, JUNKSHOP)


# ---------- small helpers (no database in these) ----------
def local_midnight_utc(day):
    """The moment a local calendar day starts, expressed in UTC."""
    return datetime.combine(day, time.min) - LOCAL_OFFSET


def last_months(today, count=6):
    """[(year, month), ...] oldest first, ending with the current month."""
    year, month = today.year, today.month
    out = []
    for _ in range(count):
        out.append((year, month))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return out[::-1]


def month_of(utc_stamp):
    local = utc_stamp + LOCAL_OFFSET
    return (local.year, local.month)


def weekly_counts(stamps, now, weeks=6):
    """How many timestamps fall in each of the last `weeks` weeks (oldest first)."""
    counts = [0] * weeks
    for stamp in stamps:
        age = (now - stamp).days // 7
        if 0 <= age < weeks:
            counts[weeks - 1 - age] += 1
    return counts


def ago(when, now):
    """'5 min ago', '1 hour ago', 'Yesterday', 'Nov 24'."""
    seconds = (now - when).total_seconds()
    if seconds < 60:
        return "Just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        hours = int(seconds // 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    local_when = when + LOCAL_OFFSET
    if ((now + LOCAL_OFFSET).date() - local_when.date()).days == 1:
        return "Yesterday"
    return f"{local_when.strftime('%b')} {local_when.day}"


# ---------- 1. the four number cards ----------
def build_stats(today, now):
    """Extra keys for the `stats` dict: *_delta (text) and *_trend (6 weekly numbers)."""
    start_today = local_midnight_utc(today)
    start_month = local_midnight_utc(today.replace(day=1))
    since = now - timedelta(weeks=6)

    schedules = Schedule.query.filter(Schedule.updated_at >= since).all()
    events = Event.query.filter(Event.created_at >= since).all()
    shops = User.query.filter(User.role == JUNKSHOP, User.created_at >= since).all()
    partners = User.query.filter(User.role.in_(PARTNER_ROLES), User.created_at >= since).all()

    return {
        "schedules_delta": f"{sum(1 for s in schedules if s.updated_at >= start_month)} updated this month",
        "schedules_trend": weekly_counts([s.updated_at for s in schedules], now),
        "events_delta": f"{sum(1 for e in events if e.status == 'pending' and e.created_at >= start_today)} new today",
        "events_trend": weekly_counts([e.created_at for e in events], now),
        "shops_delta": f"{sum(1 for u in shops if u.approval == 'pending' and u.created_at >= start_today)} new today",
        "shops_trend": weekly_counts([u.created_at for u in shops], now),
        "partners_delta": f"+{sum(1 for u in partners if u.approval == 'approved' and u.created_at >= start_month)} this month",
        "partners_trend": weekly_counts([u.created_at for u in partners], now),
    }


# ---------- 2. notifications ----------
def build_notifications(now, seen_at, limit=4, flags=None):
    """Returns (the newest `limit` notifications, how many are unread in total).

    seen_at = when CENRO last pressed "Mark all read" (None = never).
    flags   = the two switches on the Profile page, e.g. {"event_requests": True, "shop_requests": False}
              (None = both on).
    """
    flags = flags or {}
    since = now - timedelta(days=30)
    found = []   # (time, kind, title)

    if flags.get("event_requests", True):
        for e in Event.query.filter(Event.created_at >= since).order_by(Event.created_at.desc()).limit(8):
            found.append((e.created_at, "event", f"{e.proposer.org_name or e.proposer.name} submitted an event"))
    if flags.get("shop_requests", True):
        for u in User.query.filter(User.role == JUNKSHOP, User.created_at >= since).order_by(User.created_at.desc()).limit(8):
            found.append((u.created_at, "shop", f"{u.org_name or u.name} submitted a permit"))
    for u in User.query.filter(User.role == YOUTH, User.created_at >= since).order_by(User.created_at.desc()).limit(8):
        found.append((u.created_at, "people", f"{u.org_name or u.name} registered an account"))
    for s in Schedule.query.filter(Schedule.updated_at >= since).order_by(Schedule.updated_at.desc()).limit(8):
        found.append((s.updated_at, "calendar", f"Schedule for {s.barangay.name} was updated"))

    found.sort(key=lambda item: item[0], reverse=True)
    items = [{"kind": kind, "title": title, "when": ago(when, now),
              "unread": seen_at is None or when > seen_at}
             for when, kind, title in found]
    return items[:limit], sum(1 for item in items if item["unread"])


# ---------- 3. six-month report ----------
def build_report(today):
    months = last_months(today, 6)
    position = {ym: i for i, ym in enumerate(months)}
    first = local_midnight_utc(date(months[0][0], months[0][1], 1))
    approved, rejected, verified = [0] * 6, [0] * 6, [0] * 6

    for e in Event.query.filter(Event.created_at >= first, Event.status.in_(("approved", "rejected"))):
        i = position.get(month_of(e.created_at))
        if i is not None:
            (approved if e.status == "approved" else rejected)[i] += 1
    for u in User.query.filter(User.role == JUNKSHOP, User.approval == "approved", User.created_at >= first):
        i = position.get(month_of(u.created_at))
        if i is not None:
            verified[i] += 1

    return {
        "label": f"{month_name[today.month]} {today.year}",
        "months": [month_abbr[m] for _, m in months],
        "full_months": [f"{month_name[m]} {y}" for y, m in months],
        "approved": approved, "rejected": rejected, "verified": verified,
    }


def report_csv(report):
    """The Export button: the same numbers as the chart, as a CSV file for Excel."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Month", "Events approved", "Events rejected", "Junk shops verified"])
    for i, name in enumerate(report["full_months"]):
        writer.writerow([name, report["approved"][i], report["rejected"][i], report["verified"][i]])
    return out.getvalue()
