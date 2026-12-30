"""Fetches exchange, company and credit-rating documents into the workspace.

The model chooses the URL, and a document it read could try to steer that choice, so this is locked down: https
only, a short allow-list of hosts, every redirect hop re-checked, hosts must resolve to public addresses, only PDFs
(and, for credit ratings, web pages) are accepted, hard size and time limits.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import tempfile
import time
from dataclasses import dataclass
from typing import BinaryIO
from urllib.parse import urlsplit

import httpx

from app.config import Settings

CHUNK_BYTES = 64 * 1024
BSE_REFERER = "https://www.bseindia.com/"
NSE_REFERER = "https://www.nseindia.com/"


@dataclass(frozen=True)
class Kind:
    folder: str                  # where the document is filed, inside the stock folder
    tag: str                     # part of the file name
    allow_html: bool = False     # a web page is accepted too, and saved as Markdown


# What the model may download. Every original document lives in sources/<type>/.
KINDS: dict[str, Kind] = {
    "annual_report": Kind("sources/annual-reports", "AR"),
    "earnings_call": Kind("sources/concalls", "concall"),
    "presentation": Kind("sources/presentations", "presentation"),
    "announcement": Kind("sources/announcements", "announcement"),
    "credit_rating": Kind("sources/credit-ratings", "rating", allow_html=True),
    "other": Kind("sources/other", "doc"),
}


class DownloadError(Exception):
    """A failure the model and user should see; the message says what to do next."""


@dataclass
class Fetched:
    """A downloaded document in a temporary file, rewound and ready to read. Closing it deletes the file."""

    file: BinaryIO
    kind: str   # "pdf" or "html"
    url: str    # the address it finally came from, after redirects

    def __enter__(self) -> "Fetched":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.file.close()


# ------------------------------------------------------------------------------------ which links are fine


def host_allowed(host: str, allowed: list[str]) -> bool:
    host = host.lower().rstrip(".")
    return any(host == s or host.endswith("." + s) for s in allowed)


def _assert_public(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise DownloadError(f"Could not resolve {host}.") from exc
    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise DownloadError(f"{host} resolves to a non-public address; refusing to connect.")


def validate_url(url: str, settings: Settings) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme != "https" or not parts.hostname:
        raise DownloadError("Only https links are allowed.")
    if parts.username or parts.password:
        raise DownloadError("Links with embedded credentials are not allowed.")
    if not host_allowed(parts.hostname, settings.download_allowed_hosts):
        raise DownloadError(
            f"{parts.hostname} is not an allowed download host. "
            "Ask the user to download the file manually and upload it to the stock folder."
        )
    _assert_public(parts.hostname)
    return url.strip()


def build_filename(symbol: str, kind: str, label: str, ext: str = "pdf") -> str:
    tag = KINDS[kind].tag
    clean = re.sub(r"[^A-Za-z0-9._-]+", "-", label or "").strip("-.")[:40] or "doc"
    return f"{symbol}-{tag}-{clean}.{ext}"


# ------------------------------------------------------------------------------------------- fetching


def fetch_document(
    url: str, max_bytes: int, settings: Settings, allow_html: bool = False, transport: httpx.BaseTransport | None = None
) -> Fetched:
    """Download a PDF (or, if allowed, a web page) into a temporary file. Caller closes it."""
    deadline = time.monotonic() + settings.download_total_timeout_s
    current = validate_url(url, settings)
    with _client(settings, transport) as client:
        for _hop in range(settings.download_max_redirects + 1):
            try:
                with client.stream("GET", current, headers=_request_headers(current)) as resp:
                    if resp.is_redirect:
                        current = _redirect_target(resp, current, settings)
                        continue
                    _require_ok(resp)
                    file, kind = _save_body(resp, max_bytes, deadline, allow_html)
                    return Fetched(file, kind, current)
            except httpx.TimeoutException as exc:
                raise DownloadError("The server did not respond in time. Try again, or ask the user to upload the file.") from exc
            except httpx.HTTPError as exc:
                raise DownloadError(f"Network error while downloading: {type(exc).__name__}.") from exc
    raise DownloadError("Too many redirects.")


def _client(settings: Settings, transport: httpx.BaseTransport | None) -> httpx.Client:
    timeout = httpx.Timeout(
        connect=settings.download_connect_timeout_s, read=settings.download_read_timeout_s,
        write=settings.download_connect_timeout_s, pool=settings.download_connect_timeout_s,
    )
    return httpx.Client(follow_redirects=False, timeout=timeout, headers={"User-Agent": settings.download_user_agent}, transport=transport)


def _request_headers(url: str) -> dict[str, str]:
    headers = {"Accept": "application/pdf,text/html;q=0.9,*/*;q=0.5"}
    if "bseindia" in url:
        headers["Referer"] = BSE_REFERER
    elif "nseindia" in url:
        headers["Referer"] = NSE_REFERER
    return headers


def _redirect_target(resp: httpx.Response, current: str, settings: Settings) -> str:
    """Where a redirect points, checked with the same rules as the first link."""
    location = resp.headers.get("location", "")
    return validate_url(str(httpx.URL(current).join(location)), settings)


def _require_ok(resp: httpx.Response) -> None:
    if resp.status_code != 200:
        raise DownloadError(
            f"The server answered HTTP {resp.status_code}. The link may be stale; "
            "ask the user to download the document manually and upload it."
        )


def _save_body(resp: httpx.Response, max_bytes: int, deadline: float, allow_html: bool) -> tuple[BinaryIO, str]:
    """Stream the body into a temporary file, checking what it is, how big it gets, and how long it takes."""
    tmp = tempfile.TemporaryFile()
    try:
        kind: str | None = None
        size = 0
        for chunk in resp.iter_bytes(CHUNK_BYTES):
            if time.monotonic() > deadline:
                raise DownloadError("The download took too long and was stopped.")
            if kind is None:
                kind = _kind_of(chunk, resp.headers.get("content-type", ""), allow_html)
            size += len(chunk)
            if size > max_bytes:
                raise DownloadError(f"The file is larger than {max_bytes // (1024 * 1024)} MB.")
            tmp.write(chunk)
        if kind is None:
            raise DownloadError("The server returned an empty file.")
        tmp.seek(0)
        return tmp, kind
    except BaseException:
        tmp.close()
        raise


def _kind_of(first_chunk: bytes, content_type: str, allow_html: bool) -> str:
    if b"%PDF" in first_chunk[:1024]:
        return "pdf"
    looks_html = "html" in content_type.lower() or first_chunk.lstrip()[:15].lower().startswith((b"<!doctype", b"<html"))
    if allow_html and looks_html:
        return "html"
    wanted = "a PDF or a readable web page" if allow_html else "a PDF"
    raise DownloadError(
        f"The link did not return {wanted} (it may need a login, or be a web page where a PDF is expected). "
        "Ask the user to download it manually and upload it."
    )
