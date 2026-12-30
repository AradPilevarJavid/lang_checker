# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import ctypes.util
import os
import platform as platform_module
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable, Mapping

from .config import AppConfig


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    required: bool
    detail: str
    hint: str | None = None


@dataclass(frozen=True)
class EnvironmentReport:
    platform: str
    session_type: str
    backend: str
    checks: tuple[Check, ...]

    @property
    def supported(self) -> bool:
        return all(check.ok for check in self.checks if check.required)

    def format(self) -> str:
        lines = [
            f"Lang Checker environment check",
            f"Platform: {self.platform}",
            f"Session: {self.session_type}",
            f"Automatic backend: {self.backend}",
            "",
        ]
        for check in self.checks:
            marker = "OK" if check.ok else ("FAIL" if check.required else "WARN")
            lines.append(f"[{marker}] {check.name}: {check.detail}")
            if not check.ok and check.hint:
                lines.append(f"       {check.hint}")
        lines.append("")
        lines.append(
            "Automatic correction looks supported."
            if self.supported
            else "Automatic correction is not ready; manual CLI correction remains available."
        )
        return "\n".join(lines)


def detect_linux_session(environ: Mapping[str, str]) -> str:
    session = environ.get("XDG_SESSION_TYPE", "").lower()
    if session == "wayland" or environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if session == "x11" or environ.get("DISPLAY"):
        return "x11"
    return session or "unknown"


def parse_xkb_layouts(output: str) -> list[tuple[str, str]]:
    layout = ""
    variant = ""
    for line in output.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        if key == "layout":
            layout = value.strip()
        elif key == "variant":
            variant = value.strip()
    layouts = [item.strip() for item in layout.split(",")] if layout else []
    variants = [item.strip() for item in variant.split(",")] if variant else []
    result: list[tuple[str, str]] = []
    for index, item in enumerate(layouts):
        if not item:
            continue
        result.append((item, variants[index] if index < len(variants) else ""))
    return result


