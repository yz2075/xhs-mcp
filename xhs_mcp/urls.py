from urllib.parse import parse_qs, urlparse

from .models import NoteUrlParts


def parse_note_url(url: str) -> NoteUrlParts:
    parsed = urlparse(url)
    note_id = parsed.path.rstrip("/").split("/")[-1]
    query = parse_qs(parsed.query)
    token = query.get("xsec_token", [None])[0]
    return NoteUrlParts(note_id=note_id, xsec_token=token)
