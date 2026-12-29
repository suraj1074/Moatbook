import httpx
import pytest

from app import downloader
from app.config import Settings
from app.downloader import DownloadError, build_filename, fetch_pdf, host_allowed, validate_url

S = Settings(_env_file=None)
PDF = b"%PDF-1.4\n" + b"x" * 2000


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    monkeypatch.setattr(downloader, "_assert_public", lambda host: None)


def transport(handler):
    return httpx.MockTransport(handler)


@pytest.mark.parametrize("host", ["www.bseindia.com", "nsearchives.nseindia.in", "archives.nseindia.com", "screener.in", "WWW.BSEINDIA.COM."])
def test_allowed_hosts(host):
    assert host_allowed(host, S.download_allowed_hosts)


@pytest.mark.parametrize("host", ["evil.com", "bseindia.com.evil.com", "notbseindia.com", "localhost", "169.254.169.254", "polycab.com"])
def test_blocked_hosts(host):
    assert not host_allowed(host, S.download_allowed_hosts)


@pytest.mark.parametrize("url", [
    "http://www.bseindia.com/a.pdf",             # not https
    "https://user:pw@www.bseindia.com/a.pdf",    # credentials
    "https://evil.com/a.pdf",
    "https://169.254.169.254/latest/meta-data",
    "file:///etc/passwd",
    "ftp://www.bseindia.com/a.pdf",
])
def test_validate_url_rejects(url):
    with pytest.raises(DownloadError):
        validate_url(url, S)


def test_non_public_resolution_is_refused(monkeypatch):
    monkeypatch.undo()  # drop the autouse stub
    monkeypatch.setattr(downloader.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.0.0.5", 443))])
    with pytest.raises(DownloadError, match="non-public"):
        validate_url("https://www.bseindia.com/a.pdf", S)


def test_build_filename_is_sanitised():
    assert build_filename("POLYCAB", "earnings_call", "Oct 2026") == "POLYCAB-concall-Oct-2026.pdf"
    assert build_filename("TCS", "annual_report", "../../x/FY26") == "TCS-AR-x-FY26.pdf"
    assert build_filename("TCS", "other", "") == "TCS-doc-doc.pdf"


def test_fetch_success_sends_referer():
    seen = {}

    def handler(req):
        seen["referer"] = req.headers.get("referer")
        return httpx.Response(200, content=PDF)

    with fetch_pdf("https://www.bseindia.com/a.pdf", 10_000, S, transport=transport(handler)) as fh:
        assert fh.read() == PDF
    assert seen["referer"] == "https://www.bseindia.com/"


def test_fetch_rejects_html_masquerading_as_pdf():
    t = transport(lambda r: httpx.Response(200, content=b"<html>Please log in</html>"))
    with pytest.raises(DownloadError, match="did not return a PDF"):
        fetch_pdf("https://www.bseindia.com/a.pdf", 10_000, S, transport=t)


def test_fetch_http_error_mentions_manual_upload():
    t = transport(lambda r: httpx.Response(404, content=b"nope"))
    with pytest.raises(DownloadError, match="HTTP 404.*upload"):
        fetch_pdf("https://www.bseindia.com/a.pdf", 10_000, S, transport=t)


def test_fetch_size_limit():
    t = transport(lambda r: httpx.Response(200, content=PDF))
    with pytest.raises(DownloadError, match="larger than"):
        fetch_pdf("https://www.bseindia.com/a.pdf", 1000, S, transport=t)


def test_redirect_to_allowed_host_is_followed():
    def handler(req):
        if req.url.host == "www.bseindia.com":
            return httpx.Response(302, headers={"location": "https://nsearchives.nseindia.in/b.pdf"})
        return httpx.Response(200, content=PDF)

    with fetch_pdf("https://www.bseindia.com/a.pdf", 10_000, S, transport=transport(handler)) as fh:
        assert fh.read() == PDF


def test_redirect_to_disallowed_host_is_refused():
    def handler(req):
        return httpx.Response(302, headers={"location": "https://evil.com/steal"})

    with pytest.raises(DownloadError, match="not an allowed download host"):
        fetch_pdf("https://www.bseindia.com/a.pdf", 10_000, S, transport=transport(handler))


def test_redirect_loop_is_capped():
    t = transport(lambda r: httpx.Response(302, headers={"location": "https://www.bseindia.com/loop"}))
    with pytest.raises(DownloadError, match="Too many redirects"):
        fetch_pdf("https://www.bseindia.com/a.pdf", 10_000, S, transport=t)


# ------------------------------------------------------------------ the limits come from settings
def test_the_allowed_hosts_come_from_settings():
    custom = Settings(download_allowed_hosts=["example.org"], _env_file=None)
    assert validate_url("https://files.example.org/a.pdf", custom) == "https://files.example.org/a.pdf"
    with pytest.raises(DownloadError, match="not an allowed download host"):
        validate_url("https://www.bseindia.com/a.pdf", custom)


def test_the_redirect_limit_comes_from_settings():
    hops = []

    def handler(req):
        hops.append(str(req.url))
        return httpx.Response(302, headers={"location": "https://www.bseindia.com/next"})

    one = Settings(download_max_redirects=1, _env_file=None)
    with pytest.raises(DownloadError, match="Too many redirects"):
        fetch_pdf("https://www.bseindia.com/a.pdf", 10_000, one, transport=transport(handler))
    assert len(hops) == 2   # the first request plus one redirect


def test_the_total_time_and_user_agent_come_from_settings():
    seen = {}

    def handler(req):
        seen["agent"] = req.headers["user-agent"]
        return httpx.Response(200, content=PDF)

    custom = Settings(download_user_agent="Moatbook-test", _env_file=None)
    with fetch_pdf("https://www.bseindia.com/a.pdf", 10_000, custom, transport=transport(handler)):
        pass
    assert seen["agent"] == "Moatbook-test"
    with pytest.raises(DownloadError, match="took too long"):
        fetch_pdf("https://www.bseindia.com/a.pdf", 10_000, Settings(download_total_timeout_s=-1, _env_file=None), transport=transport(lambda r: httpx.Response(200, content=PDF)))


def test_the_allowed_hosts_can_be_set_from_the_environment(monkeypatch):
    monkeypatch.setenv("MOATBOOK_DOWNLOAD_ALLOWED_HOSTS", '["files.example.org"]')
    assert Settings(_env_file=None).download_allowed_hosts == ["files.example.org"]