def list_xkb_layouts(environ: Mapping[str, str]) -> list[tuple[str, str]] | None:
    if not environ.get("DISPLAY") or not shutil.which("setxkbmap"):
        return None
    try:
        result = subprocess.run(
            ["setxkbmap", "-query"],
            check=False,
            capture_output=True,
            text=True,
            timeout=2,
            env=dict(environ),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return parse_xkb_layouts(result.stdout)


def _linux_checks(
    config: AppConfig,
    environ: Mapping[str, str],
    *,
    library_probe: Callable[[str], str | None],
    layout_probe: Callable[[Mapping[str, str]], list[tuple[str, str]] | None],
) -> tuple[str, tuple[Check, ...]]:
    session = detect_linux_session(environ)
    desktop = (
        environ.get("XDG_CURRENT_DESKTOP")
        or environ.get("XDG_SESSION_DESKTOP")
        or "unknown"
    )
    checks: list[Check] = [
        Check(
            "Desktop session",
            True,
            False,
            f"{desktop} ({session})",
        )
    ]
    if session == "wayland":
        checks.append(
            Check(
                "Global input capture",
                False,
                True,
                "Wayland does not provide a portable unprivileged global keyboard API.",
                "Use an X11 session for automatic correction, or use --check/--stdin and "
                "the programmatic manual API. Compositor-specific daemons are not used.",
            )
        )
        return session, tuple(checks)
    if session != "x11" or not environ.get("DISPLAY"):
        checks.append(
            Check(
                "Display server",
                False,
                True,
                "No X11 DISPLAY was found.",
                "Start an X11 desktop session and ensure DISPLAY is set.",
            )
        )
        return session, tuple(checks)

    missing = [
        library
        for library in ("X11", "Xtst")
        if library_probe(library) is None
    ]
    checks.append(
        Check(
            "X11 libraries",
            not missing,
            True,
            "libX11 and libXtst are available"
            if not missing
            else f"Missing shared libraries: {', '.join(missing)}",
            None
            if not missing
            else "Install libX11 and libXtst (for example libx11-6 and libxtst6 on Debian/Ubuntu).",
        )
    )
    layouts = layout_probe(environ)
    if layouts is None:
        checks.append(
            Check(
                "Keyboard layouts",
                False,
                False,
                "Could not query XKB layouts with setxkbmap.",
                "Install x11-xkb-utils or verify layouts manually: an English and a "
                "Persian layout (ir/fa) are required.",
            )
        )
    else:
        names = [name for name, _ in layouts]
        english = any(name in {"us", "gb", "au", "ca", "nz", "ie"} for name in names)
        persian = any(name in {"ir", "fa"} for name in names)
        details = ", ".join(
            f"{name}{'(' + variant + ')' if variant else ''}" for name, variant in layouts
        ) or "none"
        checks.append(
            Check(
                "English keyboard layout",
                english,
                True,
                details,
                None
                if english
                else "Add an English layout (for example us) in the X11 keyboard settings.",
            )
        )
        checks.append(
            Check(
                "Persian keyboard layout",
                persian,
                True,
                details,
                None
                if persian
                else "Add an Iranian Persian layout (ir or fa) and verify its key mapping "
                "matches the standard Persian mapping.",
            )
        )
    checks.append(
        Check(
            "Accessibility permissions",
            True,
            False,
            "X11 input injection uses XTEST and requires the same user session; no extra grant.",
            None,
        )
    )
    return session, tuple(checks)


def _windows_checks(config: AppConfig) -> tuple[str, tuple[Check, ...]]:
    from . import windows as windows_module

    checks: list[Check] = []
    try:
        layouts = windows_module.list_keyboard_layouts()
    except Exception as exc:
        checks.append(
            Check(
                "Keyboard layouts",
                False,
                True,
                f"Could not enumerate keyboard layouts: {exc}",
                "Open Windows Settings > Time & language > Language & region and install "
                "English and Persian (Standard) keyboard layouts.",
            )
        )
    else:
        language_ids = {language_id for language_id, _ in layouts}
        english = any((language_id & 0x03FF) == 0x09 for language_id in language_ids)
        persian = any((language_id & 0x03FF) == 0x29 for language_id in language_ids)
        details = ", ".join(name for _, name in layouts) or "none"
        checks.append(
            Check(
                "English keyboard layout",
                english,
                True,
                details,
                None
                if english
                else "Install an English keyboard layout in Windows settings.",
            )
        )
        checks.append(
            Check(
                "Persian layout",
                persian,
                True,
                details,
                None
                if persian
                else "Install Persian (Standard), not only the older Persian layout.",
            )
        )
    checks.append(
        Check(
            "Input permissions",
            True,
            False,
            "No extra grant; run at the same integrity level as the target application.",
            "Elevated windows reject non-elevated input injection because of Windows UIPI.",
        )
    )
    return "win32", tuple(checks)


def _macos_checks(config: AppConfig) -> tuple[str, tuple[Check, ...]]:
    from . import macos as macos_module

    checks: list[Check] = []
    trusted = macos_module.is_accessibility_trusted(prompt=False)
    checks.append(
        Check(
            "Accessibility permission",
            trusted,
            True,
            "Granted" if trusted else "Not granted",
            None
            if trusted
            else "Open System Settings > Privacy & Security > Accessibility and enable "
            "Lang Checker (or its terminal while running from source), then restart it.",
        )
    )
    try:
        sources = macos_module.list_input_source_ids()
    except Exception as exc:
        sources = []
        detail = f"Could not enumerate input sources: {exc}"
    else:
        detail = ", ".join(sources) or "none"
    english = any(macos_module.is_english_input_source_id(item) for item in sources)
    configured = config.macos.persian_input_source_id
    persian = (
        configured in sources
        if configured
        else any(macos_module.is_persian_input_source_id(item) for item in sources)
    )
    checks.append(
        Check(
            "English input source",
            english,
            True,
            detail,
            None
            if english
            else "Add an English input source in System Settings > Keyboard.",
        )
    )
    checks.append(
        Check(
            "Persian input source",
            persian,
            True,
            detail,
            None
            if persian
            else "Add a Persian input source or set macos.persian_input_source_id in config.json.",
        )
    )
    return "macos", tuple(checks)


def diagnose(
    config: AppConfig | None = None,
    *,
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
    library_probe: Callable[[str], str | None] | None = None,
    layout_probe: Callable[[Mapping[str, str]], list[tuple[str, str]] | None] | None = None,
) -> EnvironmentReport:
    settings = config or AppConfig()
    system_name = system or sys.platform
    environment = os.environ if environ is None else environ
    if system_name == "win32":
        platform_name, checks = _windows_checks(settings)
        backend = "windows"
    elif system_name == "darwin":
        platform_name, checks = _macos_checks(settings)
        backend = "macos"
    else:
        platform_name = system_name or platform_module.system().lower()
        session, checks = _linux_checks(
            settings,
            environment,
            library_probe=library_probe or ctypes.util.find_library,
            layout_probe=layout_probe or list_xkb_layouts,
        )
        backend = "x11" if session == "x11" else "none"
        return EnvironmentReport(
            platform=platform_name,
            session_type=session,
            backend=backend,
            checks=checks,
        )
    return EnvironmentReport(
        platform=platform_name,
        session_type="desktop",
        backend=backend,
        checks=checks,
    )
