"""Collect official HTML pages and retain cleaned copies for manual review."""

import logging
import time
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from .schema import APPROVED_HOSTS, IST, Source

AGENT = "SchemeStudyBot"


class NoRedirect(HTTPRedirectHandler):
    """Require a separate review of any redirect target."""

    def redirect_request(self, *args, **kwargs) -> None:
        """Refuse automatic redirects."""
        return None


def fetch(url: str, mime: str) -> bytes:
    """Read a bounded response only from an approved HTTPS origin."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in APPROVED_HOSTS:
        raise ValueError("Unapproved destination")
    request = Request(url, headers={"User-Agent": AGENT + "/1.0"})
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        if response.status != 200 or response.headers.get_content_type() != mime:
            raise ValueError("Unexpected status or content type")
        raw = response.read(5_000_001)
        if not raw or len(raw) > 5_000_000:
            raise ValueError("Empty or oversized response")
        return raw


def policy(host: str, delay: float) -> tuple[RobotFileParser, float]:
    """Refuse missing policies and unsupported patterns. Respect longer waits."""
    url = f"https://{host}/robots.txt"
    lines = fetch(url, "text/plain").decode("utf-8-sig").splitlines()
    rules = RobotFileParser(url)
    agents = set()
    for line in lines:
        key, _, value = line.split("#", 1)[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if not value or value.lower() in agents:
                raise ValueError("Ambiguous agent groups")
            agents.add(value.lower())
        if key in {"allow", "disallow"} and any(c in value for c in "*$"):
            raise ValueError("Unsupported wildcard")
        if key == "crawl-delay":
            if not value.isdigit():
                raise ValueError("Unsupported delay")
            delay = max(delay, int(value))
        if key == "request-rate":
            count, _, seconds = value.partition("/")
            if not (count.isdigit() and int(count) and seconds.isdigit()):
                raise ValueError("Unsupported request rate")
            delay = max(delay, int(seconds))
    if not agents:
        raise ValueError("Invalid robots policy")
    rules.parse(lines)
    return rules, delay


def clean_html(raw: bytes) -> str:
    """Strip interface elements without deleting currency or Indic characters."""
    page = BeautifulSoup(raw.decode("utf-8-sig"), "html.parser")
    for tag in page.select("script, style, nav, footer, form[role=search], noscript"):
        tag.decompose()
    body = page.select_one("main, article, [role=main]") or page
    for tag in body.select("p, li, br, tr, h1, h2, h3, h4"):
        tag.insert_before("\n")
        tag.insert_after("\n")
    lines = (" ".join(line.split()) for line in body.get_text(" ").splitlines())
    return "\n".join(line for line in lines if line)


def collect(sources: list[Source], root: Path, delay: float) -> int:
    """Cache one copy per URL per day. Stop a host on errors, including 429."""
    folder = root / "raw" / datetime.now(IST).date().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    rules = {}
    blocked = set()
    skipped = 0
    for url in sorted({str(s.source_url).split("#")[0] for s in sources}):
        parts = urlsplit(url)
        host = parts.netloc
        if host in blocked or parts.path.lower().endswith(".pdf"):
            skipped += 1
            continue
        path = folder / sha256(url.encode()).hexdigest()
        if path.with_suffix(".txt").exists():
            continue
        try:
            if host not in rules:
                rules[host] = policy(host, delay)
            parser, wait = rules[host]
            if not parser.can_fetch(AGENT, url):
                skipped += 1
                continue
            time.sleep(wait)
            raw = fetch(url, "text/html")
            text = clean_html(raw)
            if not text:
                raise ValueError("No static content")
            path.with_suffix(".html").write_bytes(raw)
            path.with_suffix(".url").write_text(url, encoding="utf-8")
            path.with_suffix(".tmp").write_text(text, encoding="utf-8")
            path.with_suffix(".tmp").replace(path.with_suffix(".txt"))
        except (OSError, ValueError, OverflowError) as error:
            blocked.add(host)
            skipped += 1
            logging.warning("Stopped %s after %s", host, type(error).__name__)
    return skipped
