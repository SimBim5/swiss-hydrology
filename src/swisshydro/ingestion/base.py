"""Download infrastructure: retries, rate limiting, caching, checksums, provenance and revision detection.

Raw files are immutable: every download whose content differs from the previous one is stored as a new
versioned file (``data/raw/<source>/<sha256[:12]>__<filename>``) and the change is recorded as a data
revision in ``data/metadata/manifest.jsonl``. Unchanged content is not rewritten.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from ..config import get_settings
from ..utils.logging import get_logger, log_ctx

log = get_logger("ingestion")


class SourceUnavailable(RuntimeError):
    """Raised when a source cannot be reached (network policy, outage, missing credentials)."""


@dataclass
class ProvenanceRecord:
    source_id: str
    url: str
    local_path: str
    sha256: str
    bytes: int
    downloaded_at: str
    http_status: int
    etag: str | None
    last_modified: str | None
    is_revision: bool
    previous_sha256: str | None
    licence: str | None = None
    note: str | None = None
    final_url: str | None = None


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while b := fh.read(chunk):
            h.update(b)
    return h.hexdigest()


class Manifest:
    """Append-only JSON-lines manifest of every download (provenance + revision history)."""

    def __init__(self, path: Path | None = None) -> None:
        s = get_settings()
        self.path = path or (s.paths.metadata / "manifest.jsonl")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def records(self, source_id: str | None = None, url: str | None = None) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if source_id and r["source_id"] != source_id:
                continue
            if url and r["url"] != url:
                continue
            out.append(r)
        return out

    def latest(self, source_id: str, url: str) -> dict[str, Any] | None:
        recs = self.records(source_id, url)
        return recs[-1] if recs else None

    def append(self, rec: ProvenanceRecord) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(rec), ensure_ascii=False) + "\n")


class HttpClient:
    """httpx wrapper with exponential backoff, Retry-After support and per-host rate limiting."""

    RETRY_STATUS = {429, 500, 502, 503, 504}

    def __init__(self) -> None:
        cfg = get_settings().http
        self.timeout = float(cfg.get("timeout_s", 120))
        self.max_retries = int(cfg.get("max_retries", 5))
        self.backoff = float(cfg.get("backoff_base_s", 2.0))
        self.min_interval = float(cfg.get("min_interval_s", 0.5))
        self._last_call: dict[str, float] = {}
        self.client = httpx.Client(
            timeout=self.timeout, follow_redirects=True,
            headers={"User-Agent": cfg.get("user_agent", "swiss-hydrology")},
        )

    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc
        wait = self.min_interval - (time.monotonic() - self._last_call.get(host, 0.0))
        if wait > 0:
            time.sleep(wait)
        self._last_call[host] = time.monotonic()

    def request(self, method: str, url: str, **kw: Any) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._throttle(url)
            try:
                r = self.client.request(method, url, **kw)
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError, httpx.ProxyError) as e:
                last_exc = e
                # A proxy refusal (403 at CONNECT) is a policy decision, not transient: do not hammer it.
                if isinstance(e, httpx.ProxyError) or "403" in str(e):
                    raise SourceUnavailable(f"{url}: blocked by network policy ({e})") from e
                time.sleep(self.backoff ** attempt)
                continue
            if r.status_code in self.RETRY_STATUS and attempt < self.max_retries:
                ra = r.headers.get("Retry-After")
                delay = float(ra) if ra and ra.isdigit() else self.backoff ** attempt
                log_ctx(log, 30, "retrying", url=url, status=r.status_code, delay_s=delay)
                time.sleep(delay)
                continue
            return r
        raise SourceUnavailable(f"{url}: failed after {self.max_retries} retries ({last_exc})")

    def get_json(self, url: str, **kw: Any) -> Any:
        r = self.request("GET", url, **kw)
        if r.status_code != 200:
            raise SourceUnavailable(f"{url}: HTTP {r.status_code}")
        return r.json()


_CLIENT: HttpClient | None = None


def client() -> HttpClient:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = HttpClient()
    return _CLIENT


_SECRET_PARAMS = {"securitytoken", "token", "key", "apikey", "api_key"}


def redact_url(url: str) -> str:
    """Remove credentials from URLs before they are written to logs or the manifest."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
    parts = urlsplit(url)
    q = [(k, "REDACTED" if k.lower() in _SECRET_PARAMS else v) for k, v in parse_qsl(parts.query)]
    return urlunsplit(parts._replace(query=urlencode(q)))


