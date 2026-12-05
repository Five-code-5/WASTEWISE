"""cenro/schedule_helpers.py  (new file)

Small, database-free helpers for the Collection schedules page:
  - time options for the "from / to" dropdowns
  - reading and writing the time window text ("6:00 – 9:00 AM")
  - grouping the one-row-per-day schedules into one row per barangay
  - paging
"""
import re

DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]      # Monday = 0, like the database
CHIP_ORDER = [6, 0, 1, 2, 3, 4, 5]                                   # the design starts the week on Sunday
PER_PAGE = 8


def time_options(first_hour=4, last_hour=20):
    """['4:00 AM', '4:30 AM', ... '8:00 PM']"""
    out = []
    for minutes in range(first_hour * 60, last_hour * 60 + 1, 30):
        h, m = divmod(minutes, 60)
        out.append(f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}")
    return out


def _minutes(label):
    clock, ampm = label.split()
    h, m = (int(x) for x in clock.split(":"))
    return (h % 12) * 60 + m + (720 if ampm == "PM" else 0)


def is_valid_pair(start, end, options):
    """Both are real options and the end is after the start."""
    return start in options and end in options and _minutes(end) > _minutes(start)


_WINDOW = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*(AM|PM)?\s*[–—-]\s*(\d{1,2}):(\d{2})\s*(AM|PM)\s*$", re.I)


def parse_window(text):
    """'6:00 – 9:00 AM' or '5:30 AM - 1:00 PM'  ->  ('6:00 AM', '9:00 AM').  Anything else -> ('', '')."""
    m = _WINDOW.match(text or "")
    if not m:
        return "", ""
    h1, m1, ap1, h2, m2, ap2 = m.groups()
    ap2 = ap2.upper()
    ap1 = (ap1 or ap2).upper()
    return f"{int(h1)}:{m1} {ap1}", f"{int(h2)}:{m2} {ap2}"


def format_window(start, end):
    """('6:00 AM', '9:00 AM') -> '6:00 – 9:00 AM';  ('9:00 AM', '1:00 PM') -> '9:00 AM – 1:00 PM'."""
    if start.split()[1] == end.split()[1]:
        return f"{start.split()[0]} – {end}"
    return f"{start} – {end}"


def group_schedules(rows, status_filter=None):
    """rows = Schedule rows sorted by barangay name then weekday.
    Returns one dict per barangay, newest info included, optionally filtered by 'active' / 'cancelled'."""
    by_barangay = {}
    for s in rows:
        by_barangay.setdefault(s.barangay_id, []).append(s)

    groups = []
    for items in by_barangay.values():
        items.sort(key=lambda s: s.weekday)
        kinds = {s.status for s in items}
        if kinds == {"cancelled"}:
            key, label, tone = "cancelled", "Cancelled", "grey"
        elif kinds == {"on_schedule"}:
            key, label, tone = "active", "Active", "green"
        elif "delayed" in kinds:
            key, label, tone = "active", "Delayed", "amber"
        else:
            key, label, tone = "active", "Partly cancelled", "amber"
        times = []
        for s in items:
            if s.time_note and s.time_note not in times:
                times.append(s.time_note)
        groups.append({
            "barangay": items[0].barangay,
            "days": ", ".join(DAY_SHORT[s.weekday] for s in items),
            "time": " / ".join(times) or "—",
            "status_key": key, "status_label": label, "tone": tone,
            "updated": max(s.updated_at for s in items),
        })
    groups.sort(key=lambda g: g["barangay"].name)
    if status_filter in ("active", "cancelled"):
        groups = [g for g in groups if g["status_key"] == status_filter]
    return groups


def paginate(items, page, per_page=PER_PAGE):
    """Returns (items on this page, current page, total pages)."""
    pages = max(1, -(-len(items) // per_page))
    page = min(max(page or 1, 1), pages)
    return items[(page - 1) * per_page: page * per_page], page, pages


def page_numbers(page, pages, width=5):
    """A short row of page numbers around the current page, e.g. [1, 2, 3] or [4, 5, 6, 7, 8]."""
    start = max(1, min(page - width // 2, pages - width + 1))
    return list(range(start, min(pages, start + width - 1) + 1))
