# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from .single_instance import default_launch_command


class StartupManager:
    def __init__(
        self,
        *,
        command: Sequence[str] | None = None,
        platform_name: str | None = None,
        environ: dict[str, str] | None = None,
        home: Path | None = None,
    ) -> None:
        self.command = list(command) if command is not None else default_launch_command()
        self.platform_name = platform_name or sys.platform
        self.environ = dict(os.environ if environ is None else environ)
        self.home = home or Path.home()

    @property
    def linux_path(self) -> Path:
        config_home = self.environ.get("XDG_CONFIG_HOME")
        base = Path(config_home) if config_home else self.home / ".config"
        return base / "autostart" / "lang-checker.desktop"

    @property
    def macos_path(self) -> Path:
        return (
            self.home
            / "Library"
            / "LaunchAgents"
            / "com.langchecker.agent.plist"
        )

    def is_enabled(self) -> bool:
        if self.platform_name == "win32":
            return self._windows_is_enabled()
        if self.platform_name == "darwin":
            if not self.macos_path.is_file():
                return False
            try:
                data = plistlib.loads(self.macos_path.read_bytes())
            except (OSError, plistlib.InvalidFileException):
                return False
            return data.get("ProgramArguments") == self.command and bool(
                data.get("RunAtLoad")
            )
        path = self.linux_path
        if not path.is_file():
            return False
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return False
        return "Hidden=true" not in text

    def enable(self) -> Path | str:
        if self.platform_name == "win32":
            return self._windows_enable()
        if self.platform_name == "darwin":
            path = self.macos_path
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "Label": "com.langchecker.agent",
                "ProgramArguments": self.command,
                "RunAtLoad": True,
                "KeepAlive": False,
            }
            path.write_bytes(plistlib.dumps(payload))
            return path
        path = self.linux_path
        path.parent.mkdir(parents=True, exist_ok=True)
        exec_line = " ".join(_desktop_quote(part) for part in self.command)
        path.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Lang Checker\n"
            "Comment=Correct Persian words typed with the English keyboard layout\n"
            f"Exec={exec_line}\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
        )
        return path

    def disable(self) -> None:
        if self.platform_name == "win32":
            self._windows_disable()
            return
        path = self.macos_path if self.platform_name == "darwin" else self.linux_path
        path.unlink(missing_ok=True)

    def _windows_command(self) -> str:
        return subprocess.list2cmdline(self.command)

    def _windows_is_enabled(self) -> bool:
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_QUERY_VALUE,
            ) as key:
                value, _ = winreg.QueryValueEx(key, "LangChecker")
        except FileNotFoundError:
            return False
        return value == self._windows_command()

    def _windows_enable(self) -> str:
        import winreg

        value = self._windows_command()
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, "LangChecker", 0, winreg.REG_SZ, value)
        return value

    def _windows_disable(self) -> None:
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.DeleteValue(key, "LangChecker")
        except FileNotFoundError:
            pass


def _desktop_quote(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("`", "\\`")
        .replace("$", "\\$")
    )
    if any(character in value for character in ' \t\n"\'\\><~|&;$*?#()`'):
        return f'"{escaped}"'
    return escaped
