"""HyperLaunchEngine: 3-Tier Launch Architecture (Focus/IPC -> Warm Pool -> Direct Popen) + Drop & Macros."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from kitsu_docker.app_registry import AppEntry, get_kpm_python_dir, get_kpm_python_libs
from kitsu_docker.config import DockConfig
from kitsu_docker.platform_bridge import (
    IS_WINDOWS,
    detached_popen_kwargs,
    focus_window_by_pid_or_title,
    kill_pids,
    open_path_in_os,
)


@dataclass
class WarmSlot:
    process: subprocess.Popen
    port: int


@dataclass
class LaunchResult:
    ok: bool
    tier: str  # "focus" | "ipc" | "warm" | "direct" | "macro" | "folder" | "url" | "error"
    message: str
    pid: Optional[int] = None


class HyperLaunchEngine:
    """Manages standby warm workers, IPC wakeups, direct spawns, drop routing, and macros."""

    def __init__(self, config: DockConfig, kitsu_auth: Any = None) -> None:
        self.config = config
        self.kitsu_auth = kitsu_auth
        self._warm_slots: List[WarmSlot] = []
        self._warm_lock = threading.Lock()
        self._shutting_down = False

    def get_warm_pid(self) -> Optional[int]:
        pids = self.get_warm_pids()
        return pids[0] if pids else None

    def get_warm_pids(self) -> List[int]:
        with self._warm_lock:
            self._warm_slots = [s for s in self._warm_slots if s.process.poll() is None]
            return [s.process.pid for s in self._warm_slots]

    def ensure_warm_pool(self) -> None:
        """Asynchronously ensure configured number of warm standby workers are ready."""
        if self._shutting_down or not self.config.warm_pool_enabled:
            return
        target = max(1, min(3, int(getattr(self.config, "warm_pool_size", 2))))
        with self._warm_lock:
            self._warm_slots = [s for s in self._warm_slots if s.process.poll() is None]
            needed = max(0, target - len(self._warm_slots))
        for _ in range(needed):
            threading.Thread(target=self._spawn_warm_worker, daemon=True, name="WarmPoolSpawner").start()

    def _resolve_kpm_python(self, gui: bool = True) -> str:
        if self.config.custom_python_exe and os.path.isfile(self.config.custom_python_exe):
            return self.config.custom_python_exe
        py_dir = get_kpm_python_dir()
        exe_name = "pythonw.exe" if (IS_WINDOWS and gui) else ("python.exe" if IS_WINDOWS else "python3")
        candidate = py_dir / exe_name
        if candidate.is_file():
            return str(candidate)
        return sys.executable

    def _resolve_venv_python(self, app: AppEntry) -> str:
        base = Path(app.working_dir) if app.working_dir else Path(app.script_path).parent
        candidates = [
            base / ".venv-portable" / "Scripts" / "pythonw.exe",
            base / ".venv-portable" / "Scripts" / "python.exe",
            base / ".venv" / "Scripts" / "pythonw.exe",
            base / ".venv" / "Scripts" / "python.exe",
            base / ".venv-portable" / "bin" / "python",
            base / ".venv" / "bin" / "python",
        ]
        for c in candidates:
            if c.is_file():
                return str(c)
        return self._resolve_kpm_python(gui=True)

    def _spawn_warm_worker(self) -> None:
        target = max(1, min(3, int(getattr(self.config, "warm_pool_size", 2))))
        with self._warm_lock:
            if self._shutting_down or not self.config.warm_pool_enabled:
                return
            self._warm_slots = [s for s in self._warm_slots if s.process.poll() is None]
            if len(self._warm_slots) >= target:
                return

        py_exe = self._resolve_kpm_python(gui=True)
        worker_script = str(Path(__file__).resolve().parent / "warm_worker.py")
        if not os.path.isfile(worker_script):
            return

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if IS_WINDOWS else 0
        try:
            proc = subprocess.Popen(
                [py_exe, "-u", worker_script],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                text=True,
                creationflags=creationflags,
            )
            if proc.stdout is None:
                return
            line = proc.stdout.readline().strip()
            try:
                proc.stdout.close()
            except Exception:
                pass
            if line.startswith("READY:"):
                port = int(line.split(":", 1)[1])
                with self._warm_lock:
                    self._warm_slots = [s for s in self._warm_slots if s.process.poll() is None]
                    if self._shutting_down or len(self._warm_slots) >= target:
                        try:
                            proc.terminate()
                        except Exception:
                            pass
                        return
                    self._warm_slots.append(WarmSlot(process=proc, port=port))
            else:
                try:
                    proc.terminate()
                except Exception:
                    pass
        except Exception:
            pass

    def shutdown(self) -> None:
        """Cleanly terminate any unused warm standby workers."""
        self._shutting_down = True
        with self._warm_lock:
            slots = list(self._warm_slots)
            self._warm_slots.clear()
        for slot in slots:
            if slot.process.poll() is None:
                try:
                    with socket.create_connection(("127.0.0.1", slot.port), timeout=0.3) as sock:
                        sock.sendall(json.dumps({"action": "quit"}).encode("utf-8"))
                except Exception:
                    pass
                try:
                    slot.process.terminate()
                    slot.process.wait(timeout=1.0)
                except Exception:
                    pass

    def launch_app(
        self,
        app: AppEntry,
        running_pids: Optional[List[int]] = None,
        force_new: bool = False,
        extra_args: Optional[List[str]] = None,
        macro_dispatch_cb: Optional[Callable[[str, int], None]] = None,
    ) -> LaunchResult:
        """Launch or focus an app using the 3-tier hyper-launch architecture."""
        pids = running_pids or []

        # Non-app kinds
        if app.kind == "folder":
            ok = open_path_in_os(app.working_dir or app.script_path)
            return LaunchResult(ok, "folder", "Opened folder" if ok else "Failed to open folder")

        if app.kind == "url":
            ok = open_path_in_os(app.script_path)
            return LaunchResult(ok, "url", "Opened URL" if ok else "Failed to open URL")

        if app.kind == "macro":
            if macro_dispatch_cb:
                acc_delay = 0
                for step in app.macro_steps:
                    acc_delay += int(step.get("delay_ms", 0))
                    target_id = str(step.get("app_id", ""))
                    if target_id:
                        macro_dispatch_cb(target_id, acc_delay)
                return LaunchResult(True, "macro", f"Dispatched macro {app.label}")
            return LaunchResult(False, "error", "No macro dispatcher available")

        # Tier 1: Instant Focus / IPC Wake
        if not force_new and not extra_args:
            if self._try_ipc_wake(app):
                focus_window_by_pid_or_title(pids, app.window_titles)
                return LaunchResult(True, "ipc", f"Woke {app.label} via IPC")
            if pids:
                if focus_window_by_pid_or_title(pids, app.window_titles):
                    return LaunchResult(True, "focus", f"Focused {app.label}")

        # Validate target exists
        if not app.script_path or not os.path.exists(app.script_path):
            return LaunchResult(False, "error", f"Script not found: {app.script_path}")

        args = list(app.args) + list(extra_args or [])
        cwd = app.working_dir if (app.working_dir and os.path.isdir(app.working_dir)) else str(Path(app.script_path).parent)
        env = self._build_env(app)

        # Tier 2: Hyper-Warm Standby Pool
        if app.runtime_mode == "warm_kpm" and self.config.warm_pool_enabled:
            dispatched_pid = self._try_warm_dispatch(app.script_path, cwd, args, env)
            if dispatched_pid is not None:
                self.ensure_warm_pool()
                return LaunchResult(True, "warm", f"Warm-launched {app.label}", pid=dispatched_pid)

        # Tier 3: Zero-Shell Direct Spawn
        return self._direct_spawn(app, cwd, args, env)

    def handle_drop(self, app: AppEntry, dropped_paths: List[str], running_pids: Optional[List[int]] = None) -> LaunchResult:
        """Route dropped files/folders to an app with its configured flag."""
        if not dropped_paths:
            return LaunchResult(False, "error", "No files dropped")
        target = dropped_paths[0]
        extra_args = [app.drop_flag, target] if app.drop_flag else [target]
        return self.launch_app(app, running_pids=running_pids, force_new=False, extra_args=extra_args)

    def run_secondary_action(self, action: Dict[str, Any]) -> LaunchResult:
        script = str(action.get("script_path", ""))
        if not script or not os.path.exists(script):
            return LaunchResult(False, "error", f"Action script not found: {script}")
        cwd = str(Path(script).parent)
        try:
            proc = subprocess.Popen([script], cwd=cwd, **detached_popen_kwargs())
            return LaunchResult(True, "direct", f"Started {action.get('label', 'action')}", pid=proc.pid)
        except Exception as exc:
            return LaunchResult(False, "error", str(exc))

    def stop_app(self, pids: List[int]) -> int:
        return kill_pids(pids)

    def _build_env(self, app: AppEntry) -> Dict[str, str]:
        env = os.environ.copy()
        for k, v in app.env_overrides.items():
            env[str(k)] = str(v)
        if self.config.companion_enabled:
            gw_host = "127.0.0.1" if self.config.companion_host in ("0.0.0.0", "") else self.config.companion_host
            base = f"http://{gw_host}:{self.config.companion_port}"
            env["KITSU_DOCKER_SESSION_URL"] = f"{base}/api/kitsu/session"
            if self.kitsu_auth is not None and self.kitsu_auth.is_authenticated:
                env["KITSU_DOCKER_GATEWAY"] = f"{base}/kitsu/api"
                env["KITSU_DOCKER_SESSION_FILE"] = str(self.kitsu_auth.session_file)
                if self.kitsu_auth.active_project_id:
                    env["KITSU_DOCKER_PROJECT_ID"] = self.kitsu_auth.active_project_id
        return env

    def _try_warm_dispatch(self, script: str, cwd: str, args: List[str], env: Dict[str, str]) -> Optional[int]:
        slot: Optional[WarmSlot] = None
        with self._warm_lock:
            self._warm_slots = [s for s in self._warm_slots if s.process.poll() is None]
            if self._warm_slots:
                slot = self._warm_slots.pop(0)
        if not slot:
            return None
        try:
            payload = json.dumps({"script": script, "cwd": cwd, "args": args, "env": env}).encode("utf-8")
            with socket.create_connection(("127.0.0.1", slot.port), timeout=0.5) as sock:
                sock.sendall(payload)
            return slot.process.pid
        except Exception:
            try:
                slot.process.terminate()
                slot.process.wait(timeout=1.0)
            except Exception:
                pass
            return None

    def _direct_spawn(self, app: AppEntry, cwd: str, args: List[str], env: Dict[str, str]) -> LaunchResult:
        try:
            if app.runtime_mode == "system_exe" or app.script_path.lower().endswith((".bat", ".cmd", ".exe")):
                cmd = [app.script_path] + args
            elif app.runtime_mode == "venv_python":
                py_exe = app.python_exe or self._resolve_venv_python(app)
                cmd = [py_exe, app.script_path] + args
            elif app.runtime_mode in ("kpm_python", "warm_kpm"):
                py_exe = app.python_exe or self._resolve_kpm_python(gui=True)
                if app.id == "kpm":
                    cmd = [py_exe, app.script_path] + args
                else:
                    # Bootstrap KPM PythonLibs into sys.path because python313._pth ignores PYTHONPATH
                    libs = get_kpm_python_libs()
                    bootstrap = (
                        "import sys, os, runpy; "
                        f"sys.path[:0] = {libs!r} + [{cwd!r}]; "
                        f"sys.argv = [{app.script_path!r}] + {args!r}; "
                        f"runpy.run_path({app.script_path!r}, run_name='__main__')"
                    )
                    cmd = [py_exe, "-c", bootstrap]
            else:
                py_exe = app.python_exe or sys.executable
                cmd = [py_exe, app.script_path] + args

            proc = subprocess.Popen(cmd, cwd=cwd, env=env, **detached_popen_kwargs())
            return LaunchResult(True, "direct", f"Launched {app.label}", pid=proc.pid)
        except Exception as exc:
            return LaunchResult(False, "error", f"Launch failed: {exc}")

    def _try_ipc_wake(self, app: AppEntry) -> bool:
        try:
            if app.ipc_kind == "tcp_json" and app.ipc_file and os.path.isfile(app.ipc_file):
                info = json.loads(Path(app.ipc_file).read_text(encoding="utf-8"))
                host = info.get("host", "127.0.0.1")
                port = int(info.get("port", 0))
                if port:
                    msg: Dict[str, Any] = {"action": "show"}
                    if info.get("token"):
                        msg["token"] = info["token"]
                    with socket.create_connection((host, port), timeout=0.25) as sock:
                        sock.sendall((json.dumps(msg) + "\n").encode("utf-8"))
                    return True
            elif app.ipc_kind == "tcp_wake" and app.ipc_port:
                with socket.create_connection((app.ipc_host or "127.0.0.1", int(app.ipc_port)), timeout=0.25) as sock:
                    sock.sendall(b'{"action":"show"}\n')
                return True
            elif app.ipc_kind == "http_ping" and app.ipc_file and os.path.isfile(app.ipc_file):
                info = json.loads(Path(app.ipc_file).read_text(encoding="utf-8"))
                port = int(info.get("port", 0))
                host = info.get("host", "127.0.0.1")
                if port:
                    url = f"http://{host}:{port}{app.ipc_endpoint or '/ping'}"
                    with urllib.request.urlopen(url, timeout=0.25) as resp:
                        return resp.status == 200
            elif app.ipc_kind == "prism_tray" and app.ipc_port:
                with socket.create_connection((app.ipc_host or "127.0.0.1", int(app.ipc_port)), timeout=0.2) as sock:
                    return True
        except Exception:
            return False
        return False
