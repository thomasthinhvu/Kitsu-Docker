"""Hyper-Warm Standby Python + PySide6 Worker for ~80-150ms app launches.

Because KPM 1.0/Python313 is a Windows embeddable Python (python313._pth ignores PYTHONPATH),
this worker explicitly inserts KPM 1.0/PythonLibs/Python3/PySide and Python3 into sys.path
and pre-imports PySide6 before waiting on localhost TCP for a launch command.
"""

from __future__ import annotations

import json
import os
import runpy
import socket
import sys
from pathlib import Path


def _bootstrap_kpm_libs() -> None:
    dock_dir = Path(__file__).resolve().parent.parent
    vibe_root = dock_dir.parent
    libs_root = vibe_root / "KITSU-PROJECT-manager" / "KPM 1.0" / "PythonLibs" / "Python3"
    pyside_dir = libs_root / "PySide"
    for p in (str(pyside_dir), str(libs_root)):
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)


def main() -> int:
    _bootstrap_kpm_libs()

    # Pre-warm Qt & PySide6 DLLs in RAM
    try:
        import PySide6.QtCore  # noqa: F401
        import PySide6.QtGui  # noqa: F401
        import PySide6.QtWidgets  # noqa: F401
    except Exception:
        pass

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    # Signal readiness to HyperLaunchEngine
    sys.stdout.write(f"READY:{port}\n")
    sys.stdout.flush()

    try:
        conn, _ = srv.accept()
        chunks = []
        while True:
            data = conn.recv(65536)
            if not data:
                break
            chunks.append(data)
        conn.close()
    finally:
        srv.close()

    if not chunks:
        return 0

    payload = json.loads(b"".join(chunks).decode("utf-8"))
    if payload.get("action") == "quit":
        return 0

    script = payload.get("script", "")
    cwd = payload.get("cwd", "")
    args = payload.get("args", [])
    env = payload.get("env", {})

    if not script or not os.path.isfile(script):
        return 1

    for k, v in env.items():
        os.environ[str(k)] = str(v)

    if cwd and os.path.isdir(cwd):
        os.chdir(cwd)
        if cwd not in sys.path:
            sys.path.insert(0, cwd)

    script_dir = str(Path(script).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)

    sys.argv = [script] + [str(a) for a in args]
    runpy.run_path(script, run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
