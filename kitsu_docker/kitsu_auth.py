"""Centralized Kitsu SSO Authentication & DPAPI Credential Persistence for KITSU DOCKER."""

from __future__ import annotations

import base64
import http.client
import json
import os
import ssl
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from kitsu_docker.config import CONFIG_DIR


SESSION_FILE = CONFIG_DIR / "kitsu_session.json"


def normalize_api_url(url: str) -> str:
    """Normalize a Kitsu server URL to its ``.../api`` base URL."""
    cleaned = (url or "").strip().rstrip("/\\")
    if not cleaned:
        return ""
    if not cleaned.startswith(("http://", "https://")):
        cleaned = "https://" + cleaned
    if not cleaned.endswith("/api"):
        cleaned = cleaned + "/api"
    return cleaned


def _dpapi_protect(plaintext: str) -> str:
    """Encrypt a secret string using Windows DPAPI (CurrentUser), returning base64."""
    if not plaintext:
        return ""
    raw = plaintext.encode("utf-8")
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            class DATA_BLOB(ctypes.Structure):
                _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

            in_buf = (ctypes.c_byte * len(raw)).from_buffer_copy(raw)
            in_blob = DATA_BLOB(len(raw), in_buf)
            out_blob = DATA_BLOB()
            if ctypes.windll.crypt32.CryptProtectData(
                ctypes.byref(in_blob), "KITSU_DOCKER", None, None, None, 0x01, ctypes.byref(out_blob)
            ):
                try:
                    enc = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                    return "dpapi:" + base64.b64encode(enc).decode("ascii")
                finally:
                    ctypes.windll.kernel32.LocalFree(out_blob.pbData)
        except Exception:
            pass
    return "b64:" + base64.b64encode(raw).decode("ascii")


def _dpapi_unprotect(encoded: str) -> str:
    """Decrypt a secret string protected by _dpapi_protect."""
    if not encoded:
        return ""
    if encoded.startswith("dpapi:") and sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            class DATA_BLOB(ctypes.Structure):
                _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

            raw = base64.b64decode(encoded[6:])
            in_buf = (ctypes.c_byte * len(raw)).from_buffer_copy(raw)
            in_blob = DATA_BLOB(len(raw), in_buf)
            out_blob = DATA_BLOB()
            if ctypes.windll.crypt32.CryptUnprotectData(
                ctypes.byref(in_blob), None, None, None, None, 0x01, ctypes.byref(out_blob)
            ):
                try:
                    dec = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                    return dec.decode("utf-8")
                finally:
                    ctypes.windll.kernel32.LocalFree(out_blob.pbData)
        except Exception:
            return ""
    if encoded.startswith("b64:"):
        try:
            return base64.b64decode(encoded[4:]).decode("utf-8")
        except Exception:
            return ""
    return ""


class KitsuAuthError(Exception):
    """Raised when Kitsu login or token verification fails."""


