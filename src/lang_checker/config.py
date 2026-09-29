from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, TypeVar


@dataclass(frozen=True)
class DetectionConfig:
    minimum_length: int = 3
    maximum_length: int = 32
    maximum_english_zipf: float = 2.2
    minimum_persian_zipf: float = 3.0
    minimum_score_margin: float = 0.8
    always_correct: tuple[str, ...] = ()
    never_correct: tuple[str, ...] = ()


@dataclass(frozen=True)
class WindowsConfig:
    switch_hotkey: str = "alt+shift"
    boundary_keys: tuple[str, ...] = ("space", "tab", "enter")
    require_english_layout: bool = True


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


@dataclass(frozen=True)
class AppConfig:
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    windows: WindowsConfig = field(default_factory=WindowsConfig)
    updates: UpdateConfig = field(default_factory=UpdateConfig)


T = TypeVar("T")


def _construct(cls: type[T], values: dict[str, Any]) -> T:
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
            normalized[name] = tuple(normalized[name])
    return cls(**normalized)


def load_config(path: Path | None = None) -> AppConfig:
    selected = path
    if selected is None:
        default = Path("config.json")
        if not default.exists():
            return AppConfig()
        selected = default

    try:
        raw = json.loads(selected.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not load configuration {selected}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError("Configuration root must be a JSON object")
    unknown = set(raw) - {"detection", "windows", "updates"}
    if unknown:
        raise ValueError(f"Unknown configuration section(s): {', '.join(sorted(unknown))}")

    detection = _construct(DetectionConfig, raw.get("detection", {}))
    windows = _construct(WindowsConfig, raw.get("windows", {}))
    updates = _construct(UpdateConfig, raw.get("updates", {}))
    return AppConfig(detection=detection, windows=windows, updates=updates)
