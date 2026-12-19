# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

"""Inspect built archives before they are signed or published."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[1]
REQUIRED = (
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY_NOTICES.md",
    "PRIVACY.md",
    "licenses/CC-BY-SA-4.0.txt",
    "licenses/wordfreq-3.1.1-README.md",
    "licenses/Python-3.14.11-LICENSE.txt",
    "licenses/Inno-Setup-6.7.4-license.txt",
    "sbom/runtime.cdx.json",
)


def verify_manifest() -> None:
    script = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
    for path in REQUIRED:
        if path.startswith("licenses/"):
            source = '..\\licenses\\*'
        else:
            source = '..\\' + path.replace('/', '\\')
        if f'Source: "{source}"' not in script:
            raise ValueError(f"Installer source is absent: {path}")
        if not (ROOT / path).is_file():
            raise ValueError(f"Distribution file is absent: {path}")


def verify_pyinstaller(executable: Path) -> None:
    output = subprocess.check_output(
        ["pyi-archive_viewer", "-l", "-b", str(executable)], text=True
    ).replace("\\", "/")
    for language in ("en", "fa"):
        name = f"wordfreq/data/small_{language}.msgpack.gz"
        if name not in output:
            raise ValueError(f"Bundled wordfreq data is absent: {name}")


def verify_installer(installer: Path) -> None:
    output = subprocess.check_output(["7z", "l", "-slt", str(installer)], text=True)
    paths = [line.removeprefix("Path = ").replace("\\", "/") for line in output.splitlines()
             if line.startswith("Path = ")]
    for required in REQUIRED:
        if not any(path.endswith(required) for path in paths):
            raise ValueError(f"Installer file is absent: {required}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pyinstaller", type=Path)
    parser.add_argument("--installer", type=Path)
    args = parser.parse_args()
    verify_manifest()
    if args.pyinstaller:
        verify_pyinstaller(args.pyinstaller)
    if args.installer:
        verify_installer(args.installer)
    print("Release archive contents verified")
