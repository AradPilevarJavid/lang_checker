# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tomllib
from pathlib import Path


VERSION_PATTERN = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
DEFAULT_SUBJECT = "CN=Lang Checker"


def project_version(root: Path) -> str:
    with (root / "pyproject.toml").open("rb") as source:
        version = tomllib.load(source)["project"]["version"]
    if not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version):
        raise ValueError("pyproject.toml must contain a numeric MAJOR.MINOR.PATCH version")
    return version


def thumbprints(*, required: bool = True) -> tuple[str, ...]:
    raw = os.environ.get("LANG_CHECKER_CERT_THUMBPRINTS", "")
    values = tuple(
        value.replace(" ", "").upper()
        for value in raw.replace(",", ";").split(";")
        if value.strip()
    )
    if not values:
        if not required:
            return ()
        raise ValueError(
            "LANG_CHECKER_CERT_THUMBPRINTS must contain the release certificate thumbprint"
        )
    for value in values:
        if len(value) != 40 or any(character not in "0123456789ABCDEF" for character in value):
            raise ValueError(f"Invalid SHA-1 certificate thumbprint: {value!r}")
    return values


def write_release_info(root: Path, version: str, values: tuple[str, ...]) -> None:
    target = root / "src" / "lang_checker" / "release_info.py"
    target.write_text(
        '# Copyright 2026 Arad Pilevar\n'
        '# SPDX-License-Identifier: Apache-2.0\n\n'
        '"""Generated release metadata; do not edit for a release build."""\n\n'
        f'APP_VERSION = "{version}"\n'
        f'PUBLISHER_SUBJECT = "{DEFAULT_SUBJECT}"\n'
        f"PUBLISHER_THUMBPRINTS: tuple[str, ...] = {values!r}\n",
        encoding="utf-8",
    )


def installer_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(root: Path, installer: Path, output: Path, base_url: str) -> None:
    version = project_version(root)
    expected_name = f"LangChecker-{version}-setup.exe"
    if installer.name != expected_name:
        raise ValueError(
            f"Installer must be named {expected_name!r}; got {installer.name!r}"
        )
    if not base_url.endswith("/"):
        base_url += "/"
    filename = installer.name
    manifest = {
        "version": version,
        "installer_url": base_url + filename,
        "sha256": installer_sha256(installer),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("prepare", "manifest"))
    parser.add_argument("--root", type=Path, default=Path(__file__).parents[1])
    parser.add_argument("--installer", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--base-url", required=False)
    parser.add_argument(
        "--allow-empty-thumbprints",
        action="store_true",
        help="Allow non-Windows builds to embed a version without update trust anchors.",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    version = project_version(root)
    if args.command == "prepare":
        values = thumbprints(required=not args.allow_empty_thumbprints)
        write_release_info(root, version, values)
        print(version)
        return 0
    if args.installer is None or args.output is None or not args.base_url:
        parser.error("manifest requires --installer, --output, and --base-url")
    if not args.installer.is_file():
        raise FileNotFoundError(args.installer)
    write_manifest(root, args.installer, args.output, args.base_url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
