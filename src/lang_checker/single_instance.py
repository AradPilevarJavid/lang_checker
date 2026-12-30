# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from .errors import AlreadyRunningError


def default_runtime_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / "LangChecker"
        return Path.home() / "AppData" / "Local" / "LangChecker"
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime and Path(runtime).is_dir():
        return Path(runtime) / "lang-checker"
    return Path(tempfile.gettempdir()) / f"lang-checker-{getattr(os, 'getuid', lambda: 0)()}"


class SingleInstance:
    def __init__(
        self,
        *,
        lock_path: Path | None = None,
        name: str = "LangChecker",
    ) -> None:
        self.lock_path = lock_path or (default_runtime_dir() / "instance.lock")
        self.name = name
        self._handle: int | None = None
        self._file = None

    @property
    def acquired(self) -> bool:
        return self._handle is not None or self._file is not None

    def acquire(self) -> None:
        if self.acquired:
            return
        if os.name == "nt":
            self._acquire_windows()
        else:
            self._acquire_posix()

    def release(self) -> None:
        if os.name == "nt":
            if self._handle is not None:
                import ctypes

                ctypes.windll.kernel32.CloseHandle(self._handle)
                self._handle = None
            return
        if self._file is not None:
            try:
                import fcntl

                fcntl.flock(self._file.fileno(), fcntl.LOCK_UN)
            finally:
                self._file.close()
                self._file = None

    def _acquire_windows(self) -> None:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        user = os.environ.get("USERNAME") or os.environ.get("USER") or "user"
        handle = kernel32.CreateMutexW(None, False, f"Local\\{self.name}-{user}")
        error = ctypes.get_last_error()
        if not handle:
            raise OSError(error, "Could not create the Lang Checker instance mutex")
        if error == 183:
            kernel32.CloseHandle(handle)
            raise AlreadyRunningError("Lang Checker is already running in this session.")
        self._handle = handle

    def _acquire_posix(self) -> None:
        import fcntl

        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.lock_path.open("a+", encoding="utf-8")
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            handle.close()
            raise AlreadyRunningError("Lang Checker is already running.") from exc
        handle.seek(0)
        handle.truncate()
        handle.write(str(os.getpid()))
        handle.flush()
        self._file = handle

    def __enter__(self) -> SingleInstance:
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.release()


def default_launch_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    main = Path(__file__).resolve().parents[1] / "main.py"
    return [sys.executable, str(main)]
