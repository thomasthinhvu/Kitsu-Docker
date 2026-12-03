"""KITSU DOCKER entry point: sys.path bootstrap, single-instance IPC (--summon), and crash logging."""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import traceback
from pathlib import Path


def _bootstrap_paths() -> None:
    dock_dir = Path(__file__).resolve().parent
    if str(dock_dir) not in sys.path:
        sys.path.insert(0, str(dock_dir))

    # KPM 1.0\Python313 is an embeddable Python (python313._pth ignores PYTHONPATH),
    # so we explicitly insert PythonLibs\Python3\PySide and PythonLibs\Python3.
    vibe_root = dock_dir.parent
    libs_root = vibe_root / "KITSU-PROJECT-manager" / "KPM 1.0" / "PythonLibs" / "Python3"
    pyside_dir = libs_root / "PySide"
    for p in (str(pyside_dir), str(libs_root)):
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)


_bootstrap_paths()

IPC_FILE = Path.home() / ".kitsu_docker" / "ipc.json"
CRASH_LOG = Path.home() / ".kitsu_docker" / "crash.log"
VERSION_FILE = Path(__file__).resolve().parent / "VERSION"


def _read_disk_version() -> str:
    try:
        if VERSION_FILE.is_file():
            return VERSION_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    return "1.14"


def _try_summon_or_upgrade_existing() -> bool:
    if not IPC_FILE.is_file():
        return False
    try:
        info = json.loads(IPC_FILE.read_text(encoding="utf-8"))
        port = int(info.get("port", 0))
        if not port:
            return False
        running_ver = str(info.get("version") or "")
        disk_ver = _read_disk_version()
        if running_ver == disk_ver:
            with socket.create_connection(("127.0.0.1", port), timeout=0.35) as sock:
                sock.sendall(b'{"action":"summon"}\n')
            return True

        # Code on disk was updated -> ask old instance to quit (or terminate its PID)
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.35) as sock:
                sock.sendall(b'{"action":"quit"}\n')
        except Exception:
            pass
        old_pid = int(info.get("pid") or 0)
        if old_pid and old_pid != os.getpid():
            import time
            time.sleep(0.4)
            try:
                import psutil
                if psutil.pid_exists(old_pid):
                    p = psutil.Process(old_pid)
                    for ch in p.children(recursive=True):
                        ch.terminate()
                    p.terminate()
                    p.wait(timeout=1.5)
            except Exception:
                pass
        return False
    except Exception:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KITSU DOCKER — Sci-Fi Stream-Deck Pipeline Launcher")
    parser.add_argument("--summon", action="store_true", help="Summon existing KITSU DOCKER instance or start minimized/shown")
    parser.add_argument("--minimized", action="store_true", help="Start minimized to system tray")
    args = parser.parse_args(argv)

    if _try_summon_or_upgrade_existing():
        return 0

    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication
    import threading

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    from kitsu_docker.config import load_config
    from kitsu_docker.widgets.docker_window import DockerWindow

    class _IPCBridge(QObject):
        summon_requested = Signal()
        quit_requested = Signal()

    app = QApplication(sys.argv)
    app.setApplicationName("KITSU DOCKER")
    app.setQuitOnLastWindowClosed(False)

    cfg = load_config()
    window = DockerWindow(cfg, start_services=True)
    bridge = _IPCBridge()
    bridge.summon_requested.connect(window.summon_dock)
    bridge.quit_requested.connect(app.quit)

    # Start lightweight single-instance IPC server
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)
    port = srv.getsockname()[1]
    IPC_FILE.parent.mkdir(parents=True, exist_ok=True)
    IPC_FILE.write_text(
        json.dumps({"host": "127.0.0.1", "port": port, "pid": os.getpid(), "version": _read_disk_version()}),
        encoding="utf-8",
    )

    stop_ipc = threading.Event()

    def _ipc_loop() -> None:
        srv.settimeout(0.5)
        while not stop_ipc.is_set():
            try:
                conn, _ = srv.accept()
                data = conn.recv(1024)
                conn.close()
                if b"quit" in data:
                    bridge.quit_requested.emit()
                elif b"summon" in data:
                    bridge.summon_requested.emit()
            except socket.timeout:
                continue
            except Exception:
                break

    ipc_thread = threading.Thread(target=_ipc_loop, daemon=True, name="KitsuSingleInstanceIPC")
    ipc_thread.start()

    if not (args.minimized or cfg.start_minimized):
        window.show()

    def _cleanup() -> None:
        stop_ipc.set()
        try:
            srv.close()
        except Exception:
            pass
        window.shutdown_services()
        try:
            if IPC_FILE.is_file():
                IPC_FILE.unlink()
        except Exception:
            pass

    app.aboutToQuit.connect(_cleanup)
    return app.exec()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        CRASH_LOG.parent.mkdir(parents=True, exist_ok=True)
        CRASH_LOG.write_text(traceback.format_exc(), encoding="utf-8")
        raise
