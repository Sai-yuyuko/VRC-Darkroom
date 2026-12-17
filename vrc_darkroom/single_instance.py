"""Single-instance guard with loopback activation for VRC-Darkroom."""

from __future__ import annotations

import ctypes
import os
import socket
import threading
from pathlib import Path
from typing import Callable, Optional

from .paths import get_app_config_path

ERROR_ALREADY_EXISTS = 183
DEFAULT_MUTEX_NAME = "Local\\VRC-Darkroom-SingleInstance"


class SingleInstanceGuard:
    """Ensures only one GUI instance runs and wakes the existing window."""

    def __init__(
        self,
        mutex_name: str = DEFAULT_MUTEX_NAME,
        port_file: Optional[Path] = None,
    ) -> None:
        self._mutex_name = mutex_name
        self._port_file = port_file or (
            get_app_config_path().parent / ".instance_port"
        )
        self._handle: Optional[int] = None
        self._kernel32 = (
            ctypes.WinDLL("kernel32", use_last_error=True)
            if os.name == "nt"
            else None
        )
        self._server_sock: Optional[socket.socket] = None
        self._listener_thread: Optional[threading.Thread] = None
        self._listening = False

    def acquire(self) -> bool:
        """Acquire the named OS mutex. Returns False if another instance holds it."""
        if self._kernel32 is None:
            return True

        handle = self._kernel32.CreateMutexW(None, False, self._mutex_name)
        err = ctypes.get_last_error()
        if not handle:
            return False
        if err == ERROR_ALREADY_EXISTS:
            self._kernel32.CloseHandle(handle)
            return False
        self._handle = int(handle)
        return True

    def start_listener(self, on_activate: Callable[[], None]) -> None:
        """Listen on loopback TCP for wakeup signals from secondary launches."""
        if self._listening:
            return

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(5)
        sock.settimeout(0.5)
        port = sock.getsockname()[1]

        self._port_file.parent.mkdir(parents=True, exist_ok=True)
        self._port_file.write_text(str(port), encoding="utf-8")

        self._server_sock = sock
        self._listening = True

        def _accept_loop() -> None:
            while self._listening and self._server_sock is not None:
                try:
                    conn, _ = self._server_sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                with conn:
                    try:
                        data = conn.recv(64)
                        if b"SHOW" in data:
                            on_activate()
                    except Exception:
                        pass

        self._listener_thread = threading.Thread(
            target=_accept_loop, daemon=True
        )
        self._listener_thread.start()

    def notify_existing(self) -> bool:
        """Ask the already-running instance to show and restore its window."""
        if not self._port_file.is_file():
            return False
        try:
            port = int(self._port_file.read_text(encoding="utf-8").strip())
            with socket.create_connection(("127.0.0.1", port), timeout=1.0) as conn:
                conn.sendall(b"SHOW\n")
            return True
        except Exception:
            return False

    def release(self) -> None:
        """Stop the loopback listener and release the OS mutex."""
        self._listening = False
        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None
        if self._listener_thread is not None:
            self._listener_thread.join(timeout=1.5)
            self._listener_thread = None
        try:
            if self._port_file.exists():
                self._port_file.unlink()
        except OSError:
            pass
        if self._handle is not None and self._kernel32 is not None:
            try:
                self._kernel32.CloseHandle(ctypes.c_void_p(self._handle))
            except Exception:
                pass
            self._handle = None
