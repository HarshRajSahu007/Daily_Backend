from __future__ import annotations
import code
import re
import threading
import time
from turtle import st
from typing import Callable
from urllib.parse import urlsplit, urlunsplit

from .codec import encode

from .models import AliastakenError, InvalidInputError, Link, NotFoundError, ShortenerError

ALIAS_RE = re.compile(r"^[a-zA-Z0-9]{3,30}$")

RESERVED = frozenset(["admin", "login", "health", "api", "stats", "static"])


def normalise_url(raw: str, max_len: int= 2048, own_host: str|None= None) -> str:
    if not isinstance(raw, str):
        raise InvalidInputError("URL must be a string")
    raw = raw.strip()
    if not raw or len(raw) > max_len:
        raise InvalidInputError(f"URL must not be empty and must not exceed {max_len} characters")
    parts = urlsplit(raw) # split the URL into scheme, hostname, path, query, fragment
    if parts.scheme.lower() not in ("http", "https"):
        raise InvalidInputError("URL scheme must be http or https")
    if not parts.hostname:
        raise InvalidInputError("URL must have a hostname")
    if "@" in parts.netloc:
        raise InvalidInputError("URL must not contain user info")
    if own_host and parts.hostname.lower() == own_host.lower():
        raise InvalidInputError("URL must not point to own host")
    url = urlunsplit(parts)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(),parts.path, parts.query, parts.fragment))

class URLShortener:
    def __init__(self, code_gen : Callable[[int], str] = encode,
                 clock: Callable[[], float]= time.time,
                 base_url: str= "https://sho.rt",
    max_url_len: int= 2048, max_attempts: int= 10_000):
        self._gen = code_gen
        self._clock = clock
        self._base_url = base_url.rstrip("/")
        self._own_host = urlsplit(base_url).hostname
        self._max_url_len = max_url_len
        self._max_attempts = max_attempts
        self._lock = threading.RLock()
        self._next = 1
        self._links : dict[str, Link] = {}
        self._by_url: dict[tuple[str,str], str] = {}

    @staticmethod
    def _check_id(value: str, name: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise InvalidInputError(f"{name} must be a non empty string")
    @staticmethod
    def _check_alias(alias: str) -> None:
        if not isinstance(alias, str) or not alias.strip():
            raise InvalidInputError("Alias must be a non empty string")
        if not ALIAS_RE.match(alias):
            raise InvalidInputError("Alias must be 3-30 characters long and contain only letters and numbers")
        if alias.lower() in RESERVED:
            raise InvalidInputError("Alias is reserved")
    def _get(self, code: str) -> Link:
        link = self._links.get(code)
        if not link:
            raise NotFoundError("Link not found")
        return link
    def _new_code(self) -> str:
        for _ in range(self._max_attempts):
            code = self._gen(self._next)
            self._next += 1
            if code not in self._links and code.lower() not in RESERVED:
                return code
        raise ShortenerError("Failed to generate a unique code")
    def _create(self, long_url: str, owner_id:str, alias:str |None, expired_at: float |None) -> Link:
        self._check_id(owner_id, "Owner ID")
        url = normalise_url(long_url, self._max_url_len, self._own_host)
        if alias:
            self._check_alias(alias)
        dedupe = alias is None and expired_at is None
        with self._lock:
            if dedupe:
                existing  = self._by_url.get((owner_id, url))
                if existing:
                    return self._links[existing]
            if alias is not None and alias in self._links:
                raise AliastakenError("Alias already in use")
            code = alias if alias is not None else self._new_code()
            link = Link(code, url, owner_id, self._clock(), custom=alias is not None, expired_at=expired_at)
            self._links[code] = link
            if dedupe:
                self._by_url[(owner_id, url)] = code
            return link
    def shorten(self, long_url: str, owner_id: str, alias: str | None = None) -> Link:
        return self._create(long_url, owner_id, alias, None)

    def resolve(self, code: str) -> str:
        with self._lock:
            link = self._get(code)
            return link.long_url
    def get_link(self, code: str) -> Link:
        with self._lock:
            return self._get(code)
    def short_url(self, code: str) -> str:
        return f"{self._base_url}/{code}"
    def count(self) -> int:
        with self._lock:
            return len(self._links)

def main():
    service = URLShortener()
    for url in ["https://leetcode.com/u/Dream_Devil07/",
                "https://www.linkedin.com/in/harshrajsahu07/",
                "https://github.com"]:
        link = service.shorten(url, "owner_id")
        print(service.short_url(link.code), "->", service.resolve(link.code))
        print(service.resolve(link.code))

if __name__ == "__main__":
    main()
