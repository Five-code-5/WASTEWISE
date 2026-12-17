"""Uploaded files (photos, permits) are kept in the database, because Vercel can't write to disk."""
from flask import Response

MAX_BYTES = 5 * 1024 * 1024
# The type is read from the file's first bytes, not from its name.
MAGIC = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png", b"%PDF-": "application/pdf"}
IMAGES = ("image/jpeg", "image/png")
DOCUMENTS = IMAGES + ("application/pdf",)


def read_upload(file, allowed=IMAGES):
    """Returns (bytes, mime, problem). problem is None when the file is fine."""
    data = file.stream.read(MAX_BYTES + 1) if file and file.filename else b""
    if not data:
        return None, None, "Choose a file first."
    if len(data) > MAX_BYTES:
        return None, None, "The file must be 5 MB or smaller."
    mime = next((m for magic, m in MAGIC.items() if data.startswith(magic)), None)
    if mime not in allowed:
        return None, None, "Use a JPG or PNG photo." if allowed == IMAGES else "Use a JPG, PNG or PDF file."
    return data, mime, None


def send_bytes(data, mime, name=None):
    headers = {"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"}
    if name:
        headers["Content-Disposition"] = 'inline; filename="' + name.replace('"', "") + '"'
    return Response(data, mimetype=mime, headers=headers)


def _selfcheck():
    class F:
        def __init__(self, data, filename="x"):
            import io
            self.stream, self.filename = io.BytesIO(data), filename
    assert read_upload(F(b"\x89PNG\r\n\x1a\nrest"))[1] == "image/png"
    assert read_upload(F(b"%PDF-1.4"))[2] is not None                    # PDF is not a photo
    assert read_upload(F(b"%PDF-1.4"), DOCUMENTS)[1] == "application/pdf"
    assert read_upload(F(b"GIF89a"))[2] is not None
    assert read_upload(None)[2] == "Choose a file first."


if __name__ == "__main__":
    _selfcheck()
    print("ok")
