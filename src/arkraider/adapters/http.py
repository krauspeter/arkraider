"""Polite HTTP access to shops (REQ-042, REQ-047 - REQ-049, REQ-176, REQ-177).

Every request goes through `PoliteClient.get_text`, which
1. checks robots.txt (cached for a day) and refuses disallowed URLs,
2. waits for the per-domain rate limiter,
3. sends an honest user agent that links to this repository,
4. retries network errors and 5xx with exponential backoff,
5. stops immediately on bot protection (challenge page or HTTP 429) - no retries,
   no workaround; the caller pauses the adapter (ADR-0002).
"""

from __future__ import annotations

import asyncio
import email.utils
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from arkraider import __version__
from arkraider.adapters.base import BotProtectionError, FetchError, RobotsDisallowedError
from arkraider.adapters.ratelimit import RateLimiter, Sleep, backoff_delay
from arkraider.domain.clock import Clock

USER_AGENT = (
    f"arkraider/{__version__} (+https://github.com/krauspeter/arkraider; personal stock monitor)"
)
ROBOTS_AGENT = "arkraider"
ROBOTS_TTL = timedelta(hours=24)

# Markers of challenge / block pages (Cloudflare and generic CAPTCHAs).
_CHALLENGE_MARKERS = (
    "challenge-platform",
    "cf-chl-",
    "<title>just a moment...</title>",
    "attention required! | cloudflare",
    "g-recaptcha",
    "h-captcha",
)


def looks_like_bot_protection(response: httpx.Response) -> bool:
    if response.status_code == 429:
        return True
    if response.headers.get("cf-mitigated", "").lower() == "challenge":
        return True
    if response.status_code in (403, 503):
        head = response.text[:20_000].lower()
        return any(marker in head for marker in _CHALLENGE_MARKERS)
    return False


@dataclass
class _Robots:
    parser: RobotFileParser
    fetched_at: datetime


class PoliteClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        limiter: RateLimiter,
        clock: Clock,
        *,
        max_attempts: int = 3,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._http = http
        self._limiter = limiter
        self._clock = clock
        self._max_attempts = max_attempts
        self._sleep = sleep
        self._robots: dict[str, _Robots] = {}

    async def get_text(self, url: str) -> str:
        """GET a page politely; raises an `AdapterError` subclass on failure."""
        await self._ensure_allowed(url)
        response = await self._request(url)
        if response.status_code >= 400:
            raise FetchError(f"HTTP {response.status_code}", url)
        return response.text

    async def _request(self, url: str) -> httpx.Response:
        """Rate-limited GET with retries. Returns any response below 500."""
        domain = urlsplit(url).netloc
        problem = "no attempt made"
        for attempt in range(1, self._max_attempts + 1):
            await self._limiter.acquire(domain)
            delay = backoff_delay(attempt)
            try:
                response = await self._http.get(
                    url, headers={"User-Agent": USER_AGENT}, follow_redirects=True
                )
            except httpx.TransportError as exc:
                problem = f"{type(exc).__name__}: {exc}"
            else:
                if looks_like_bot_protection(response):
                    msg = f"bot protection (HTTP {response.status_code})"
                    raise BotProtectionError(msg, url)
                if response.status_code < 500:
                    return response
                problem = f"HTTP {response.status_code}"
                delay = max(delay, _retry_after(response, self._clock.now()))
            if attempt < self._max_attempts:
                await self._sleep(delay.total_seconds())
        raise FetchError(f"gave up after {self._max_attempts} attempts: {problem}", url)

    async def _ensure_allowed(self, url: str) -> None:
        parts = urlsplit(url)
        robots = self._robots.get(parts.netloc)
        now = self._clock.now()
        if robots is None or now - robots.fetched_at >= ROBOTS_TTL:
            robots = _Robots(await self._load_robots(parts.scheme, parts.netloc), now)
            self._robots[parts.netloc] = robots
        if not robots.parser.can_fetch(ROBOTS_AGENT, url):
            raise RobotsDisallowedError("disallowed by robots.txt", url)

    async def _load_robots(self, scheme: str, netloc: str) -> RobotFileParser:
        robots_url = f"{scheme}://{netloc}/robots.txt"
        parser = RobotFileParser(robots_url)
        # Unreachable (FetchError) propagates: do not guess, try again next time.
        response = await self._request(robots_url)
        # No robots.txt (4xx) means everything is allowed.
        parser.parse(response.text.splitlines() if response.status_code < 400 else [])
        return parser


def _retry_after(response: httpx.Response, now: datetime) -> timedelta:
    """Delay requested by the server's Retry-After header (seconds or HTTP date)."""
    value = response.headers.get("retry-after", "").strip()
    if not value:
        return timedelta(0)
    if value.isdigit():
        return timedelta(seconds=int(value))
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return timedelta(0)
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(when - now, timedelta(0))
