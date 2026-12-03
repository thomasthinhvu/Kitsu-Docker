"""Automated tests for KITSU DOCKER Central Kitsu SSO, Edge Cache Gateway, Pre-Warmer & Multipart Proxy."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DOCK_DIR = Path(__file__).resolve().parent.parent
if str(DOCK_DIR) not in sys.path:
    sys.path.insert(0, str(DOCK_DIR))

from kitsu_docker.companion_server import CompanionAPIServer
from kitsu_docker.kitsu_auth import KitsuAuthManager
from kitsu_docker.kitsu_gateway import KitsuEdgeGateway
from kitsu_docker.kitsu_sync import KitsuSyncEngine


class _MockKitsuState:
    def __init__(self) -> None:
        self.delay_s = 0.06
        self.valid_token = "tok_initial"
        self.get_counts: dict[str, int] = {}
        self.last_multipart_body = b""
        self.last_multipart_ctype = ""
        self.lock = threading.Lock()


def _start_mock_kitsu(state: _MockKitsuState) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _send_json(self, code: int, obj) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            time.sleep(state.delay_s)
            path = self.path.split("?", 1)[0]
            with state.lock:
                state.get_counts[path] = state.get_counts.get(path, 0) + 1

            if path == "/api/auth/refresh-token":
                state.valid_token = "tok_refreshed"
                self._send_json(200, {"access_token": "tok_refreshed"})
                return

            auth = self.headers.get("Authorization", "")
            if auth != f"Bearer {state.valid_token}":
                self._send_json(401, {"message": "Expired"})
                return

            if path == "/api/auth/authenticated":
                self._send_json(200, {"authenticated": True, "user": {"id": "u1", "full_name": "Thomas Vu", "email": "t@v.io"}})
            elif path == "/api/auth/logout":
                self._send_json(200, {"logout": True})
            elif path == "/api/data/projects/open":
                self._send_json(200, [{"id": "p1", "name": "DemoProject"}])
            elif path == "/api/data/task-types":
                self._send_json(200, [{"id": "tt1", "name": "Compositing"}])
            elif path == "/api/data/task-status":
                self._send_json(200, [{"id": "ts1", "name": "WIP"}])
            elif path == "/api/data/persons":
                self._send_json(200, [{"id": "u1", "full_name": "Thomas Vu"}])
            elif path == "/api/data/projects/p1/episodes":
                self._send_json(200, [])
            elif path == "/api/data/projects/p1/sequences":
                self._send_json(200, [{"id": "sq1", "name": "SQ01"}])
            elif path == "/api/data/projects/p1/shots":
                self._send_json(200, [{"id": "sh1", "name": "SH010", "preview_file_id": "prev1"}])
            elif path == "/api/data/projects/p1/tasks":
                self._send_json(200, [{"id": "tk1", "entity_id": "sh1", "task_type_id": "tt1", "task_status_id": "ts1"}])
            elif path == "/api/data/projects/p1/assets":
                self._send_json(200, [])
            elif path == "/api/data/projects/p1/task-types":
                self._send_json(200, [{"id": "tt1", "name": "Compositing"}])
            elif path == "/api/data/projects/p1/task-statuses":
                self._send_json(200, [{"id": "ts1", "name": "WIP"}])
            elif path == "/api/pictures/thumbnails/preview-files/prev1.png":
                png = b"\x89PNG\r\n\x1a\nFAKEPNGDATA"
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(png)))
                self.end_headers()
                self.wfile.write(png)
            else:
                self._send_json(404, {"message": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            length = int(self.headers.get("Content-Length", "0") or "0")
            body = self.rfile.read(length) if length > 0 else b""
            if path == "/api/auth/login":
                state.valid_token = "tok_initial"
                self._send_json(
                    200,
                    {
                        "login": True,
                        "access_token": "tok_initial",
                        "refresh_token": "rtok_1",
                        "user": {"id": "u1", "full_name": "Thomas Vu", "email": "t@v.io"},
                    },
                )
                return
            auth = self.headers.get("Authorization", "")
            if auth != f"Bearer {state.valid_token}":
                self._send_json(401, {"message": "Unauthorized"})
                return
            if path.startswith("/api/pictures/preview-files/"):
                state.last_multipart_body = body
                state.last_multipart_ctype = self.headers.get("Content-Type", "")
                self._send_json(200, {"id": "prev1", "uploaded": True})
                return
            if path.startswith("/api/actions/tasks/"):
                self._send_json(200, {"id": "cmt1", "comment": "ok"})
                return
            self._send_json(200, {"ok": True})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class TestKitsuGateway(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = _MockKitsuState()
        self.mock_srv = _start_mock_kitsu(self.state)
        self.mock_port = self.mock_srv.server_address[1]
        self.mock_url = f"http://127.0.0.1:{self.mock_port}"

        self.auth = KitsuAuthManager(session_file=self.root / "kitsu_session.json")
        self.gw = KitsuEdgeGateway(
            self.auth,
            db_path=self.root / "kitsu_cache.db",
            thumb_dir=self.root / "thumb_cache",
        )
        self.sync = KitsuSyncEngine(self.auth, self.gw)

    def tearDown(self) -> None:
        self.gw.close()
        self.mock_srv.shutdown()
        self.mock_srv.server_close()
        self.tmp.cleanup()

    def test_01_dpapi_login_persistence_and_logout(self) -> None:
        snap = self.auth.login(self.mock_url, "t@v.io", "super_secret_pw", verify_ssl=False, remember_password=True)
        self.assertTrue(snap["authenticated"])
        self.assertEqual(snap["user"]["full_name"], "Thomas Vu")

        # Reload from disk
        auth2 = KitsuAuthManager(session_file=self.root / "kitsu_session.json")
        self.assertTrue(auth2.is_authenticated)
        self.assertEqual(auth2.access_token, "tok_initial")

        # Logout clears secrets
        auth2.logout()
        self.assertFalse(auth2.is_authenticated)
        auth3 = KitsuAuthManager(session_file=self.root / "kitsu_session.json")
        self.assertFalse(auth3.is_authenticated)

    def test_02_l1_ram_l2_sqlite_thumb_cache_and_singleflight(self) -> None:
        self.auth.login(self.mock_url, "t@v.io", "pw")

        # Singleflight: 5 concurrent uncached requests hit upstream only once
        results = []

        def _req() -> None:
            results.append(self.gw.proxy_request("GET", "data/projects/open"))

        threads = [threading.Thread(target=_req) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(results), 5)
        self.assertEqual(self.state.get_counts.get("/api/data/projects/open"), 1)

        # L1 RAM hit is ultra-fast (< 5 ms)
        t0 = time.perf_counter()
        st, _ct, body, cache_tag = self.gw.proxy_request("GET", "data/projects/open")
        dt_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(st, 200)
        self.assertEqual(cache_tag, "HIT-RAM")
        self.assertLess(dt_ms, 5.0)
        self.assertIn(b"DemoProject", body)

        # Clear L1 RAM -> falls back to L2 SQLite without hitting upstream
        with self.gw._l1_lock:
            self.gw._l1.clear()
        st2, _ct2, _body2, cache_tag2 = self.gw.proxy_request("GET", "data/projects/open")
        self.assertEqual(st2, 200)
        self.assertEqual(cache_tag2, "HIT-SQLITE")
        self.assertEqual(self.state.get_counts.get("/api/data/projects/open"), 1)

        # Thumbnail disk cache
        st_t1, ct_t1, b_t1, tag_t1 = self.gw.proxy_request("GET", "pictures/thumbnails/preview-files/prev1.png")
        self.assertEqual(st_t1, 200)
        self.assertEqual(ct_t1, "image/png")
        self.assertEqual(tag_t1, "MISS")
        with self.gw._l1_lock:
            self.gw._l1.clear()
        st_t2, _ct_t2, b_t2, tag_t2 = self.gw.proxy_request("GET", "pictures/thumbnails/preview-files/prev1.png")
        self.assertEqual(st_t2, 200)
        self.assertEqual(tag_t2, "HIT-DISK")
        self.assertEqual(b_t1, b_t2)

    def test_03_multipart_passthrough_invalidation_and_401_refresh(self) -> None:
        self.auth.login(self.mock_url, "t@v.io", "pw")
        # Warm tasks
        st, _, _, _ = self.gw.proxy_request("GET", "data/projects/p1/tasks")
        self.assertEqual(st, 200)
        epoch_before = self.gw.cache_epoch

        # Multipart upload passthrough
        boundary = "----TestBoundary123"
        mp_body = f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.png\"\r\n\r\nPNG\r\n--{boundary}--\r\n".encode("utf-8")
        st_up, _, _, _ = self.gw.proxy_request(
            "POST",
            "pictures/preview-files/prev1",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            body=mp_body,
        )
        self.assertEqual(st_up, 200)
        self.assertEqual(self.state.last_multipart_body, mp_body)
        self.assertIn(boundary, self.state.last_multipart_ctype)

        # Write-through invalidation on comment mutation
        st_c, _, _, _ = self.gw.proxy_request("POST", "actions/tasks/tk1/comment", body=b'{"comment":"ok"}')
        self.assertEqual(st_c, 200)
        self.assertGreater(self.gw.cache_epoch, epoch_before)

        # Tasks cache should have been invalidated
        st_after, _, _, tag_after = self.gw.proxy_request("GET", "data/projects/p1/tasks")
        self.assertEqual(st_after, 200)
        self.assertEqual(tag_after, "MISS")

        # 401 auto-refresh
        self.state.valid_token = "tok_server_rotated"
        st_ref, _, _, _ = self.gw.proxy_request("GET", "data/persons")
        self.assertEqual(st_ref, 200)
        self.assertEqual(self.auth.access_token, "tok_refreshed")

    def test_04_prewarmer_and_companion_proxy_http(self) -> None:
        self.auth.login(self.mock_url, "t@v.io", "pw")
        done_ev = threading.Event()
        summary_box = []

        def _on_done(s: dict) -> None:
            summary_box.append(s)
            done_ev.set()

        self.sync.warm_async(on_done=_on_done)
        self.assertTrue(done_ev.wait(timeout=5.0))
        self.assertTrue(summary_box[0]["ok"])
        self.assertEqual(summary_box[0]["shots"], 1)
        self.assertEqual(summary_box[0]["thumbs"], 1)

        # Serve via CompanionAPIServer
        srv = CompanionAPIServer(
            host="127.0.0.1",
            port=0,
            kitsu_auth=self.auth,
            kitsu_gateway=self.gw,
            kitsu_sync=self.sync,
        )
        self.assertTrue(srv.start())
        try:
            base = f"http://127.0.0.1:{srv.bound_port}"
            with urllib.request.urlopen(f"{base}/api/kitsu/session", timeout=2.0) as resp:
                sess = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(sess["authenticated"])
                self.assertEqual(sess["active_project_id"], "p1")

            with urllib.request.urlopen(f"{base}/kitsu/api/data/projects/p1/shots", timeout=2.0) as resp:
                self.assertEqual(resp.headers.get("X-Kitsu-Cache"), "HIT-RAM")
                shots = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(shots[0]["name"], "SH010")

            # Verify cache stats & user-scoped key isolation
            stats = self.gw.get_cache_stats()
            self.assertGreaterEqual(stats["l1_hits"], 1)
            self.assertGreater(stats["hit_rate_pct"], 0.0)
            key_u1 = self.gw._cache_key("data/projects/open")
            self.auth.user = {"id": "u2", "full_name": "Other User"}
            key_u2 = self.gw._cache_key("data/projects/open")
            self.assertNotEqual(key_u1, key_u2)
        finally:
            srv.stop()

    def test_05_e2e_plugins_sso_and_cache_prune(self) -> None:
        # Verify cache pruning removes expired entries
        self.auth.login(self.mock_url, "t@v.io", "pw")
        self.gw.proxy_request("GET", "data/persons")
        self.gw.prune_cache(max_age_days=0.0)  # prune everything older than now
        with self.gw._l1_lock:
            self.gw._l1.clear()
        st, _, _, tag = self.gw.proxy_request("GET", "data/persons")
        self.assertEqual(st, 200)
        self.assertEqual(tag, "MISS")

        # Verify Data Kitsu Tools & Kitsu Feedback probe_kitsu_docker_session against live CompanionAPIServer
        srv = CompanionAPIServer(
            host="127.0.0.1",
            port=0,
            kitsu_auth=self.auth,
            kitsu_gateway=self.gw,
            kitsu_sync=self.sync,
        )
        self.assertTrue(srv.start())
        old_env = os.environ.get("KITSU_DOCKER_SESSION_URL")
        try:
            os.environ["KITSU_DOCKER_SESSION_URL"] = f"http://127.0.0.1:{srv.bound_port}/api/kitsu/session"
            dkt_dir = str(DOCK_DIR.parent / "Kitsu-Data-tools2.0")
            kf_dir = str(DOCK_DIR.parent / "Kitsu-Feedback")
            for d in (dkt_dir, kf_dir):
                if d not in sys.path:
                    sys.path.append(d)
            import importlib
            dkt_client = importlib.import_module("kitsu_client")
            sso = dkt_client.probe_kitsu_docker_session(timeout=1.0)
            self.assertIsNotNone(sso)
            self.assertTrue(sso["authenticated"])
            self.assertIn("/kitsu/api", sso["gateway_api_url"])
        finally:
            if old_env is None:
                os.environ.pop("KITSU_DOCKER_SESSION_URL", None)
            else:
                os.environ["KITSU_DOCKER_SESSION_URL"] = old_env
            srv.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
