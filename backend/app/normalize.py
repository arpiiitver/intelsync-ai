"""Turning names and addresses into comparable keys."""

import re
import unicodedata
from urllib.parse import urlsplit

_LEGAL_SUFFIXES = {
    "co", "company", "corp", "corporation", "gmbh", "inc", "incorporated", "limited", "llc",
    "llp", "ltd", "plc", "private", "pte", "pty", "pvt",
}  # fmt: skip


def normalize_name(name: str) -> str:
    """ "Apollo Hospitals Pvt. Ltd." -> "apollo hospitals". Keeps non-Latin scripts."""
    folded = unicodedata.normalize("NFKC", name).casefold().replace("&", " and ")
    # Category M keeps the vowel signs that Indic scripts need.
    kept = "".join(c if c.isalnum() or unicodedata.category(c)[0] == "M" else " " for c in folded)
    words = kept.split()
    while len(words) > 1 and words[-1] in _LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words)


_HONORIFICS = {"mr", "mrs", "ms", "miss", "dr", "prof", "shri", "smt", "sri", "ca", "cs", "adv"}


def normalize_person(name: str) -> str:
    """ "Dr. Priya R. Sharma" -> "priya r sharma"."""
    words = normalize_name(name).split()
    while len(words) > 2 and words[0] in _HONORIFICS:
        words.pop(0)
    return " ".join(words)


def parse_website(raw: str) -> tuple[str, str]:
    """Return (url, domain) for a website typed by a person, or raise ValueError."""
    raw = raw.strip()
    url = raw if re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.I) else f"https://{raw}"
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
        port = parts.port
    except ValueError as exc:  # includes UnicodeError from the idna codec
        raise ValueError("Enter a valid website address") from exc
    if parts.scheme.lower() not in {"http", "https"} or parts.username or port not in {
        None, 80, 443,
    }:  # fmt: skip
        raise ValueError("Enter a valid website address")
    label = r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
    if not re.fullmatch(rf"({label}\.)+(?=[a-z0-9-]*[a-z]){label}", host) or len(host) > 253:
        raise ValueError("Enter a valid website address")
    return f"{parts.scheme.lower()}://{host}{parts.path or '/'}", host.removeprefix("www.")
