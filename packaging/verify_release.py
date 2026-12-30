# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

"""Validate built release artifacts before they are signed or published."""

from __future__ import annotations

import argparse
import gzip
import io
import lzma
import shutil
import subprocess
import sys
import tarfile
import tempfile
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
LINUX_REQUIRED = (
    "usr/bin/langchecker",
    "usr/share/applications/langchecker.desktop",
    "usr/share/icons/hicolor/scalable/apps/langchecker.svg",
    "usr/share/icons/hicolor/256x256/apps/langchecker.png",
    "usr/share/doc/langchecker/LICENSE",
    "usr/share/doc/langchecker/NOTICE",
    "usr/share/doc/langchecker/THIRD_PARTY_NOTICES.md",
    "usr/share/doc/langchecker/PRIVACY.md",
    "usr/share/doc/langchecker/licenses/CC-BY-SA-4.0.txt",
    "usr/share/doc/langchecker/licenses/wordfreq-3.1.1-README.md",
    "usr/share/doc/langchecker/sbom/runtime.cdx.json",
)
APPIMAGE_REQUIRED = (
    "AppRun",
    "langchecker.desktop",
    "langchecker.svg",
    "langchecker.png",
    *LINUX_REQUIRED,
)


def verify_manifest() -> None:
    script = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
    if 'Source: "..\\dist\\LangChecker.exe"' not in script:
        raise ValueError("Installer executable source is absent")
    for path in REQUIRED:
        if path.startswith("licenses/"):
            source = "..\\licenses\\*"
        else:
            source = "..\\" + path.replace("/", "\\")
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
    if not installer.is_file():
        raise ValueError(f"Installer is absent: {installer}")
    if installer.stat().st_size == 0:
        raise ValueError(f"Installer is empty: {installer}")


def _require_paths(archive: Path, paths: set[str], required: tuple[str, ...]) -> None:
    missing = [path for path in required if path not in paths]
    if missing:
        raise ValueError(f"{archive} is missing: {', '.join(missing)}")


def _normalize_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.lstrip("/")


def _ar_entries(path: Path) -> dict[str, bytes]:
    data = path.read_bytes()
    if not data.startswith(b"!<arch>\n"):
        raise ValueError(f"Not a Debian archive: {path}")
    entries: dict[str, bytes] = {}
    offset = 8
    while offset + 60 <= len(data):
        header = data[offset : offset + 60]
        offset += 60
        name = header[:16].decode("ascii", "replace").strip().rstrip("/")
        size_text = header[48:58].decode("ascii", "replace").strip()
        try:
            size = int(size_text)
        except ValueError as exc:
            raise ValueError(f"Invalid Debian archive header in {path}") from exc
        if offset + size > len(data):
            raise ValueError(f"Truncated Debian archive: {path}")
        entries[name] = data[offset : offset + size]
        offset += size + (size % 2)
    return entries


def _deb_paths(path: Path) -> set[str]:
    entries = _ar_entries(path)
    member = next((name for name in entries if name.startswith("data.tar")), None)
    if member is None:
        raise ValueError(f"Debian data archive is absent: {path}")
    content = entries[member]
    if member.endswith(".gz"):
        fileobj: io.BufferedIOBase | io.BytesIO = gzip.GzipFile(fileobj=io.BytesIO(content))
    elif member.endswith(".xz"):
        fileobj = lzma.LZMAFile(io.BytesIO(content))
    elif member.endswith(".zst"):
        try:
            from compression import zstd
        except ImportError as exc:
            raise ValueError("zstd support is required to inspect this Debian package") from exc
        fileobj = zstd.ZstdFile(io.BytesIO(content))
    else:
        fileobj = io.BytesIO(content)
    with tarfile.open(fileobj=fileobj, mode="r:*") as archive:
        return {
            _normalize_path(member.name)
            for member in archive
            if member.isfile() or member.issym() or member.islnk()
        }