def download(source_id: str, url: str, filename: str | None = None, licence: str | None = None,
             params: dict[str, Any] | None = None, force: bool = False) -> Path:
    """Download ``url`` into ``data/raw/<source_id>/`` with provenance and revision detection.

    Returns the path of the (possibly pre-existing) immutable raw file holding the current content.
    """
    s = get_settings()
    manifest = Manifest()
    target_dir = s.paths.raw / source_id
    target_dir.mkdir(parents=True, exist_ok=True)
    fname = filename or Path(urlparse(url).path).name or "download.bin"
    request_key = redact_url(url if not params else str(httpx.URL(url, params=params)))
    prev = manifest.latest(source_id, request_key)

    headers: dict[str, str] = {}
    if prev and not force:
        if prev.get("etag"):
            headers["If-None-Match"] = prev["etag"]
        if prev.get("last_modified"):
            headers["If-Modified-Since"] = prev["last_modified"]

    r = client().request("GET", url, headers=headers, params=params)
    if r.status_code == 304 and prev:
        log_ctx(log, 20, "not modified", source=source_id, url=url)
        return Path(prev["local_path"])
    if r.status_code != 200:
        raise SourceUnavailable(f"{url}: HTTP {r.status_code}")

    content = r.content
    digest = hashlib.sha256(content).hexdigest()
    if prev and prev["sha256"] == digest and Path(prev["local_path"]).exists():
        log_ctx(log, 20, "unchanged content", source=source_id, url=url)
        return Path(prev["local_path"])

    path = target_dir / f"{digest[:12]}__{fname}"
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(content)
        tmp.replace(path)
    rec = ProvenanceRecord(
        source_id=source_id, url=request_key, local_path=str(path), sha256=digest, bytes=len(content),
        downloaded_at=datetime.now(UTC).isoformat(timespec="seconds"), http_status=r.status_code,
        etag=r.headers.get("ETag"), last_modified=r.headers.get("Last-Modified"),
        is_revision=prev is not None, previous_sha256=prev["sha256"] if prev else None, licence=licence,
        final_url=redact_url(str(r.url)),
    )
    manifest.append(rec)
    log_ctx(log, 20, "downloaded", source=source_id, path=str(path), bytes=len(content),
            revision=rec.is_revision)
    return path


# ---------------------------------------------------------------------------------------------------------
# Catalogue resolvers – exact file URLs are resolved through documented catalogue APIs, never guessed.
# ---------------------------------------------------------------------------------------------------------

def ckan_resources(api_url: str, package_id: str) -> list[dict[str, Any]]:
    """CKAN ``package_show`` → list of resources (name, url, format)."""
    data = client().get_json(api_url, params={"id": package_id})
    if not data.get("success"):
        raise SourceUnavailable(f"CKAN package_show failed for {package_id}")
    return data["result"].get("resources", [])


def stac_collection_assets(collection_url: str) -> dict[str, Any]:
    """STAC collection-level assets (MeteoSwiss puts metadata CSVs here) as {name: asset}.

    The FSDI endpoint returns a list of assets with an ``id``; the STAC spec form is a mapping. Both handled.
    """
    assets = client().get_json(collection_url.rstrip("/") + "/assets").get("assets", {})
    if isinstance(assets, list):
        return {a.get("id") or Path(urlparse(a["href"]).path).name: a for a in assets}
    return assets


def stac_items(collection_url: str, limit: int = 100) -> list[dict[str, Any]]:
    """All items of a STAC collection, following ``next`` links."""
    url = collection_url.rstrip("/") + f"/items?limit={limit}"
    items: list[dict[str, Any]] = []
    while url:
        page = client().get_json(url)
        items.extend(page.get("features", []))
        url = next((lk["href"] for lk in page.get("links", []) if lk.get("rel") == "next"), None)
    return items


def zenodo_files(record_id: int | str, latest: bool = True) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Zenodo REST API → (record metadata, files[{key, size, checksum, links.self}])."""
    base = f"https://zenodo.org/api/records/{record_id}"
    rec = client().get_json(base + ("/versions/latest" if latest else ""))
    return rec, rec.get("files", [])
