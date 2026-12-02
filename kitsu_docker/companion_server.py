"""Enhancement #5: Local HTTP Companion API & Mobile HTML5 Sci-Fi Web Deck (127.0.0.1:47900)."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional
from urllib.parse import unquote


WEB_DECK_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>KITSU DOCKER // Web Deck</title>
<style>
  :root { --bg:#0b0f17; --card:#131b2b; --border:#24324a; --cyan:#00e5ff; --teal:#00ffa6; --text:#e6f1ff; --muted:#94a3b8; }
  * { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
  body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--text); padding:14px; }
  header { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; border-bottom:1px solid var(--border); padding-bottom:10px; margin-bottom:12px; }
  .brand { font-weight:800; letter-spacing:2px; color:var(--cyan); font-size:16px; }
  .tel { font-size:12px; color:var(--teal); font-family:monospace; background:#0f172a; padding:5px 10px; border-radius:999px; border:1px solid var(--border); }
  .pages { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:14px; }
  .page-btn { background:var(--card); color:var(--muted); border:1px solid var(--border); padding:7px 14px; border-radius:8px; cursor:pointer; font-weight:600; font-size:12px; letter-spacing:1px; }
  .page-btn.active { color:var(--cyan); border-color:var(--cyan); box-shadow:0 0 12px rgba(0,229,255,0.25); }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(145px,1fr)); gap:12px; }
  .key { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:14px; display:flex; flex-direction:column; gap:6px; cursor:pointer; position:relative; transition:transform .08s,border-color .15s; }
  .key:active { transform:scale(0.97); }
  .key.running { border-color:var(--accent,var(--cyan)); box-shadow:0 0 16px color-mix(in srgb,var(--accent,var(--cyan)) 35%,transparent); }
  .led { width:9px; height:9px; border-radius:50%; background:#334155; position:absolute; top:12px; right:12px; }
  .key.running .led { background:var(--accent,var(--teal)); box-shadow:0 0 8px var(--accent,var(--teal)); }
  .lbl { font-weight:700; font-size:14px; letter-spacing:0.8px; color:var(--text); }
  .sub { font-size:11px; color:var(--muted); }
  .meta { font-size:11px; font-family:monospace; color:var(--accent,var(--cyan)); margin-top:4px; }
</style>
</head>
<body>
<header>
  <div class="brand">KITSU DOCKER // WEB DECK</div>
  <div class="tel" id="tel">CPU --% • RAM --%</div>
</header>
<div class="pages" id="pages"></div>
<div class="grid" id="grid"></div>
<script>
const token = new URLSearchParams(location.search).get('token') || '';
const hdrs = token ? {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'} : {'Content-Type': 'application/json'};

async function api(path, method='GET', body=null) {
  const opts = {method, headers: hdrs};
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return res.json();
}

async function refresh() {
  try {
    const data = await api('/api/status');
    const t = data.telemetry || {};
    let telText = `CPU ${t.cpu_pct ?? '--'}% • RAM ${t.ram_pct ?? '--'}%`;
    if (t.gpu_pct !== null && t.gpu_pct !== undefined) telText += ` • GPU ${t.gpu_pct}%`;
    document.getElementById('tel').textContent = telText;

    const pagesEl = document.getElementById('pages');
    pagesEl.innerHTML = '';
    (data.pages || []).forEach((p, idx) => {
      const b = document.createElement('button');
      b.className = 'page-btn' + (idx === data.active_page_index ? ' active' : '');
      b.textContent = p.name;
      b.onclick = async () => { await api('/api/page/' + idx, 'POST'); refresh(); };
      pagesEl.appendChild(b);
    });

    const gridEl = document.getElementById('grid');
    gridEl.innerHTML = '';
    const activePage = (data.pages || [])[data.active_page_index] || {app_ids: []};
    const byId = {};
    (data.apps || []).forEach(a => byId[a.id] = a);
    activePage.app_ids.forEach(aid => {
      const a = byId[aid];
      if (!a) return;
      const card = document.createElement('div');
      card.className = 'key' + (a.running ? ' running' : '');
      card.style.setProperty('--accent', a.accent_color || '#00e5ff');
      card.innerHTML = `
        <div class="led"></div>
        <div class="lbl">${a.label}</div>
        <div class="sub">${a.subtitle || ''}</div>
        <div class="meta">${a.running ? ('ONLINE • ' + Math.round(a.ram_mb) + ' MB') : 'STANDBY'}</div>
      `;
      card.onclick = async () => { await api('/api/launch/' + encodeURIComponent(a.id), 'POST', {}); setTimeout(refresh, 250); };
      gridEl.appendChild(card);
    });
  } catch (e) {}
}
refresh();
setInterval(refresh, 2000);
</script>
</body>
</html>
"""


class CompanionAPIServer:
    """Thread-safe HTTP server exposing status, launch, stop, page-switch, and HTML5 Web Deck."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 47900,
        token: str = "",
        status_provider: Optional[Callable[[], Dict[str, Any]]] = None,
        on_launch: Optional[Callable[[str, bool, list], Dict[str, Any]]] = None,
        on_stop: Optional[Callable[[str], Dict[str, Any]]] = None,
        on_page: Optional[Callable[[str], Dict[str, Any]]] = None,
    ) -> None:
        self.host = host
        self.port = port
        self.token = token
        self.status_provider = status_provider or (lambda: {"version": "1.01", "apps": [], "pages": []})
        self.on_launch = on_launch or (lambda aid, fn, args: {"ok": True, "app_id": aid})
        self.on_stop = on_stop or (lambda aid: {"ok": True, "app_id": aid})
        self.on_page = on_page or (lambda target: {"ok": True, "page": target})

        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def bound_port(self) -> int:
        if self._server:
            return int(self._server.server_address[1])
        return self.port

    def start(self) -> bool:
        if self._server is not None:
            return True
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _check_auth(self) -> bool:
                if not parent.token:
                    return True
                auth = self.headers.get("Authorization", "")
                return auth == f"Bearer {parent.token}"

            def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self) -> None:  # noqa: N802
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.end_headers()

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                if path == "/" or path == "/index.html":
                    html = WEB_DECK_HTML.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if not self._check_auth():
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return

                if path == "/api/status":
                    self._send_json(200, parent.status_provider())
                else:
                    self._send_json(404, {"ok": False, "error": "Not found"})

            def do_POST(self) -> None:  # noqa: N802
                if not self._check_auth():
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                path = self.path.split("?", 1)[0]
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    body = json.loads(raw.decode("utf-8")) if raw else {}
                except Exception:
                    body = {}

                if path.startswith("/api/launch/"):
                    aid = unquote(path[len("/api/launch/") :])
                    force_new = bool(body.get("force_new", False))
                    args = body.get("args", [])
                    if not isinstance(args, list):
                        args = []
                    res = parent.on_launch(aid, force_new, [str(x) for x in args])
                    self._send_json(200 if res.get("ok", True) else 404, res)
                elif path.startswith("/api/stop/"):
                    aid = unquote(path[len("/api/stop/") :])
                    res = parent.on_stop(aid)
                    self._send_json(200, res)
                elif path.startswith("/api/page/"):
                    target = unquote(path[len("/api/page/") :])
                    res = parent.on_page(target)
                    self._send_json(200 if res.get("ok", True) else 400, res)
                else:
                    self._send_json(404, {"ok": False, "error": "Not found"})

        try:
            self._server = ThreadingHTTPServer((self.host, self.port), Handler)
            self._server.daemon_threads = True
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True, name="KitsuCompanionAPI")
            self._thread.start()
            return True
        except Exception:
            self._server = None
            self._thread = None
            return False

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
