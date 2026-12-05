"""cenro/account_helpers.py  (new file)

Small helpers for the Accounts page. None of these touch the database directly,
so they are easy to test.
"""
import re
import secrets

# no look-alike characters (0/O, 1/l/I) so a password read out loud or copied by eye is not mistyped
PASSWORD_LETTERS = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PERMIT_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg")


def make_temp_password(length=10):
    return "".join(secrets.choice(PASSWORD_LETTERS) for _ in range(length))


def make_username(email, is_taken):
    """The new design has no username box, so build one from the email.
    is_taken(name) -> True when that username already exists."""
    base = re.sub(r"[^a-z0-9._-]", "", email.split("@")[0].lower())[:24]
    if len(base) < 3:
        base = (base + "user")[:24]
    name, n = base, 1
    while is_taken(name):
        n += 1
        name = f"{base}{n}"
    return name


def initials(text):
    """'Green Youth Organization' -> 'GY'.   'Lea' -> 'L'."""
    words = [w for w in re.split(r"\s+", (text or "").strip()) if w]
    return "".join(w[0] for w in words[:2]).upper() or "?"


def permit_path(folder, user_id):
    """The uploaded permit file of a junk shop, or None. Files are saved as <user id>.<ext>."""
    for ext in PERMIT_EXTENSIONS:
        candidate = folder / f"{int(user_id)}{ext}"
        if candidate.is_file():
            return candidate
    return None
