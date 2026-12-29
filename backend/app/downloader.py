"""Fetches exchange / company documents into the workspace.

The model chooses the URL, and a document it read could try to steer that choice, so this is
locked down: https only, a short allow-list of hosts, every redirect hop re-checked, hosts must
resolve to public addresses, PDFs only, hard size and time limits.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import tempfile
import time
from typing import BinaryIO
from urllib.parse import urlsplit

import httpx

from app.config import Settings

# kind -> (stock sub-folder, file-name tag). Every original document lives in sources/<type>/.
KINDS: dict[str, tuple[str, str]] = {
    "annual_report": ("sources/annual-reports", "AR"),
    "earnings_call": ("sources/concalls", "concall"),
    "presentation": ("sources/presentations", "presentation"),
    "announcement": ("sources/announcements", "announcement"),
    "other": ("sources/other", "doc"),
}


class DownloadError(Exception):
    """A failure the model and user should see; the message says what to do next."""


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
            f"{parts.hostname} is not an allowed download host (BSE, NSE and Screener only). "
            "Ask the user to download the file manually and upload it to the stock folder."
        )
    _assert_public(parts.hostname)
    return url.strip()


def build_filename(symbol: str, kind: str, label: str) -> str:
    tag = KINDS[kind][1]
    clean = re.sub(r"[^A-Za-z0-9._-]+", "-", label or "").strip("-.")[:40] or "doc"
    return f"{symbol}-{tag}-{clean}.pdf"


def fetch_pdf(url: str, max_bytes: int, settings: Settings, transport: httpx.BaseTransport | None = None) -> BinaryIO:
    """Download a PDF into a temporary file (rewound, ready to read). Caller closes it."""
    deadline = time.monotonic() + settings.download_total_timeout_s
    current = validate_url(url, settings)
    timeout = httpx.Timeout(
        connect=settings.download_connect_timeout_s, read=settings.download_read_timeout_s,
        write=settings.download_connect_timeout_s, pool=settings.download_connect_timeout_s,
    )
    with httpx.Client(
        follow_redirects=False, timeout=timeout, headers={"User-Agent": settings.download_user_agent}, transport=transport
    ) as client:
        for _hop in range(settings.download_max_redirects + 1):
            referer = "https://www.bseindia.com/" if "bseindia" in current else "https://www.nseindia.com/"
            try:
                with client.stream("GET", current, headers={"Referer": referer, "Accept": "application/pdf,*/*"}) as resp:
                    if resp.is_redirect:
                        location = resp.headers.get("location", "")
                        current = validate_url(str(httpx.URL(current).join(location)), settings)
                        continue
                    if resp.status_code != 200:
                        raise DownloadError(
                            f"The server answered HTTP {resp.status_code}. The link may be stale; "
                            "ask the user to download the document manually and upload it."
                        )
                    tmp = tempfile.TemporaryFile()
                    try:
                        size = 0
                        head_checked = False
                        for chunk in resp.iter_bytes(64 * 1024):
                            if time.monotonic() > deadline:
                                raise DownloadError("The download took too long and was stopped.")
                            if not head_checked:
                                if b"%PDF" not in chunk[:1024]:
                                    raise DownloadError(
                                        "The link did not return a PDF (it may be a web page or need a login). "
                                        "Ask the user to download it manually and upload it."
                                    )
                                head_checked = True
                            size += len(chunk)
                            if size > max_bytes:
                                raise DownloadError(f"The file is larger than {max_bytes // (1024 * 1024)} MB.")
                            tmp.write(chunk)
                        if not head_checked:
                            raise DownloadError("The server returned an empty file.")
                        tmp.seek(0)
                        return tmp
                    except BaseException:
                        tmp.close()
                        raise
            except httpx.TimeoutException as exc:
                raise DownloadError("The server did not respond in time. Try again, or ask the user to upload the file.") from exc
            except httpx.HTTPError as exc:
                raise DownloadError(f"Network error while downloading: {type(exc).__name__}.") from exc
    raise DownloadError("Too many redirects.")