class KitsuAuthManager:
    """Manages persistent Kitsu SSO session, DPAPI auto-relogin, and active project state."""

    def __init__(self, session_file: Optional[Path] = None) -> None:
        self.session_file = session_file or SESSION_FILE
        self._lock = threading.RLock()
        self.url: str = ""
        self.verify_ssl: bool = True
        self.auth_mode: str = "password"  # "password" | "token"
        self.email: str = ""
        self._encrypted_password: str = ""
        self._encrypted_api_token: str = ""
        self.access_token: str = ""
        self.refresh_token: str = ""
        self.user: Dict[str, Any] = {}
        self.active_project_id: str = ""
        self.active_project_name: str = ""
        self.last_login_ts: float = 0.0
        self.load()

    @property
    def api_url(self) -> str:
        return normalize_api_url(self.url)

    @property
    def is_authenticated(self) -> bool:
        with self._lock:
            return bool(self.api_url and self.access_token)

    def load(self) -> None:
        with self._lock:
            if not self.session_file.is_file():
                return
            try:
                data = json.loads(self.session_file.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    return
                self.url = str(data.get("url") or "")
                self.verify_ssl = bool(data.get("verify_ssl", True))
                self.auth_mode = str(data.get("auth_mode") or "password")
                self.email = str(data.get("email") or "")
                self._encrypted_password = str(data.get("encrypted_password") or "")
                self._encrypted_api_token = str(data.get("encrypted_api_token") or "")
                self.access_token = str(data.get("access_token") or "")
                self.refresh_token = str(data.get("refresh_token") or "")
                self.user = data.get("user") if isinstance(data.get("user"), dict) else {}
                self.active_project_id = str(data.get("active_project_id") or "")
                self.active_project_name = str(data.get("active_project_name") or "")
                self.last_login_ts = float(data.get("last_login_ts") or 0.0)
            except Exception:
                pass

    def save(self) -> None:
        with self._lock:
            self.session_file.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "url": self.url,
                "verify_ssl": self.verify_ssl,
                "auth_mode": self.auth_mode,
                "email": self.email,
                "encrypted_password": self._encrypted_password,
                "encrypted_api_token": self._encrypted_api_token,
                "access_token": self.access_token,
                "refresh_token": self.refresh_token,
                "user": self.user,
                "active_project_id": self.active_project_id,
                "active_project_name": self.active_project_name,
                "last_login_ts": self.last_login_ts,
            }
            raw = json.dumps(payload, indent=2, ensure_ascii=False)
            fd, tmp_name = tempfile.mkstemp(prefix=".kitsu_sess_", suffix=".tmp", dir=str(self.session_file.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(raw)
                os.replace(tmp_name, self.session_file)
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise

    def set_active_project(self, project_id: str, project_name: str = "") -> None:
        with self._lock:
            self.active_project_id = str(project_id or "")
            self.active_project_name = str(project_name or "")
            self.save()

    def get_session_snapshot(self, gateway_base_url: str = "") -> Dict[str, Any]:
        """Return public SSO metadata for local plugins."""
        with self._lock:
            gw = gateway_base_url.rstrip("/")
            return {
                "authenticated": bool(self.api_url and self.access_token),
                "url": self.url,
                "api_url": self.api_url,
                "gateway_api_url": f"{gw}/kitsu/api" if gw else "",
                "verify_ssl": self.verify_ssl,
                "access_token": self.access_token,
                "refresh_token": self.refresh_token,
                "user": dict(self.user),
                "active_project_id": self.active_project_id,
                "active_project_name": self.active_project_name,
            }

    def _http_json(
        self,
        method: str,
        api_url: str,
        rel_path: str,
        payload: Optional[Dict[str, Any]] = None,
        token: str = "",
        verify_ssl: bool = True,
        timeout: float = 12.0,
    ) -> Tuple[int, Any]:
        full = f"{api_url.rstrip('/')}/{rel_path.lstrip('/')}"
        parsed = urllib.parse.urlparse(full)
        scheme = parsed.scheme.lower()
        host = parsed.hostname or ""
        port = parsed.port or (443 if scheme == "https" else 80)
        req_path = parsed.path or "/"
        if parsed.query:
            req_path += "?" + parsed.query

        ctx = None
        if scheme == "https" and not verify_ssl:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE

        conn: http.client.HTTPConnection
        if scheme == "https":
            conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=timeout)

        headers = {"Accept": "application/json", "User-Agent": "KitsuDockerSSO/1.20"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        try:
            conn.request(method, req_path, body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                data = json.loads(raw) if raw.strip() else {}
            except ValueError:
                data = {"message": raw}
            return resp.status, data
        finally:
            conn.close()

    def login(
        self,
        url: str,
        email: str,
        password: str,
        totp: str = "",
        verify_ssl: bool = True,
        remember_password: bool = True,
    ) -> Dict[str, Any]:
        api = normalize_api_url(url)
        if not api:
            raise KitsuAuthError("Kitsu URL cannot be empty.")
        payload: Dict[str, Any] = {"email": email.strip(), "password": password}
        if totp and totp.strip():
            payload["totp"] = totp.strip()
        try:
            status, data = self._http_json("POST", api, "auth/login", payload=payload, verify_ssl=verify_ssl)
        except Exception as exc:
            raise KitsuAuthError(f"Could not connect to Kitsu: {exc}") from exc

        if status in (401, 403) or (isinstance(data, dict) and data.get("login") is False):
            msg = data.get("message") if isinstance(data, dict) else ""
            raise KitsuAuthError(msg or "Invalid Kitsu email, password, or TOTP.")
        if not (200 <= status < 300) or not isinstance(data, dict) or not data.get("access_token"):
            msg = data.get("message") if isinstance(data, dict) else ""
            raise KitsuAuthError(msg or f"Login failed (HTTP {status}).")

        user_obj = data.get("user") if isinstance(data.get("user"), dict) else {}
        if not user_obj:
            try:
                st_u, u_data = self._http_json(
                    "GET", api, "auth/authenticated", token=str(data["access_token"]), verify_ssl=verify_ssl
                )
                if 200 <= st_u < 300 and isinstance(u_data, dict):
                    user_obj = u_data.get("user") if isinstance(u_data.get("user"), dict) else {}
            except Exception:
                pass

        with self._lock:
            self.url = url.strip()
            self.verify_ssl = verify_ssl
            self.auth_mode = "password"
            self.email = email.strip()
            self._encrypted_password = _dpapi_protect(password) if remember_password else ""
            self._encrypted_api_token = ""
            self.access_token = str(data["access_token"])
            self.refresh_token = str(data.get("refresh_token") or "")
            self.user = user_obj
            self.last_login_ts = time.time()
            self.save()
        return self.get_session_snapshot()

    def login_with_token(self, url: str, api_token: str, verify_ssl: bool = True) -> Dict[str, Any]:
        api = normalize_api_url(url)
        tok = api_token.strip()
        if not api or not tok:
            raise KitsuAuthError("Kitsu URL and API token are required.")
        try:
            status, data = self._http_json("GET", api, "auth/authenticated", token=tok, verify_ssl=verify_ssl)
        except Exception as exc:
            raise KitsuAuthError(f"Could not connect to Kitsu: {exc}") from exc

        if not (200 <= status < 300) or not isinstance(data, dict) or not data.get("authenticated"):
            raise KitsuAuthError("API token is invalid or expired.")

        user_obj = data.get("user") if isinstance(data.get("user"), dict) else {}
        with self._lock:
            self.url = url.strip()
            self.verify_ssl = verify_ssl
            self.auth_mode = "token"
            self._encrypted_api_token = _dpapi_protect(tok)
            self._encrypted_password = ""
            self.access_token = tok
            self.refresh_token = ""
            self.user = user_obj
            self.last_login_ts = time.time()
            self.save()
        return self.get_session_snapshot()

    def refresh_or_relogin(self) -> bool:
        """Refresh access_token using refresh_token, or silently re-login with DPAPI-saved password."""
        with self._lock:
            api = self.api_url
            if not api:
                return False
            rt = self.refresh_token
            verify_ssl = self.verify_ssl
            email = self.email
            enc_pw = self._encrypted_password

        if rt:
            try:
                status, data = self._http_json(
                    "GET", api, "auth/refresh-token", token=rt, verify_ssl=verify_ssl
                )
                if 200 <= status < 300 and isinstance(data, dict) and data.get("access_token"):
                    with self._lock:
                        self.access_token = str(data["access_token"])
                        self.last_login_ts = time.time()
                        self.save()
                    return True
            except Exception:
                pass

        if email and enc_pw:
            pw = _dpapi_unprotect(enc_pw)
            if pw:
                try:
                    self.login(self.url, email, pw, verify_ssl=verify_ssl, remember_password=True)
                    return True
                except Exception:
                    pass
        return False

    def verify_or_restore(self) -> bool:
        """Check if current access_token is valid; if expired, refresh or DPAPI-relogin."""
        with self._lock:
            api = self.api_url
            tok = self.access_token
            verify_ssl = self.verify_ssl
        if not api:
            return False
        if tok:
            try:
                status, data = self._http_json(
                    "GET", api, "auth/authenticated", token=tok, verify_ssl=verify_ssl
                )
                if 200 <= status < 300 and isinstance(data, dict) and data.get("authenticated"):
                    user_obj = data.get("user") if isinstance(data.get("user"), dict) else None
                    if user_obj:
                        with self._lock:
                            self.user = user_obj
                            self.save()
                    return True
            except Exception:
                pass
        return self.refresh_or_relogin()

    def logout(self) -> None:
        """Clear saved tokens & DPAPI credentials and notify Kitsu server best-effort."""
        with self._lock:
            api = self.api_url
            tok = self.access_token
            verify_ssl = self.verify_ssl
            self.access_token = ""
            self.refresh_token = ""
            self._encrypted_password = ""
            self._encrypted_api_token = ""
            self.user = {}
            self.last_login_ts = 0.0
            self.save()
        if api and tok:
            try:
                self._http_json("GET", api, "auth/logout", token=tok, verify_ssl=verify_ssl, timeout=4.0)
            except Exception:
                pass
