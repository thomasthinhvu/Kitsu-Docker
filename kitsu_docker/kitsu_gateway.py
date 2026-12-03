"""Local Kitsu Edge Cache Gateway: L1 RAM + L2 SQLite WAL + Thumb Disk Cache + SWR + Singleflight + Multipart Passthrough."""

from __future__ import annotations

import hashlib
import http.client
import json
import sqlite3
import ssl
import threading
import time
import urllib.parse
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from kitsu_docker.config import CONFIG_DIR
from kitsu_docker.kitsu_auth import KitsuAuthManager


CACHE_DB_FILE = CONFIG_DIR / "kitsu_cache.db"
THUMB_CACHE_DIR = CONFIG_DIR / "thumb_cache"


@dataclass
class CacheEntry:
    status: int
    content_type: str
    body: bytes
    fetched_at: float


def _classify_ttl(rel_path: str) -> Tuple[float, float]:
    """Return (fresh_ttl_s, swr_ttl_s) for a Kitsu API GET path."""
    low = rel_path.lower()
    if low.startswith("pictures/"):
        return (3600.0, 86400.0)
    if any(k in low for k in ("auth/authenticated", "data/task-types", "data/task-status", "data/persons", "data/projects")):
        if "/shots" in low or "/episodes" in low or "/sequences" in low or "/tasks" in low or "/assets" in low:
            return (25.0, 600.0)
        return (300.0, 3600.0)
    if any(k in low for k in ("/comments", "/tasks", "/shots", "/sequences", "/episodes", "/assets")):
        return (25.0, 600.0)
    return (20.0, 300.0)


def _is_cacheable_get(rel_path: str) -> bool:
    low = rel_path.lower().split("?", 1)[0]
    if low in ("auth/login", "auth/logout", "auth/refresh-token"):
        return False
    return True


