"""Fetching pages politely and safely.

Website addresses come from users and search results, so every connection is checked: it may
only reach public internet addresses, never this machine or its private network.
"""

import contextlib
import ipaddress
import socket
import time
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpcore
import httpx

from app.config import get_settings
from app.research.text import Page, parse_html

USER_AGENT = "Mozilla/5.0 (compatible; IntelSyncBot/2.0)"
MAX_BYTES = 3_000_000
MAX_SECONDS = 45  # for one page, so a site that trickles bytes cannot hold up the queue
THIN_TEXT = 400  # fewer characters than this usually means the page needs JavaScript


class FetchError(Exception):
    """A page could not be read. The message is shown to users."""


def public_addresses(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise httpcore.ConnectError(f"cannot find {host}") from exc
    addresses = list(dict.fromkeys(info[4][0] for info in infos))
    if not addresses or not all(ipaddress.ip_address(a).is_global for a in addresses):
        raise httpcore.ConnectError(f"{host} is not a public address")
    return addresses


class _PublicOnly(httpcore.SyncBackend):
    """Connects to the exact address it checked, so DNS cannot change in between."""

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        last: Exception = httpcore.ConnectError("no address")
        for address in public_addresses(host, port)[:3]:
            try:
                return super().connect_tcp(address, port, timeout, local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                last = exc
        raise last


def public_client() -> httpx.Client:
    transport = httpx.HTTPTransport(retries=1)
    # httpx has no public setting for this. test_web.py proves that it takes effect.
    transport._pool._network_backend = _PublicOnly()
    return httpx.Client(
        transport=transport,
        timeout=httpx.Timeout(15, connect=10),
        follow_redirects=True,
        max_redirects=5,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        trust_env=False,
    )


def read_limited(r: httpx.Response) -> bytes:
    started = time.monotonic()
    body = bytearray()
    for chunk in r.iter_bytes():
        body += chunk
        if len(body) > MAX_BYTES:
            break
        if time.monotonic() - started > MAX_SECONDS:
            raise FetchError(f"{r.url.host} took too long to answer")
    return bytes(body)


@dataclass
class Response:
    url: str
    status: int
    text: str


class Crawler:
    """Reads pages from one website. Use as a context manager."""

    def __init__(self, client: httpx.Client | None = None, delay: float = 0.5) -> None:
        self._client = client or public_client()
        self._delay = delay  # seconds between requests
        self._robots: dict[str, RobotFileParser] = {}
        self._last_request = 0.0
        self._browser: _Browser | None = None

    def __enter__(self) -> "Crawler":
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()
        if self._browser:
            self._browser.close()

    def _get(self, url: str) -> Response:
        time.sleep(max(0.0, self._last_request + self._delay - time.monotonic()))
        try:
            with self._client.stream("GET", url) as r:
                kind = r.headers.get("content-type", "text/html").split(";")[0].strip()
                if kind not in {"text/html", "application/xhtml+xml", "text/plain"}:
                    raise FetchError(f"{url} is not a web page")
                body = read_limited(r)
                encoding = r.charset_encoding or "utf-8"
                try:
                    content = body.decode(encoding, "replace")
                except LookupError:
                    content = body.decode("utf-8", "replace")
                return Response(str(r.url), r.status_code, content)
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise FetchError(f"Could not open {urlsplit(url).hostname}: {exc}"[:300]) from exc
        finally:
            self._last_request = time.monotonic()

    def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rules = RobotFileParser()
            try:
                r = self._get(f"{origin}/robots.txt")
            except FetchError:
                rules.allow_all = True  # no robots file we can read; the page decides
            else:
                if r.status >= 500:
                    rules.disallow_all = True
                elif r.status >= 400 or "<html" in r.text[:1000].lower():
                    rules.allow_all = True
                else:
                    rules.parse(r.text.splitlines())
            self._robots[origin] = rules
        return self._robots[origin].can_fetch("IntelSyncBot", url)

    def page(self, url: str) -> Page:
        if not self._allowed(url):
            raise FetchError("The website asks automated tools not to read this page")
        r = self._get(url)
        if r.status in {401, 403, 429}:
            raise FetchError(f"The website refuses automated visits (HTTP {r.status})")
        if r.status != 200:
            raise FetchError(f"The website returned an error (HTTP {r.status})")
        # A redirect may have led to another site with its own rules.
        if urlsplit(r.url).netloc != urlsplit(url).netloc and not self._allowed(r.url):
            raise FetchError("The website asks automated tools not to read this page")
        page = parse_html(r.url, r.text)
        if len(page.text) < THIN_TEXT and get_settings().use_browser:
            self._browser = self._browser or _Browser()
            final_url, html = self._browser.render(r.url)
            rendered = parse_html(final_url, html)
            if len(rendered.text) > len(page.text):
                return rendered
        return page


class _Browser:
    """Headless Chromium that never touches the network itself.

    Every request is made by our own client, which checks each address and each redirect. The
    dead proxy makes sure that anything not handed to us fails instead of slipping past.
    """

    def __init__(self) -> None:
        from playwright.sync_api import sync_playwright

        self._playwright = sync_playwright().start()
        channel = get_settings().browser_channel or None
        self._browser = self._playwright.chromium.launch(
            channel=channel,
            proxy={"server": "http://127.0.0.1:9", "bypass": "<-loopback>"},
            args=["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"],
        )
        self._client = public_client()

    def render(self, url: str) -> tuple[str, str]:
        from playwright.sync_api import Error

        context = self._browser.new_context(
            user_agent=USER_AGENT, service_workers="block", accept_downloads=False
        )
        try:
            context.route("**/*", lambda route: relay(route, self._client))
            context.route_web_socket("**/*", lambda ws: ws.close())
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=20_000)
            with contextlib.suppress(Error):  # some pages never go quiet; use what has loaded
                page.wait_for_load_state("networkidle", timeout=6_000)
            return page.url, page.content()[:MAX_BYTES]
        except Error as exc:
            raise FetchError("The page did not finish loading") from exc
        finally:
            context.close()
            self._client.cookies.clear()

    def close(self) -> None:
        self._client.close()
        self._browser.close()
        self._playwright.stop()


_DROPPED = {"content-encoding", "content-length", "transfer-encoding", "set-cookie"}


def relay(route, client: httpx.Client) -> None:
    """Answer one of the browser's requests ourselves, or refuse it."""
    request = route.request
    wanted = request.resource_type not in {"image", "media", "font"}
    if not wanted or request.method not in {"GET", "POST"}:
        return route.abort()
    sent = {k: v for k, v in request.headers.items() if k in {"accept", "content-type", "referer"}}
    try:
        with client.stream(
            request.method, request.url, headers=sent, content=request.post_data_buffer
        ) as r:
            body = read_limited(r)
            headers = {k: v for k, v in r.headers.items() if k.lower() not in _DROPPED}
    except (httpx.HTTPError, httpx.InvalidURL, FetchError):
        return route.abort()
    return route.fulfill(status=r.status_code, headers=headers, body=body)


_WANTED = (
    # Most useful first. Matched against the link text and the last part of the address.
    (10, ("leadership", "management", "our team", "our-team", "board", "directors", "founder")),
    (9, ("team", "people", "partners", "who we are", "who-we-are")),
    (8, ("about", "company", "profile", "overview", "story")),
    (7, ("contact", "reach us", "locations", "offices")),
    (6, ("international", "export", "global")),
    (5, ("services", "solutions", "what we do", "what-we-do", "offerings")),
    (4, ("news", "press", "media", "investor")),
)
_UNWANTED = (
    "login", "signin", "sign-in", "cart", "career", "job", "privacy", "terms", "cookie", "policy",
    "blog/", "tag/", "category/", "product/", "?replytocom", "wp-json", "#", "faq", "gallery",
)  # fmt: skip


def choose_links(page: Page, domain: str, limit: int) -> list[str]:
    """Pick the pages most likely to describe the company and its people."""
    scored: dict[str, tuple[int, int, int]] = {}
    for order, (url, label) in enumerate(page.links):
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if host.removeprefix("www.") != domain and not host.endswith(f".{domain}"):
            continue
        path = parts.path.lower().rstrip("/")
        if not path or any(bad in url.lower() for bad in _UNWANTED):
            continue
        if path.rsplit(".", 1)[-1] in {"pdf", "jpg", "jpeg", "png", "zip", "doc", "docx", "xlsx"}:
            continue
        haystack = f"{label.lower()} {path.rsplit('/', 1)[-1]}"
        score = next((s for s, words in _WANTED if any(w in haystack for w in words)), 0)
        if score:
            key = f"{parts.scheme}://{parts.netloc}{parts.path}"
            scored.setdefault(key, (-score, path.count("/"), order))
    return _spread(sorted(scored, key=scored.__getitem__), scored, limit)


def _spread(urls: Iterable[str], scored: dict[str, tuple[int, int, int]], limit: int) -> list[str]:
    """Take at most three of each kind, so ten "team" pages cannot crowd out "contact"."""
    taken: dict[int, int] = {}
    chosen = []
    for url in urls:
        kind = scored[url][0]
        if taken.get(kind, 0) < 3 and len(chosen) < limit:
            taken[kind] = taken.get(kind, 0) + 1
            chosen.append(url)
    return chosen
