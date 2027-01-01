"""Finding and checking work emails with Hunter (https://hunter.io)."""

import time
from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.models import ContactStatus

BASE = "https://api.hunter.io/v2"


class HunterError(Exception):
    """The email service failed. The message is shown to users."""


class OptedOut(HunterError):
    """The person asked Hunter not to process their data, so we must not either."""


@dataclass
class Found:
    email: str
    status: ContactStatus
    detail: str  # what the service said, kept as proof


_STATUS = {"valid": ContactStatus.VERIFIED, "invalid": ContactStatus.INVALID}


def status_of(answer: str | None) -> ContactStatus:
    """Anything but a clear yes or no ("accept_all", "unknown", "webmail"...) stays risky."""
    return _STATUS.get(answer or "", ContactStatus.RISKY)


def _get(path: str, client: httpx.Client | None, **params: str) -> dict:
    headers = {"X-API-KEY": get_settings().hunter_api_key}
    try:
        with client or httpx.Client(timeout=30) as http:
            for attempt in range(4):
                r = http.get(f"{BASE}/{path}", params=params, headers=headers)
                if r.status_code != 202:  # 202 means the check is still running
                    break
                time.sleep(3 * (attempt + 1))
            if r.status_code == 451:
                raise OptedOut("This person has opted out")
            if r.status_code == 202:
                return {}
            r.raise_for_status()
            return r.json().get("data") or {}
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        reason = {
            401: "The Hunter key is not valid",
            402: "The Hunter plan has run out of credits",
            429: "The Hunter plan has run out of credits",
        }.get(code, f"The email service returned an error (HTTP {code})")
        raise HunterError(reason) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HunterError("The email service could not be reached") from exc


def find(domain: str, name: str, client: httpx.Client | None = None) -> Found | None:
    words = name.split()
    data = _get(
        "email-finder", client, domain=domain, first_name=words[0], last_name=words[-1]
    )  # fmt: skip
    email = str(data.get("email") or "").lower()
    if not email.endswith(f"@{domain}"):
        return None
    answer = (data.get("verification") or {}).get("status")
    return Found(email, status_of(answer), _detail(email, answer, data.get("score")))


def verify(email: str, client: httpx.Client | None = None) -> Found:
    data = _get("email-verifier", client, email=email)
    answer = data.get("status")
    if str(data.get("email") or email).lower() != email.lower():
        answer = None  # an answer about some other address proves nothing
    return Found(email, status_of(answer), _detail(email, answer, data.get("score")))


def _detail(email: str, answer: str | None, score: object) -> str:
    return f"{email}: {answer or 'not checked'}, score {score if score is not None else 'none'}"
