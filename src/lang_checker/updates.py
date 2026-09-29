from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class UpdateManifest:
    version: str
    installer_url: str
    sha256: str


def _version_key(version: str) -> tuple[int, ...]:
    parts = version.removeprefix("v").split(".")
    if not parts or any(not part.isdigit() for part in parts):
        raise ValueError(f"Invalid version: {version!r}")
    return tuple(int(part) for part in parts)


def load_manifest(url: str, *, timeout: float = 10.0) -> UpdateManifest:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Update manifest URL must use HTTPS")

    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        raw = json.loads(response.read().decode("utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Update manifest must be a JSON object")

    version = raw.get("version")
    installer_url = raw.get("installer_url")
    sha256 = raw.get("sha256")
    if not all(isinstance(value, str) for value in (version, installer_url, sha256)):
        raise ValueError("Update manifest requires string version, installer_url, and sha256")
    _version_key(version)
    installer_parsed = urlparse(installer_url)
    if installer_parsed.scheme != "https" or not installer_parsed.netloc:
        raise ValueError("Installer URL must use HTTPS")
    if len(sha256) != 64 or any(character not in "0123456789abcdefABCDEF" for character in sha256):
        raise ValueError("Installer sha256 must be a 64-character hexadecimal digest")
    return UpdateManifest(version, installer_url, sha256.lower())


def is_newer(current_version: str, manifest: UpdateManifest) -> bool:
    return _version_key(manifest.version) > _version_key(current_version)


def download_installer(
    manifest: UpdateManifest, *, directory: Path | None = None, timeout: float = 60.0
) -> Path:
    target_directory = directory or Path(tempfile.mkdtemp(prefix="lang-checker-update-"))
    target_directory.mkdir(parents=True, exist_ok=True)
    target = target_directory / "LangChecker-update.exe"
    request = Request(manifest.installer_url, headers={"Accept": "application/octet-stream"})
    digest = hashlib.sha256()
    with urlopen(request, timeout=timeout) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest().lower() != manifest.sha256:
        target.unlink(missing_ok=True)
        raise ValueError("Downloaded installer checksum does not match the update manifest")
    return target


def launch_installer(installer: Path) -> None:
    if not installer.is_file():
        raise FileNotFoundError(installer)
    if os.name != "nt":
        raise OSError("The Windows installer can only be launched on Windows")
    subprocess.Popen([str(installer)], close_fds=True)
