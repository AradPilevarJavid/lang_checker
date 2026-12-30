# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlparse


def _number(value: object, name: str, *, minimum: float = 0.0) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value) or value < minimum:
        raise ValueError(f"{name} must be finite and at least {minimum}")


def _words(value: object, name: str) -> None:
    if not isinstance(value, tuple) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{name} must be a list of strings")


@dataclass(frozen=True)
class DetectionConfig:
    minimum_length: int = 3
    maximum_length: int = 32
    maximum_english_zipf: float = 2.2
    minimum_persian_zipf: float = 3.0
    minimum_score_margin: float = 0.8
    always_correct: tuple[str, ...] = ()
    never_correct: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("minimum_length", "maximum_length"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.maximum_length < self.minimum_length:
            raise ValueError("maximum_length must be at least minimum_length")
        for name in ("maximum_english_zipf", "minimum_persian_zipf", "minimum_score_margin"):
            _number(getattr(self, name), name)
        _words(self.always_correct, "always_correct")
        _words(self.never_correct, "never_correct")


def _validate_keyboard(
    switch_hotkey: object,
    boundary_keys: object,
    require_english_layout: object,
) -> None:
    if not isinstance(switch_hotkey, str):
        raise ValueError("switch_hotkey must be a string")
    keys = switch_hotkey.lower().split("+")
    if len(keys) < 2 or len(set(keys)) != len(keys) or any(
        key not in {"alt", "shift", "ctrl", "win", "space"} for key in keys
    ):
        raise ValueError("switch_hotkey must contain distinct supported keys")
    _words(boundary_keys, "boundary_keys")
    if not boundary_keys or any(
        key not in {"space", "tab", "enter"} for key in boundary_keys
    ):
        raise ValueError("boundary_keys must use space, tab, or enter")
    if type(require_english_layout) is not bool:
        raise ValueError("require_english_layout must be a boolean")


@dataclass(frozen=True)
class WindowsConfig:
    switch_hotkey: str = "alt+shift"
    boundary_keys: tuple[str, ...] = ("space", "tab", "enter")
    require_english_layout: bool = True

    def __post_init__(self) -> None:
        _validate_keyboard(
            self.switch_hotkey,
            self.boundary_keys,
            self.require_english_layout,
        )


@dataclass(frozen=True)
class LinuxConfig:
    switch_hotkey: str = "alt+shift"
    boundary_keys: tuple[str, ...] = ("space", "tab", "enter")
    require_english_layout: bool = True

    def __post_init__(self) -> None:
        _validate_keyboard(
            self.switch_hotkey,
            self.boundary_keys,
            self.require_english_layout,
        )


@dataclass(frozen=True)
class MacOSConfig:
    boundary_keys: tuple[str, ...] = ("space", "tab", "enter")
    require_english_layout: bool = True
    persian_input_source_id: str | None = None

    def __post_init__(self) -> None:
        _words(self.boundary_keys, "boundary_keys")
        if not self.boundary_keys or any(
            key not in {"space", "tab", "enter"} for key in self.boundary_keys
        ):
            raise ValueError("boundary_keys must use space, tab, or enter")
        if type(self.require_english_layout) is not bool:
            raise ValueError("require_english_layout must be a boolean")
        if self.persian_input_source_id is not None and (
            not isinstance(self.persian_input_source_id, str)
            or not self.persian_input_source_id.strip()
        ):
            raise ValueError("persian_input_source_id must be a non-empty string or null")


@dataclass(frozen=True)
class UpdateConfig:
    enabled: bool = True
    manifest_url: str = (
        "https://github.com/AradPilevarJavid/lang_checker/"
        "releases/latest/download/update.json"
    )
    check_interval_hours: float = 24.0
    # Retained only so older config files continue to load. Release trust
    # anchors are embedded in the executable and these values are ignored.
    expected_publisher_subject: str | None = None
    allowed_publisher_thumbprints: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.enabled) is not bool:
            raise ValueError("updates.enabled must be a boolean")
        if not isinstance(self.manifest_url, str):
            raise ValueError("updates.manifest_url must be a string")
        if self.manifest_url:
            parsed = urlparse(self.manifest_url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("updates.manifest_url must use HTTPS without credentials")
        _number(self.check_interval_hours, "updates.check_interval_hours", minimum=1.0)
        if self.expected_publisher_subject is not None and not isinstance(
            self.expected_publisher_subject, str
        ):
            raise ValueError("expected_publisher_subject must be a string")
        _words(self.allowed_publisher_thumbprints, "allowed_publisher_thumbprints")


@dataclass(frozen=True)
class AppConfig:
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    windows: WindowsConfig = field(default_factory=WindowsConfig)
    linux: LinuxConfig = field(default_factory=LinuxConfig)
    macos: MacOSConfig = field(default_factory=MacOSConfig)
    updates: UpdateConfig = field(default_factory=UpdateConfig)


T = TypeVar("T")


def _construct(cls: type[T], values: dict[str, Any]) -> T:
    if not isinstance(values, dict):
        raise ValueError(f"{cls.__name__} section must be a JSON object")
    allowed = {item.name for item in fields(cls)}
    unknown = set(values) - allowed
    if unknown:
        names = ", ".join(sorted(unknown))
        raise ValueError(f"Unknown {cls.__name__} setting(s): {names}")

    normalized = dict(values)
    for name in (
        "always_correct",
        "never_correct",
        "boundary_keys",
        "allowed_publisher_thumbprints",
    ):
        if name in normalized:
            if not isinstance(normalized[name], list):
                raise ValueError(f"{name} must be a JSON array")
            normalized[name] = tuple(normalized[name])
    return cls(**normalized)


def default_config_candidates() -> tuple[Path, ...]:
    candidates = [Path("config.json")]
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            candidates.append(Path(base) / "LangChecker" / "config.json")
    elif sys.platform == "darwin":
        candidates.append(
            Path.home() / "Library" / "Application Support" / "LangChecker" / "config.json"
        )
    else:
        base = os.environ.get("XDG_CONFIG_HOME")
        root = Path(base) if base else Path.home() / ".config"
        candidates.append(root / "lang-checker" / "config.json")
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "config.json")
    return tuple(candidates)


def load_config(path: Path | None = None) -> AppConfig:
    selected = path
    if selected is None:
        selected = next((candidate for candidate in default_config_candidates() if candidate.exists()), None)
        if selected is None:
            return AppConfig()

    try:
        raw = json.loads(selected.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not load configuration {selected}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError("Configuration root must be a JSON object")
    unknown = set(raw) - {"detection", "windows", "linux", "macos", "updates"}
    if unknown:
        raise ValueError(f"Unknown configuration section(s): {', '.join(sorted(unknown))}")

    detection = _construct(DetectionConfig, raw.get("detection", {}))
    windows = _construct(WindowsConfig, raw.get("windows", {}))
    linux = _construct(LinuxConfig, raw.get("linux", {}))
    macos = _construct(MacOSConfig, raw.get("macos", {}))
    updates = _construct(UpdateConfig, raw.get("updates", {}))
    return AppConfig(
        detection=detection,
        windows=windows,
        linux=linux,
        macos=macos,
        updates=updates,
    )
