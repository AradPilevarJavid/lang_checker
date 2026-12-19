# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

"""Check the locked runtime inventory against installed wheel license files."""

from __future__ import annotations

import tomllib
from importlib.metadata import distribution
from pathlib import Path


ROOT = Path(__file__).parents[1]
RUNTIME_LICENSES = {
    "ftfy": ("6.3.1", "ftfy-6.3.1-LICENSE.txt", "LICENSE.txt"),
    "langcodes": ("3.5.1", "langcodes-3.5.1-LICENSE.txt", "LICENSE.txt"),
    "locate": ("1.1.1", "locate-1.1.1-LICENSE.txt", "LICENSE"),
    "msgpack": ("1.2.4", "msgpack-1.2.4-LICENSE.txt", "COPYING"),
    "regex": ("2026.12.19", "regex-2026.12.19-LICENSE.txt", "LICENSE.txt"),
    "wcwidth": ("0.9.6", "wcwidth-0.9.6-LICENSE.txt", "LICENSE"),
    "wordfreq": ("3.1.1", "wordfreq-3.1.1-LICENSE.txt", "LICENSE.txt"),
}


def locked_runtime() -> dict[str, str]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    packages = {package["name"]: package for package in lock["package"]}
    project = packages["persian-wrong-layout-corrector"]
    found: dict[str, str] = {}
    pending = [item["name"] for item in project["dependencies"]]
    while pending:
        name = pending.pop()
        if name in found:
            continue
        package = packages[name]
        found[name] = package["version"]
        pending.extend(item["name"] for item in package.get("dependencies", []))
    return found


def check() -> None:
    expected = {name: value[0] for name, value in RUNTIME_LICENSES.items()}
    actual = locked_runtime()
    if actual != expected:
        raise ValueError(f"Runtime license inventory differs from uv.lock: {actual!r}")

    for name, (version, notice_file, wheel_license) in RUNTIME_LICENSES.items():
        installed = distribution(name)
        if installed.version != version:
            raise ValueError(f"{name} is {installed.version}, expected {version}")
        candidates = [
            file for file in installed.files or []
            if ".dist-info/" in str(file) and str(file).endswith(wheel_license)
        ]
        if len(candidates) != 1:
            raise ValueError(f"Expected one {name} wheel license, found {candidates!r}")
        wheel_bytes = Path(installed.locate_file(candidates[0])).read_bytes()
        notice_bytes = (ROOT / "licenses" / notice_file).read_bytes()
        if wheel_bytes.replace(b"\r\n", b"\n") != notice_bytes.replace(b"\r\n", b"\n"):
            raise ValueError(f"{name} wheel license differs from licenses/{notice_file}")

    data = distribution("wordfreq")
    data_files = {str(file) for file in data.files or []}
    for language in ("en", "fa"):
        if f"wordfreq/data/small_{language}.msgpack.gz" not in data_files:
            raise ValueError(f"wordfreq small_{language} dataset is missing")
    for path in (
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY_NOTICES.md",
        "licenses/CC-BY-SA-4.0.txt",
        "licenses/wordfreq-3.1.1-README.md",
    ):
        if not (ROOT / path).is_file():
            raise ValueError(f"Required distribution notice is missing: {path}")


if __name__ == "__main__":
    check()
    print("Locked runtime licenses and wordfreq data verified")