class KitsuEdgeGateway:
    """Thread-safe local edge proxy & multi-tier cache for Kitsu/Zou REST endpoints."""

    MAX_L1_ENTRIES = 1024

    def __init__(
        self,
        auth: KitsuAuthManager,
        db_path: Optional[Path] = None,
        thumb_dir: Optional[Path] = None,
    ) -> None:
        self.auth = auth
        self.db_path = db_path or CACHE_DB_FILE
        self.thumb_dir = thumb_dir or THUMB_CACHE_DIR

        self._l1_lock = threading.RLock()
        self._l1: OrderedDict[str, CacheEntry] = OrderedDict()

        self._conn_lock = threading.Lock()
        self._upstream_conn: Optional[http.client.HTTPConnection] = None
        self._upstream_key: Optional[Tuple[str, int, str, bool]] = None

        self._sf_lock = threading.Lock()
        self._inflight: Dict[str, Tuple[threading.Event, List[Any]]] = {}

        self._revalidating_lock = threading.Lock()
        self._revalidating: set[str] = set()

        self._event_lock = threading.Lock()
        self._event_cond = threading.Condition(self._event_lock)
        self.cache_epoch: int = 1
        self.last_event: Dict[str, Any] = {"epoch": 1, "kind": "init"}

        self.stats = {"l1_hits": 0, "l2_hits": 0, "disk_hits": 0, "upstream": 0}
        self._db_lock = threading.Lock()
        self._init_db()
        threading.Thread(target=self.prune_cache, daemon=True, name="KitsuCachePrune").start()

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.thumb_dir.mkdir(parents=True, exist_ok=True)
        with self._db_lock:
            conn = sqlite3.connect(str(self.db_path), timeout=5.0)
            try:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA synchronous=NORMAL;")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS api_cache (
                        cache_key TEXT PRIMARY KEY,
                        status INTEGER NOT NULL,
                        content_type TEXT NOT NULL,
                        body BLOB NOT NULL,
                        fetched_at REAL NOT NULL
                    )
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def _cache_key(self, rel_path: str) -> str:
        user_scope = str(self.auth.user.get("id") or self.auth.email or "anon")
        return f"{self.auth.api_url}|{user_scope}|{rel_path.lstrip('/')}"

    def get_cache_stats(self) -> Dict[str, Any]:
        hits = self.stats["l1_hits"] + self.stats["l2_hits"] + self.stats["disk_hits"]
        total = hits + self.stats["upstream"]
        rate = round((hits / total) * 100.0, 1) if total > 0 else 100.0
        with self._l1_lock:
            l1_count = len(self._l1)
        return {
            **self.stats,
            "total_hits": hits,
            "total_requests": total,
            "hit_rate_pct": rate,
            "l1_entries": l1_count,
        }

    def prune_cache(self, max_age_days: float = 7.0, max_thumb_mb: float = 200.0) -> None:
        """Remove stale SQLite rows and cap thumb_cache directory size."""
        cutoff = time.time() - (max_age_days * 86400.0)
        try:
            with self._db_lock:
                conn = sqlite3.connect(str(self.db_path), timeout=5.0)
                try:
                    conn.execute("DELETE FROM api_cache WHERE fetched_at < ?", (cutoff,))
                    conn.commit()
                finally:
                    conn.close()
        except Exception:
            pass

        try:
            if not self.thumb_dir.is_dir():
                return
            files = []
            total_bytes = 0
            for p in self.thumb_dir.iterdir():
                if p.is_file():
                    st = p.stat()
                    if st.st_mtime < cutoff:
                        try:
                            p.unlink()
                        except OSError:
                            pass
                    else:
                        files.append((st.st_mtime, st.st_size, p))
                        total_bytes += st.st_size
            limit_bytes = int(max_thumb_mb * 1024 * 1024)
            if total_bytes > limit_bytes:
                files.sort(key=lambda x: x[0])  # oldest first
                for _mt, sz, p in files:
                    if total_bytes <= limit_bytes:
                        break
                    try:
                        p.unlink()
                        total_bytes -= sz
                    except OSError:
                        pass
        except Exception:
            pass

    def _bump_epoch(self, kind: str, detail: str = "") -> None:
        with self._event_cond:
            self.cache_epoch += 1
            self.last_event = {"epoch": self.cache_epoch, "kind": kind, "detail": detail, "ts": time.time()}
            self._event_cond.notify_all()

    def wait_for_event(self, since_epoch: int, timeout: float = 15.0) -> Dict[str, Any]:
        with self._event_cond:
            if self.cache_epoch <= since_epoch:
                self._event_cond.wait(timeout=timeout)
            return dict(self.last_event)

    def _close_upstream(self) -> None:
        if self._upstream_conn is not None:
            try:
                self._upstream_conn.close()
            except Exception:
                pass
            self._upstream_conn = None
            self._upstream_key = None

    def close(self) -> None:
        with self._conn_lock:
            self._close_upstream()

    def _upstream_call(
        self,
        method: str,
        rel_path: str,
        body: Optional[bytes],
        headers: Dict[str, str],
        timeout: float = 20.0,
    ) -> Tuple[int, str, bytes]:
        api_url = self.auth.api_url
        if not api_url:
            return (503, "application/json", json.dumps({"message": "Kitsu server not configured"}).encode("utf-8"))

        rel = rel_path.lstrip("/")
        full_url = f"{api_url.rstrip('/')}/{rel}" if rel else api_url
        parsed = urllib.parse.urlparse(full_url)
        scheme = parsed.scheme.lower()
        host = parsed.hostname or ""
        port = parsed.port or (443 if scheme == "https" else 80)
        req_path = parsed.path or "/"
        if parsed.query:
            req_path += "?" + parsed.query

        verify_ssl = self.auth.verify_ssl
        conn_key = (scheme, port, host, verify_ssl)
        req_headers = {k: v for k, v in headers.items() if k.lower() not in ("host", "connection", "content-length")}
        req_headers["Connection"] = "keep-alive"
        if self.auth.access_token and "Authorization" not in req_headers and "authorization" not in req_headers:
            req_headers["Authorization"] = f"Bearer {self.auth.access_token}"
        if body is not None:
            req_headers["Content-Length"] = str(len(body))

        ctx = None
        if scheme == "https" and not verify_ssl:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE

        with self._conn_lock:
            for attempt in range(2):
                if self._upstream_conn is None or self._upstream_key != conn_key:
                    self._close_upstream()
                    if scheme == "https":
                        self._upstream_conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
                    else:
                        self._upstream_conn = http.client.HTTPConnection(host, port, timeout=timeout)
                    self._upstream_key = conn_key
                try:
                    self._upstream_conn.request(method, req_path, body=body, headers=req_headers)
                    resp = self._upstream_conn.getresponse()
                    raw = resp.read()
                    ctype = resp.getheader("Content-Type") or "application/json"
                    self.stats["upstream"] += 1
                    return resp.status, ctype, raw
                except (http.client.HTTPException, OSError) as exc:
                    self._close_upstream()
                    if attempt == 1:
                        err = json.dumps({"message": f"Upstream Kitsu connection error: {exc}"}).encode("utf-8")
                        return (502, "application/json", err)
        return (502, "application/json", b'{"message":"Upstream Kitsu connection failed"}')

    def _put_l1(self, key: str, entry: CacheEntry) -> None:
        with self._l1_lock:
            self._l1[key] = entry
            self._l1.move_to_end(key)
            while len(self._l1) > self.MAX_L1_ENTRIES:
                self._l1.popitem(last=False)

    def _get_l2_or_disk(self, key: str, rel_path: str) -> Optional[CacheEntry]:
        if rel_path.lower().startswith("pictures/"):
            h = hashlib.sha256(key.encode("utf-8")).hexdigest()
            bin_p = self.thumb_dir / f"{h}.bin"
            meta_p = self.thumb_dir / f"{h}.json"
            if bin_p.is_file() and meta_p.is_file():
                try:
                    meta = json.loads(meta_p.read_text(encoding="utf-8"))
                    entry = CacheEntry(
                        status=int(meta.get("status", 200)),
                        content_type=str(meta.get("content_type", "image/png")),
                        body=bin_p.read_bytes(),
                        fetched_at=float(meta.get("fetched_at", 0.0)),
                    )
                    self.stats["disk_hits"] += 1
                    self._put_l1(key, entry)
                    return entry
                except Exception:
                    return None
            return None

        with self._db_lock:
            conn = sqlite3.connect(str(self.db_path), timeout=5.0)
            try:
                row = conn.execute(
                    "SELECT status, content_type, body, fetched_at FROM api_cache WHERE cache_key = ?",
                    (key,),
                ).fetchone()
                if row:
                    entry = CacheEntry(
                        status=int(row[0]),
                        content_type=str(row[1]),
                        body=bytes(row[2]),
                        fetched_at=float(row[3]),
                    )
                    self.stats["l2_hits"] += 1
                    self._put_l1(key, entry)
                    return entry
            finally:
                conn.close()
        return None

    def _store_cache(self, key: str, rel_path: str, entry: CacheEntry) -> None:
        self._put_l1(key, entry)
        if rel_path.lower().startswith("pictures/"):
            h = hashlib.sha256(key.encode("utf-8")).hexdigest()
            try:
                self.thumb_dir.mkdir(parents=True, exist_ok=True)
                (self.thumb_dir / f"{h}.bin").write_bytes(entry.body)
                (self.thumb_dir / f"{h}.json").write_text(
                    json.dumps(
                        {"status": entry.status, "content_type": entry.content_type, "fetched_at": entry.fetched_at}
                    ),
                    encoding="utf-8",
                )
            except Exception:
                pass
            return

        with self._db_lock:
            conn = sqlite3.connect(str(self.db_path), timeout=5.0)
            try:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO api_cache (cache_key, status, content_type, body, fetched_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (key, entry.status, entry.content_type, sqlite3.Binary(entry.body), entry.fetched_at),
                )
                conn.commit()
            finally:
                conn.close()

    def _fetch_and_cache(self, rel_path: str, headers: Dict[str, str]) -> Tuple[int, str, bytes]:
        key = self._cache_key(rel_path)
        with self._sf_lock:
            existing = self._inflight.get(key)
            if existing is not None:
                ev, box = existing
                is_owner = False
            else:
                ev = threading.Event()
                box = []
                self._inflight[key] = (ev, box)
                is_owner = True

        if not is_owner:
            ev.wait(timeout=20.0)
            if box:
                return box[0]
            return (504, "application/json", b'{"message":"Singleflight timeout"}')

        try:
            req_headers = dict(headers)
            req_headers.pop("Authorization", None)
            req_headers.pop("authorization", None)
            status, ctype, raw = self._upstream_call("GET", rel_path, None, req_headers)
            if status == 401 and self.auth.refresh_or_relogin():
                status, ctype, raw = self._upstream_call("GET", rel_path, None, req_headers)
            if 200 <= status < 300:
                entry = CacheEntry(status=status, content_type=ctype, body=raw, fetched_at=time.time())
                self._store_cache(key, rel_path, entry)
            res = (status, ctype, raw)
            box.append(res)
            return res
        finally:
            with self._sf_lock:
                self._inflight.pop(key, None)
            ev.set()

    def _trigger_swr(self, rel_path: str, headers: Dict[str, str]) -> None:
        key = self._cache_key(rel_path)
        with self._revalidating_lock:
            if key in self._revalidating:
                return
            self._revalidating.add(key)

        def _bg() -> None:
            try:
                self._fetch_and_cache(rel_path, headers)
            finally:
                with self._revalidating_lock:
                    self._revalidating.discard(key)

        threading.Thread(target=_bg, daemon=True, name="KitsuSWR").start()

    def invalidate_for_mutation(self, rel_path: str) -> None:
        """Invalidate relevant GET caches after a POST/PUT/PATCH/DELETE mutation."""
        low = rel_path.lower()
        tokens = ["tasks", "shots", "comments", "sequences", "episodes"]
        if "preview-files" in low or "pictures/" in low:
            tokens.append("pictures/")
        if "projects" in low:
            tokens.append("projects")

        with self._l1_lock:
            to_del = [k for k in self._l1 if any(t in k.lower() for t in tokens)]
            for k in to_del:
                self._l1.pop(k, None)

        with self._db_lock:
            conn = sqlite3.connect(str(self.db_path), timeout=5.0)
            try:
                for tok in tokens:
                    conn.execute("DELETE FROM api_cache WHERE lower(cache_key) LIKE ?", (f"%{tok}%",))
                conn.commit()
            finally:
                conn.close()

        self._bump_epoch("mutation", rel_path)

    def clear_all_cache(self) -> None:
        with self._l1_lock:
            self._l1.clear()
        with self._db_lock:
            conn = sqlite3.connect(str(self.db_path), timeout=5.0)
            try:
                conn.execute("DELETE FROM api_cache")
                conn.commit()
            finally:
                conn.close()
        self._bump_epoch("clear")

    def proxy_request(
        self,
        method: str,
        rel_path: str,
        headers: Optional[Dict[str, str]] = None,
        body: Optional[bytes] = None,
        bypass_cache: bool = False,
    ) -> Tuple[int, str, bytes, str]:
        """Handle a proxied Kitsu API request. Returns (status, content_type, body, cache_state)."""
        hdrs = dict(headers or {})
        m = method.upper()
        rel = rel_path.lstrip("/")

        if m in ("GET", "HEAD") and not bypass_cache and _is_cacheable_get(rel):
            key = self._cache_key(rel)
            fresh_ttl, swr_ttl = _classify_ttl(rel)
            now = time.time()

            with self._l1_lock:
                entry = self._l1.get(key)
                if entry is not None:
                    self._l1.move_to_end(key)
                    age = now - entry.fetched_at
                    if age <= fresh_ttl:
                        self.stats["l1_hits"] += 1
                        return (entry.status, entry.content_type, entry.body, "HIT-RAM")
                    if age <= swr_ttl:
                        self.stats["l1_hits"] += 1
                        self._trigger_swr(rel, hdrs)
                        return (entry.status, entry.content_type, entry.body, "HIT-RAM-SWR")

            l2_entry = self._get_l2_or_disk(key, rel)
            if l2_entry is not None:
                age = now - l2_entry.fetched_at
                tag = "HIT-DISK" if rel.lower().startswith("pictures/") else "HIT-SQLITE"
                if age <= fresh_ttl:
                    return (l2_entry.status, l2_entry.content_type, l2_entry.body, tag)
                if age <= swr_ttl:
                    self._trigger_swr(rel, hdrs)
                    return (l2_entry.status, l2_entry.content_type, l2_entry.body, f"{tag}-SWR")

            st, ctype, raw = self._fetch_and_cache(rel, hdrs)
            return (st, ctype, raw, "MISS")

        # Mutations & non-cacheable requests pass straight through (preserving multipart/binary!)
        req_headers = dict(hdrs)
        req_headers.pop("Authorization", None)
        req_headers.pop("authorization", None)
        st, ctype, raw = self._upstream_call(m, rel, body, req_headers)
        if st == 401 and self.auth.refresh_or_relogin():
            st, ctype, raw = self._upstream_call(m, rel, body, req_headers)
        if m in ("POST", "PUT", "PATCH", "DELETE") and 200 <= st < 300:
            self.invalidate_for_mutation(rel)
        return (st, ctype, raw, "BYPASS")