def _rpm_paths(path: Path) -> set[str]:
    commands: list[list[str]] = []
    if shutil.which("bsdtar"):
        commands.append(["bsdtar", "-tf", str(path)])
    if shutil.which("rpm"):
        commands.append(["rpm", "-qlp", str(path)])
    if not commands:
        raise ValueError("bsdtar or rpm is required to inspect RPM packages")
    last_error = ""
    for command in commands:
        result = subprocess.run(command, check=False, capture_output=True, text=True)
        if result.returncode == 0:
            return {
                _normalize_path(line)
                for line in result.stdout.splitlines()
                if line.strip()
            }
        last_error = result.stderr.strip()
    raise ValueError(f"Could not list RPM package {path}: {last_error}")


def verify_deb(archive: Path) -> None:
    if not archive.is_file():
        raise ValueError(f"Debian package is absent: {archive}")
    _require_paths(archive, _deb_paths(archive), LINUX_REQUIRED)


def verify_rpm(archive: Path) -> None:
    if not archive.is_file():
        raise ValueError(f"RPM package is absent: {archive}")
    _require_paths(archive, _rpm_paths(archive), LINUX_REQUIRED)


def verify_appimage(archive: Path) -> None:
    if not archive.is_file() or archive.stat().st_size == 0:
        raise ValueError(f"AppImage is absent or empty: {archive}")
    executable = archive.resolve()
    executable.chmod(executable.stat().st_mode | 0o111)
    with tempfile.TemporaryDirectory(prefix="lang-checker-appimage-") as directory:
        result = subprocess.run(
            [str(executable), "--appimage-extract"],
            cwd=directory,
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise ValueError(
                f"Could not extract AppImage: {result.stderr.strip() or result.stdout.strip()}"
            )
        root = Path(directory) / "squashfs-root"
        if not root.is_dir():
            raise ValueError(f"AppImage extraction did not create an AppDir: {archive}")
        files = {
            _normalize_path(str(item.relative_to(root)))
            for item in root.rglob("*")
            if item.is_file()
        }
        _require_paths(archive, files, APPIMAGE_REQUIRED)
        version = subprocess.run(
            [str(root / "AppRun"), "--version"],
            check=False,
            capture_output=True,
            text=True,
        )
        if version.returncode != 0 or not version.stdout.startswith("Lang Checker "):
            raise ValueError(f"AppImage executable version check failed: {version.stdout!r}")
        check = subprocess.run(
            [str(root / "AppRun"), "--check", "sghl"],
            check=False,
            capture_output=True,
            text=True,
        )
        if check.returncode != 0 or "CORRECT" not in check.stdout:
            raise ValueError(f"AppImage classification check failed: {check.stdout!r}")


def verify_dmg(archive: Path) -> None:
    if sys.platform != "darwin":
        raise OSError("DMG verification is only available on macOS")
    if not archive.is_file() or archive.stat().st_size == 0:
        raise ValueError(f"Disk image is absent or empty: {archive}")
    mount = Path(tempfile.mkdtemp(prefix="lang-checker-dmg-"))
    attached = False
    try:
        result = subprocess.run(
            [
                "hdiutil",
                "attach",
                "-nobrowse",
                "-readonly",
                "-mountpoint",
                str(mount),
                str(archive.resolve()),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise ValueError(f"Could not mount disk image: {result.stderr.strip()}")
        attached = True
        for path in ("LangChecker", "README.txt", *REQUIRED):
            if not (mount / path).is_file():
                raise ValueError(f"{archive} is missing: {path}")
    finally:
        if attached:
            subprocess.run(
                ["hdiutil", "detach", str(mount), "-quiet"],
                check=False,
                capture_output=True,
                text=True,
            )
        shutil.rmtree(mount, ignore_errors=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pyinstaller", type=Path)
    parser.add_argument("--installer", type=Path)
    parser.add_argument("--deb", action="append", type=Path, default=[])
    parser.add_argument("--rpm", action="append", type=Path, default=[])
    parser.add_argument("--appimage", action="append", type=Path, default=[])
    parser.add_argument("--dmg", action="append", type=Path, default=[])
    args = parser.parse_args()
    verify_manifest()
    if args.pyinstaller:
        verify_pyinstaller(args.pyinstaller)
    if args.installer:
        verify_installer(args.installer)
    for archive in args.deb:
        verify_deb(archive)
    for archive in args.rpm:
        verify_rpm(archive)
    for archive in args.appimage:
        verify_appimage(archive)
    for archive in args.dmg:
        verify_dmg(archive)
    print("Release artifacts verified")
