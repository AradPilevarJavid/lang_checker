# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Mapping

from .backend import BackendCallbacks, BackendCapabilities, BackendState, BackendStatus, CorrectionBackend
from .config import AppConfig
from .detector import WrongLayoutDetector
from .diagnostics import detect_linux_session
from .errors import BackendUnavailableError

BACKEND_NAMES = ("auto", "windows", "x11", "macos", "none")


@dataclass(frozen=True)
class BackendChoice:
    name: str
    description: str
    available: bool
    reason: str | None = None


def backend_choices(
    *,
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> tuple[BackendChoice, ...]:
    system_name = system or sys.platform
    environment = os.environ if environ is None else environ
    if system_name == "win32":
        return (BackendChoice("windows", "Windows low-level keyboard hook", True),)
    if system_name == "darwin":
        return (BackendChoice("macos", "macOS Quartz event tap", True),)
    session = detect_linux_session(environment)
    if session == "x11":
        if not environment.get("DISPLAY"):
            return (
                BackendChoice(
                    "x11",
                    "X11 XRecord capture and XTEST injection",
                    False,
                    "X11 session has no DISPLAY",
                ),
            )
        return (BackendChoice("x11", "X11 XRecord capture and XTEST injection", True),)
    if session == "wayland":
        return (
            BackendChoice(
                "x11",
                "X11 XRecord capture and XTEST injection",
                False,
                "Wayland compositor session; no portable unprivileged global capture API",
            ),
        )
    return (
        BackendChoice(
            "x11",
            "X11 XRecord capture and XTEST injection",
            False,
            "No X11 display server detected",
        ),
    )


def resolve_backend_name(
    requested: str = "auto",
    *,
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    if requested not in BACKEND_NAMES:
        raise ValueError(f"Unknown backend {requested!r}; choose from {', '.join(BACKEND_NAMES)}")
    system_name = system or sys.platform
    environment = os.environ if environ is None else environ
    if requested == "none":
        return "none"
    if requested == "auto":
        if system_name == "win32":
            return "windows"
        if system_name == "darwin":
            return "macos"
        choices = backend_choices(system=system_name, environ=environment)
        choice = choices[0]
        if not choice.available:
            raise BackendUnavailableError(
                f"Automatic correction is unavailable: {choice.reason}. "
                "Use --check or --stdin for manual correction, or run --doctor for details."
            )
        return choice.name
    if requested == "windows" and system_name != "win32":
        raise BackendUnavailableError("The windows backend requires Windows.")
    if requested == "macos" and system_name != "darwin":
        raise BackendUnavailableError("The macos backend requires macOS.")
    if requested == "x11":
        if system_name in ("win32", "darwin"):
            raise BackendUnavailableError("The x11 backend requires Linux or another X11 system.")
        session = detect_linux_session(environment)
        if session == "wayland":
            raise BackendUnavailableError(
                "The x11 backend is unavailable in a Wayland session. "
                "Use an X11 session or --check/--stdin."
            )
        if session != "x11" or not environment.get("DISPLAY"):
            raise BackendUnavailableError(
                "The x11 backend requires DISPLAY and an X11 display server. "
                "Run --doctor for environment details."
            )
    return requested


def create_backend(
    config: AppConfig,
    detector: WrongLayoutDetector,
    *,
    name: str = "auto",
    callbacks: BackendCallbacks | None = None,
    system: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> CorrectionBackend | None:
    selected = resolve_backend_name(name, system=system, environ=environ)
    if selected == "none":
        return None
    if selected == "windows":
        from .windows import WindowsKeyboardCorrector

        return WindowsKeyboardCorrector(detector, config.windows, callbacks)
    if selected == "x11":
        from .linux_x11 import LinuxX11KeyboardCorrector

        return LinuxX11KeyboardCorrector(detector, config.linux, callbacks)
    if selected == "macos":
        from .macos import MacOSKeyboardCorrector

        return MacOSKeyboardCorrector(detector, config.macos, callbacks)
    raise BackendUnavailableError("Automatic correction backend is disabled.")


__all__ = [
    "BACKEND_NAMES",
    "BackendCapabilities",
    "BackendChoice",
    "BackendState",
    "BackendStatus",
    "CorrectionBackend",
    "backend_choices",
    "create_backend",
    "resolve_backend_name",
]
