"""Proactive Background Pre-Warmer for KITSU DOCKER Edge Cache."""

from __future__ import annotations

import json
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional

from kitsu_docker.kitsu_auth import KitsuAuthManager
from kitsu_docker.kitsu_gateway import KitsuEdgeGateway


class KitsuSyncEngine:
    """Warms Kitsu metadata, project hierarchy, tasks, and shot thumbnails in parallel."""

    def __init__(self, auth: KitsuAuthManager, gateway: KitsuEdgeGateway) -> None:
        self.auth = auth
        self.gateway = gateway
        self._lock = threading.Lock()
        self._running = False
        self.projects: List[Dict[str, Any]] = []

    def is_syncing(self) -> bool:
        with self._lock:
            return self._running

    def _get_json(self, rel_path: str, bypass_cache: bool = False) -> Any:
        st, _ctype, body, _cache = self.gateway.proxy_request("GET", rel_path, bypass_cache=bypass_cache)
        if 200 <= st < 300 and body:
            try:
                return json.loads(body.decode("utf-8", errors="replace"))
            except ValueError:
                return None
        return None

    def warm_async(
        self,
        project_id: str = "",
        force: bool = False,
        on_done: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        with self._lock:
            if self._running and not force:
                return
            self._running = True

        def _run() -> None:
            summary: Dict[str, Any] = {"ok": False, "projects": [], "shots": 0, "thumbs": 0}
            try:
                if not self.auth.is_authenticated:
                    if not self.auth.verify_or_restore():
                        return
                if force:
                    self.gateway.clear_all_cache()

                with ThreadPoolExecutor(max_workers=6, thread_name_prefix="KitsuWarm") as pool:
                    f_proj = pool.submit(self._get_json, "data/projects/open", force)
                    f_tt = pool.submit(self._get_json, "data/task-types", force)
                    f_ts = pool.submit(self._get_json, "data/task-status", force)
                    f_per = pool.submit(self._get_json, "data/persons", force)

                    projects = f_proj.result()
                    if isinstance(projects, list):
                        self.projects = sorted(projects, key=lambda x: str(x.get("name") or "").lower())
                    else:
                        self.projects = []
                    f_tt.result()
                    f_ts.result()
                    f_per.result()

                    target_pid = project_id or self.auth.active_project_id
                    if not target_pid and self.projects:
                        target_pid = str(self.projects[0].get("id") or "")
                        pname = str(self.projects[0].get("name") or "")
                        if target_pid:
                            self.auth.set_active_project(target_pid, pname)

                    shot_count = 0
                    thumb_count = 0
                    if target_pid:
                        pid_q = urllib.parse.quote(str(target_pid), safe="")
                        f_ep = pool.submit(self._get_json, f"data/projects/{pid_q}/episodes", force)
                        f_sq = pool.submit(self._get_json, f"data/projects/{pid_q}/sequences", force)
                        f_sh = pool.submit(self._get_json, f"data/projects/{pid_q}/shots", force)
                        f_tk = pool.submit(self._get_json, f"data/projects/{pid_q}/tasks", force)
                        f_as = pool.submit(self._get_json, f"data/projects/{pid_q}/assets", force)
                        pool.submit(self._get_json, f"data/projects/{pid_q}/task-types", force)
                        pool.submit(self._get_json, f"data/projects/{pid_q}/task-statuses", force)

                        f_ep.result()
                        f_sq.result()
                        shots = f_sh.result()
                        f_tk.result()
                        f_as.result()

                        if isinstance(shots, list):
                            shot_count = len(shots)
                            thumb_futs = []
                            for s in shots[:60]:
                                prev_id = str(s.get("preview_file_id") or "").strip()
                                if prev_id:
                                    pq = urllib.parse.quote(prev_id, safe="")
                                    thumb_futs.append(
                                        pool.submit(
                                            self.gateway.proxy_request,
                                            "GET",
                                            f"pictures/thumbnails/preview-files/{pq}.png",
                                            None,
                                            None,
                                            False,
                                        )
                                    )
                            for tf in thumb_futs:
                                try:
                                    st, _, _, _ = tf.result()
                                    if 200 <= st < 300:
                                        thumb_count += 1
                                except Exception:
                                    pass

                    summary = {
                        "ok": True,
                        "projects": list(self.projects),
                        "active_project_id": target_pid,
                        "shots": shot_count,
                        "thumbs": thumb_count,
                    }
            except Exception as exc:
                summary["error"] = str(exc)
            finally:
                with self._lock:
                    self._running = False
                if on_done:
                    try:
                        on_done(summary)
                    except Exception:
                        pass

        threading.Thread(target=_run, daemon=True, name="KitsuPreWarmer").start()
