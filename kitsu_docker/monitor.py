"""Background QThread monitor for app states, per-app RAM, and system telemetry."""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QThread, Signal

from kitsu_docker.config import DockConfig
from kitsu_docker.platform_bridge import get_system_telemetry, scan_running_processes


class DockMonitorThread(QThread):
    """Polls OS processes & system telemetry off the main GUI thread."""

    status_updated = Signal(dict)     # {app_id: {"pids": [...], "ram_mb": float, "running": bool}}
    telemetry_updated = Signal(dict)  # {"cpu_pct": float, "ram_pct": float, "gpu_pct": Optional[float]}

    def __init__(
        self,
        config: DockConfig,
        warm_pid_provider: Optional[Callable[[], Optional[int]]] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self._warm_pid_provider = warm_pid_provider
        self._stop_requested = False

    def stop(self) -> None:
        """Request clean thread termination and wait."""
        self._stop_requested = True
        self.requestInterruption()
        self.wait(5000)

    def run(self) -> None:
        last_telemetry = 0.0
        while not self._stop_requested and not self.isInterruptionRequested():
            matchers: Dict[str, Dict[str, Any]] = {}
            for app in self.config.apps:
                if app.kind == "app" and app.script_path:
                    matchers[app.id] = {
                        "script_path": app.script_path,
                        "window_titles": app.window_titles,
                    }

            exclude = set()
            if self._warm_pid_provider:
                wpid = self._warm_pid_provider()
                if wpid:
                    exclude.add(wpid)

            raw = scan_running_processes(matchers, exclude_pids=exclude)
            status_payload: Dict[str, Dict[str, Any]] = {}
            for aid, (pids, ram_mb) in raw.items():
                status_payload[aid] = {
                    "pids": pids,
                    "ram_mb": round(ram_mb, 1),
                    "running": len(pids) > 0,
                }
            if not self._stop_requested:
                self.status_updated.emit(status_payload)

            now = time.monotonic()
            tel_interval = max(0.8, self.config.telemetry_interval_ms / 1000.0)
            if not self._stop_requested and not self.isInterruptionRequested() and self.config.show_telemetry and (now - last_telemetry >= tel_interval):
                last_telemetry = now
                tel = get_system_telemetry()
                if not self._stop_requested:
                    self.telemetry_updated.emit(tel)

            # Interruptible sleep in 100ms slices
            total_ms = max(400, int(self.config.poll_interval_ms))
            elapsed = 0
            while elapsed < total_ms and not self._stop_requested and not self.isInterruptionRequested():
                self.msleep(100)
                elapsed += 100
