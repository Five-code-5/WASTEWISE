import calendar as _calendar
from datetime import datetime, timedelta, timezone

from .db import db
from .models import STATUS_LABELS, WEEKDAYS, Preference

# Philippine time (UTC+8, no daylight saving), so no extra packages are needed.
PH_TZ = timezone(timedelta(hours=8))


def today_local():
    return datetime.now(PH_TZ).date()


def now_local():
    return datetime.now(PH_TZ).time()


def next_pickup(schedules, today=None):
    """Soonest pickup among a barangay's schedule rows, or None."""
    today = today or today_local()
    best = None
    for s in schedules:
        days_ahead = (s.weekday - today.weekday()) % 7
        when = today + timedelta(days=days_ahead)
        if best is None or when < best[0]:
            best = (when, s, days_ahead)
    if best is None:
        return None
    when, s, days_ahead = best
    if days_ahead == 0:
        label = "Today"
    elif days_ahead == 1:
        label = "Tomorrow"
    else:
        label = f"In {days_ahead} days"
    return {
        "date": when,
        "weekday_name": WEEKDAYS[s.weekday],
        "label": label,
        "days_away": days_ahead,
        "status": s.status,
        "status_label": s.status_label,
        "status_note": s.status_note,
        "time_note": s.time_note,
    }


def upcoming_pickups(schedules, count=4, today=None):
    """The next few pickup dates, soonest first. Only the first one carries the posted status."""
    today = today or today_local()
    items = []
    for s in schedules:
        first = today + timedelta(days=(s.weekday - today.weekday()) % 7)
        for week in range(count):
            items.append((first + timedelta(days=7 * week), s, week))
    items.sort(key=lambda x: x[0])
    result = []
    for when, s, week in items[:count]:
        status = s.status if week == 0 else "on_schedule"
        result.append({
            "date": when,
            "weekday_name": WEEKDAYS[s.weekday],
            "time_note": s.time_note,
            "status": status,
            "status_label": STATUS_LABELS[status],
            "days_away": (when - today).days,
        })
    return result


def month_grid(schedules, year, month, today=None, firstweekday=0):
    """Weeks of day cells for one month (Monday first, or 6 for Sunday first), marking pickup days."""
    today = today or today_local()
    by_day = {s.weekday: s for s in schedules}
    first_dates = {s.weekday: today + timedelta(days=(s.weekday - today.weekday()) % 7)
                   for s in schedules}
    weeks = []
    for week in _calendar.Calendar(firstweekday=firstweekday).monthdatescalendar(year, month):
        row = []
        for d in week:
            s = by_day.get(d.weekday())
            late = bool(s and s.status != "on_schedule" and d == first_dates[d.weekday()])
            row.append({"date": d, "day": d.day, "in_month": d.month == month, "today": d == today,
                        "pickup": s is not None, "late": late})
        weeks.append(row)
    return weeks


def get_prefs(user):
    prefs = Preference.query.filter_by(user_id=user.id).first()
    if prefs is None:
        prefs = Preference(user_id=user.id)
        db.session.add(prefs)
        db.session.commit()
    return prefs