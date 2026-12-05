"""Cross-platform OS bridge: detached process kwargs, window focus, PID scan, global hotkey, telemetry."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore

IS_WINDOWS = sys.platform.startswith("win")
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def detached_popen_kwargs() -> Dict[str, Any]:
    """Return subprocess.Popen kwargs for completely detached, crash-isolated child processes."""
    kwargs: Dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if IS_WINDOWS:
        detached = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        new_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        kwargs["creationflags"] = detached | new_group | no_window
    else:
        kwargs["start_new_session"] = True
    return kwargs


def open_path_in_os(target: str) -> bool:
    """Open a folder or URL in the OS file manager / browser."""
    if not target:
        return False
    try:
        if IS_WINDOWS:
            os.startfile(target)  # type: ignore[attr-defined]
            return True
        if IS_MACOS:
            subprocess.Popen(["open", target], **detached_popen_kwargs())
            return True
        subprocess.Popen(["xdg-open", target], **detached_popen_kwargs())
        return True
    except Exception:
        return False


def set_windows_autostart(enabled: bool, target_path: str) -> bool:
    """Enable or disable HKCU Run autostart on Windows."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                cmd = f'wscript.exe "{target_path}"' if target_path.lower().endswith(".vbs") else f'"{target_path}"'
                winreg.SetValueEx(key, "KitsuDocker", 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, "KitsuDocker")
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def is_windows_autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, "KitsuDocker")
            return True
    except Exception:
        return False


def focus_window_by_pid_or_title(pids: List[int], titles: List[str]) -> bool:
    """Attempt to raise and focus an existing application window."""
    if IS_WINDOWS:
        return _win32_focus_window(pids, titles)
    if IS_MACOS:
        return _macos_focus_window(pids, titles)
    if IS_LINUX:
        return _linux_focus_window(pids, titles)
    return False


def _win32_focus_window(pids: List[int], titles: List[str]) -> bool:
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        pid_set = set(pids)
        lower_titles = [t.lower() for t in titles if t]
        matched_hwnds: List[int] = []

        EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            proc_id = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
            if proc_id.value in pid_set:
                matched_hwnds.append(hwnd)
                return False
            if lower_titles:
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    title_low = buf.value.lower()
                    if any(t in title_low for t in lower_titles):
                        matched_hwnds.append(hwnd)
                        return False
            return True

        user32.EnumWindows(EnumWindowsProc(callback), 0)
        if not matched_hwnds:
            return False

        hwnd = matched_hwnds[0]
        SW_RESTORE = 9
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        fg_hwnd = user32.GetForegroundWindow()
        cur_tid = kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
        attached = False
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(cur_tid, fg_tid, False)
        return True
    except Exception:
        return False


def _macos_focus_window(pids: List[int], titles: List[str]) -> bool:
    try:
        for pid in pids:
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    f'tell application "System Events" to set frontmost of every process whose unix id is {pid} to true',
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            )
            return True
    except Exception:
        pass
    return False


def _linux_focus_window(pids: List[int], titles: List[str]) -> bool:
    try:
        if shutil.which("wmctrl"):
            for t in titles:
                res = subprocess.run(["wmctrl", "-a", t], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5)
                if res.returncode == 0:
                    return True
        if shutil.which("xdotool"):
            for pid in pids:
                out = subprocess.check_output(["xdotool", "search", "--pid", str(pid)], text=True, timeout=1.5).strip()
                if out:
                    wid = out.splitlines()[0]
                    subprocess.run(["xdotool", "windowactivate", wid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5)
                    return True
    except Exception:
        pass
    return False


def scan_running_processes(
    app_matchers: Dict[str, Dict[str, Any]],
    exclude_pids: Optional[set[int]] = None,
) -> Dict[str, Tuple[List[int], float]]:
    """Scan OS processes once and match against registered apps.

    Returns {app_id: ([pids], total_ram_mb)}.
    """
    results: Dict[str, Tuple[List[int], float]] = {aid: ([], 0.0) for aid in app_matchers}
    if psutil is None:
        return results

    skip_pids = set(exclude_pids or set())
    skip_pids.add(os.getpid())

    norm_matchers: Dict[str, Tuple[str, str]] = {}
    for aid, info in app_matchers.items():
        script = os.path.normcase(os.path.normpath(info.get("script_path", "")))
        script_name = os.path.basename(script) if script else ""
        norm_matchers[aid] = (script, script_name)

    _CANDIDATE_PROC_PREFIXES = (
        "python",
        "py",
        "kpm",
        "prism",
        "nuke",
        "exr",
        "auto",
        "jkrender",
        "kitsu",
    )

    try:
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pid = proc.info["pid"]
                if pid in skip_pids:
                    continue
                pname = (proc.info.get("name") or "").lower()
                if not pname.startswith(_CANDIDATE_PROC_PREFIXES):
                    continue
                cmdline = proc.cmdline()
                if not cmdline:
                    continue
                joined = os.path.normcase(" ".join(cmdline))
                # Skip warm_worker processes that are still idle standby
                if "warm_worker.py" in joined:
                    continue

                mem_info = proc.memory_info()
                mem_mb = (mem_info.rss / (1024.0 * 1024.0)) if mem_info else 0.0

                for aid, (script_full, script_name) in norm_matchers.items():
                    if not script_full:
                        continue
                    if script_full in joined or (script_name and script_name in joined and aid_folder_hint(aid, joined)):
                        pids, ram = results[aid]
                        pids.append(pid)
                        results[aid] = (pids, ram + mem_mb)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
    except Exception:
        pass
    return results


def aid_folder_hint(app_id: str, joined_cmd_lower: str) -> bool:
    """Disambiguate generic filenames like run_app.py or main.py using folder hints."""
    hints = {
        "kpm": "prismcore",
        "kitsu_data_tools": "data_kitsu_tools",
        "kitsu_feedback": "kitsu_feedback",
        "jkrender": "jkrender",
        "nuke_render_mgr": "nuke render manager",
        "automedia": "exr-converter",
        "autocollect": "autocollect",
        "autowrite": "autowrite",
    }
    hint = hints.get(app_id, "")
    return bool(hint and hint in joined_cmd_lower)


def kill_pids(pids: List[int]) -> int:
    """Terminate a list of PIDs gracefully then forcefully. Returns count killed."""
    if psutil is None:
        return 0
    killed = 0
    for pid in pids:
        try:
            proc = psutil.Process(pid)
            for child in proc.children(recursive=True):
                try:
                    child.terminate()
                except Exception:
                    pass
            proc.terminate()
            killed += 1
        except Exception:
            pass
    return killed


_last_gpu_poll = 0.0
_cached_gpu_pct: Optional[float] = None


def get_system_telemetry() -> Dict[str, Optional[float]]:
    """Sample CPU %, RAM %, and optional NVIDIA GPU %."""
    global _last_gpu_poll, _cached_gpu_pct
    cpu_pct = 0.0
    ram_pct = 0.0
    if psutil is not None:
        try:
            cpu_pct = float(psutil.cpu_percent(interval=None))
            ram_pct = float(psutil.virtual_memory().percent)
        except Exception:
            pass

    now = time.monotonic()
    if now - _last_gpu_poll >= 3.0:
        _last_gpu_poll = now
        _cached_gpu_pct = _poll_nvidia_gpu()

    return {
        "cpu_pct": round(cpu_pct, 1),
        "ram_pct": round(ram_pct, 1),
        "gpu_pct": _cached_gpu_pct,
    }


def _poll_nvidia_gpu() -> Optional[float]:
    nvsmi = shutil.which("nvidia-smi")
    if not nvsmi:
        return None
    try:
        kwargs: Dict[str, Any] = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.DEVNULL,
            "text": True,
            "timeout": 1.2,
        }
        if IS_WINDOWS:
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        out = subprocess.check_output(
            [nvsmi, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            **kwargs,
        ).strip()
        if out:
            val = float(out.splitlines()[0].strip())
            return round(val, 1)
    except Exception:
        pass
    return None


class GlobalHotkeyListener:
    """Cross-platform global hotkey listener (Win32 RegisterHotKey on Windows)."""

    def __init__(self, combo: str, callback: Callable[[], None]) -> None:
        self.combo = combo
        self.callback = callback
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._stop_event = threading.Event()
        self._hotkey_id = 0x4B44  # "KD"

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        self._stop_event.clear()
        if IS_WINDOWS:
            self._thread = threading.Thread(target=self._win32_loop, daemon=True, name="KitsuHotkey")
            self._thread.start()
            return True
        return False

    def stop(self) -> None:
        self._stop_event.set()
        if IS_WINDOWS and self._thread_id:
            try:
                import ctypes

                WM_QUIT = 0x0012
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self._thread_id = None

    def update_combo(self, new_combo: str) -> None:
        if new_combo == self.combo and self._thread and self._thread.is_alive():
            return
        self.stop()
        self.combo = new_combo
        self.start()

    @staticmethod
    def _parse_win32_combo(combo: str) -> Tuple[int, int]:
        MOD_ALT = 0x0001
        MOD_CONTROL = 0x0002
        MOD_SHIFT = 0x0004
        MOD_WIN = 0x0008
        MOD_NOREPEAT = 0x4000

        mods = MOD_NOREPEAT
        vk = 0x4B  # 'K'
        parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
        for part in parts:
            if part in ("ctrl", "control"):
                mods |= MOD_CONTROL
            elif part == "alt":
                mods |= MOD_ALT
            elif part == "shift":
                mods |= MOD_SHIFT
            elif part in ("win", "super", "meta", "cmd"):
                mods |= MOD_WIN
            elif len(part) == 1 and part.isalnum():
                vk = ord(part.upper())
            elif part == "space":
                vk = 0x20
            elif part.startswith("f") and part[1:].isdigit():
                fnum = int(part[1:])
                if 1 <= fnum <= 12:
                    vk = 0x6F + fnum
        return mods, vk

    def _win32_loop(self) -> None:
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            self._thread_id = kernel32.GetCurrentThreadId()

            mods, vk = self._parse_win32_combo(self.combo)
            if not user32.RegisterHotKey(None, self._hotkey_id, mods, vk):
                return

            WM_HOTKEY = 0x0312
            msg = wintypes.MSG()
            try:
                while not self._stop_event.is_set():
                    res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                    if res <= 0:
                        break
                    if msg.message == WM_HOTKEY and msg.wParam == self._hotkey_id:
                        try:
                            self.callback()
                        except Exception:
                            pass
            finally:
                user32.UnregisterHotKey(None, self._hotkey_id)
        except Exception:
            pass
