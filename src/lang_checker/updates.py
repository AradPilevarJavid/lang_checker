# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .config import UpdateConfig
from .release_info import PUBLISHER_SUBJECT, PUBLISHER_THUMBPRINTS


@dataclass(frozen=True)
class UpdateManifest:
    version: str
    installer_url: str
    sha256: str


@dataclass(frozen=True)
class AuthenticodeSignature:
    status: str
    subject: str
    thumbprint: str
    not_before: str
    not_after: str


@dataclass(frozen=True)
class VerifiedInstaller:
    path: Path
    sha256: str
    signature: AuthenticodeSignature


class UpdateCancelled(Exception):
    """The user declined an available update."""


@dataclass(frozen=True)
class UpdateCheckResult:
    manifest: UpdateManifest | None
    error: str | None = None


EXPECTED_PUBLISHER_SUBJECT = PUBLISHER_SUBJECT
EXPECTED_PUBLISHER_THUMBPRINTS: frozenset[str] = frozenset(PUBLISHER_THUMBPRINTS)


def _version_key(version: str) -> tuple[int, ...]:
    parts = version.removeprefix("v").split(".")
    if not parts or any(not part.isdigit() for part in parts):
        raise ValueError(f"Invalid version: {version!r}")
    return tuple(int(part) for part in parts)


MAX_MANIFEST_BYTES = 1024 * 1024
MAX_INSTALLER_BYTES = 256 * 1024 * 1024


def _require_https(url: str, name: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError(f"{name} must use HTTPS without credentials")


def load_manifest(url: str, *, timeout: float = 10.0) -> UpdateManifest:
    _require_https(url, "Update manifest URL")

    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        _require_https(response.geturl(), "Redirected update manifest URL")
        payload = response.read(MAX_MANIFEST_BYTES + 1)
        if len(payload) > MAX_MANIFEST_BYTES:
            raise ValueError("Update manifest is too large")
        raw = json.loads(payload.decode("utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Update manifest must be a JSON object")

    version = raw.get("version")
    installer_url = raw.get("installer_url")
    sha256 = raw.get("sha256")
    if not all(isinstance(value, str) for value in (version, installer_url, sha256)):
        raise ValueError("Update manifest requires string version, installer_url, and sha256")
    _version_key(version)
    _require_https(installer_url, "Installer URL")
    if len(sha256) != 64 or any(character not in "0123456789abcdefABCDEF" for character in sha256):
        raise ValueError("Installer sha256 must be a 64-character hexadecimal digest")
    return UpdateManifest(version, installer_url, sha256.lower())


def is_newer(current_version: str, manifest: UpdateManifest) -> bool:
    return _version_key(manifest.version) > _version_key(current_version)


def _powershell_signature_command(path: Path) -> list[str]:
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "$signature = Get-AuthenticodeSignature -LiteralPath $args[0]; "
        "$certificate = $signature.SignerCertificate; "
        "[PSCustomObject]@{ "
        "Status = [string]$signature.Status; "
        "Subject = if ($certificate) { [string]$certificate.Subject } else { '' }; "
        "Thumbprint = if ($certificate) { [string]$certificate.Thumbprint } else { '' }; "
        "NotBefore = if ($certificate) { $certificate.NotBefore.ToString('o') } else { '' }; "
        "NotAfter = if ($certificate) { $certificate.NotAfter.ToString('o') } else { '' } "
        "} | ConvertTo-Json -Compress"
    )
    return [
        "powershell.exe",
        "-NoLogo",
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        script,
        str(path),
    ]


def _run_signature_command(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )


def verify_authenticode_signature(
    installer: Path,
    *,
    expected_subject: str = EXPECTED_PUBLISHER_SUBJECT,
    allowed_thumbprints: frozenset[str] = EXPECTED_PUBLISHER_THUMBPRINTS,
    runner: Callable[[Sequence[str]], subprocess.CompletedProcess[str]] | None = None,
) -> AuthenticodeSignature:
    if not installer.is_file():
        raise FileNotFoundError(installer)
    if not expected_subject.strip():
        raise ValueError("expected_subject cannot be empty")
    if not allowed_thumbprints:
        raise ValueError("No approved publisher certificate thumbprints are configured")
    if os.name != "nt" and runner is None:
        raise OSError("Authenticode verification is only available on Windows")

    command = _powershell_signature_command(installer)
    result = (runner or _run_signature_command)(command)
    if result.returncode != 0:
        detail = result.stderr.strip() or "PowerShell signature validation failed"
        raise ValueError(detail)
    try:
        raw = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("Windows returned invalid Authenticode signature data") from exc
    if not isinstance(raw, dict):
        raise ValueError("Windows returned an invalid Authenticode signature record")

    values = {
        key: raw.get(key, "")
        for key in ("Status", "Subject", "Thumbprint", "NotBefore", "NotAfter")
    }
    if not all(isinstance(value, str) for value in values.values()):
        raise ValueError("Windows returned malformed Authenticode signature data")
    signature = AuthenticodeSignature(
        status=values["Status"],
        subject=values["Subject"],
        thumbprint=values["Thumbprint"].replace(" ", "").upper(),
        not_before=values["NotBefore"],
        not_after=values["NotAfter"],
    )
    if signature.status != "Valid":
        raise ValueError(f"Installer signature status is {signature.status or 'missing'}")
    if signature.subject != expected_subject:
        raise ValueError(
            f"Installer signer {signature.subject or 'missing'!r} "
            f"does not match expected publisher {expected_subject!r}"
        )
    normalized_allowed = {thumbprint.replace(" ", "").upper() for thumbprint in allowed_thumbprints}
    if signature.thumbprint not in normalized_allowed:
        raise ValueError("Installer certificate thumbprint is not approved")
    if not signature.thumbprint:
        raise ValueError("Installer signer certificate has no thumbprint")
    try:
        not_before = datetime.fromisoformat(signature.not_before).astimezone(timezone.utc)
        not_after = datetime.fromisoformat(signature.not_after).astimezone(timezone.utc)
    except ValueError as exc:
        raise ValueError("Installer signer certificate has invalid validity dates") from exc
    now = datetime.now(timezone.utc)
    if not_before > now or not_after < now:
        raise ValueError("Installer signer certificate is outside its validity period")
    return signature


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def download_installer(
    manifest: UpdateManifest,
    *,
    directory: Path | None = None,
    timeout: float = 60.0,
    expected_subject: str = EXPECTED_PUBLISHER_SUBJECT,
    allowed_thumbprints: frozenset[str] = EXPECTED_PUBLISHER_THUMBPRINTS,
    signature_runner: Callable[[Sequence[str]], subprocess.CompletedProcess[str]] | None = None,
) -> VerifiedInstaller:
    target_directory = directory or Path(tempfile.mkdtemp(prefix="lang-checker-update-"))
    target_directory.mkdir(parents=True, exist_ok=True)
    target = target_directory / "LangChecker-update.exe"
    _require_https(manifest.installer_url, "Installer URL")
    request = Request(manifest.installer_url, headers={"Accept": "application/octet-stream"})
    created = False
    try:
        with urlopen(request, timeout=timeout) as response:
            _require_https(response.geturl(), "Redirected installer URL")
            with target.open("xb") as output:
                created = True
                size = 0
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_INSTALLER_BYTES:
                        raise ValueError("Downloaded installer is too large")
                    output.write(chunk)
        digest = _sha256(target)
        if digest.lower() != manifest.sha256:
            raise ValueError("Downloaded installer checksum does not match the update manifest")
        signature = verify_authenticode_signature(
            target,
            expected_subject=expected_subject,
            allowed_thumbprints=allowed_thumbprints,
            runner=signature_runner,
        )
    except BaseException:
        if created:
            target.unlink(missing_ok=True)
        raise
    return VerifiedInstaller(target, digest, signature)


def launch_installer(
    installer: VerifiedInstaller,
    *,
    expected_subject: str = EXPECTED_PUBLISHER_SUBJECT,
    allowed_thumbprints: frozenset[str] = EXPECTED_PUBLISHER_THUMBPRINTS,
    signature_runner: Callable[[Sequence[str]], subprocess.CompletedProcess[str]] | None = None,
) -> None:
    if os.name != "nt":
        raise OSError("The Windows installer can only be launched on Windows")
    if _sha256(installer.path).lower() != installer.sha256.lower():
        raise ValueError("Installer changed after verification")
    signature = verify_authenticode_signature(
        installer.path,
        expected_subject=expected_subject,
        allowed_thumbprints=allowed_thumbprints,
        runner=signature_runner,
    )
    if signature != installer.signature:
        raise ValueError("Installer signature changed after verification")
    subprocess.Popen([str(installer.path)], close_fds=True)


def _message_box(title: str, message: str, flags: int) -> int:
    if os.name != "nt":
        return 0
    import ctypes

    return int(ctypes.windll.user32.MessageBoxW(0, message, title, flags))


class UpdateCoordinator:
    """Runs update network work away from the keyboard-hook callback."""

    def __init__(
        self,
        *,
        current_version: str,
        config: UpdateConfig,
        on_install: Callable[[], None],
        logger: Callable[[str, object], None] | None = None,
        manifest_loader: Callable[[str], UpdateManifest] = load_manifest,
        installer_downloader: Callable[..., VerifiedInstaller] = download_installer,
        installer_launcher: Callable[..., None] = launch_installer,
        prompt: Callable[[str, str, bool], bool] | None = None,
    ) -> None:
        self.current_version = current_version
        self.config = config
        self.on_install = on_install
        self._log = logger or (lambda message, *args: None)
        self._load_manifest = manifest_loader
        self._download_installer = installer_downloader
        self._launch_installer = installer_launcher
        self._prompt = prompt or self._default_prompt
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if not self.config.enabled or not self.config.manifest_url.strip():
            return
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run,
            name="lang-checker-updater",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def check_once(self) -> UpdateCheckResult:
        try:
            manifest = self._load_manifest(self.config.manifest_url)
            if not is_newer(self.current_version, manifest):
                return UpdateCheckResult(None)
            return UpdateCheckResult(manifest)
        except (OSError, ValueError, TimeoutError) as exc:
            return UpdateCheckResult(None, str(exc))

    def _run(self) -> None:
        interval = max(self.config.check_interval_hours, 1.0) * 3600
        while not self._stop.is_set():
            result = self.check_once()
            if result.error:
                self._log("Update check failed: %s", result.error)
            elif result.manifest and self._offer_update(result.manifest):
                return
            self._stop.wait(interval)

    def _offer_update(self, manifest: UpdateManifest) -> bool:
        if not self._prompt(
            "Lang Checker update available",
            f"Lang Checker {manifest.version} is available. Install it now?",
            True,
        ):
            return False
        if self._stop.is_set():
            return False
        try:
            installer = self._download_installer(
                manifest,
                expected_subject=EXPECTED_PUBLISHER_SUBJECT,
                allowed_thumbprints=EXPECTED_PUBLISHER_THUMBPRINTS,
            )
            if not self._prompt(
                "Ready to install Lang Checker",
                "The verified update is ready. Lang Checker will close and restart after installation.",
                True,
            ):
                installer.path.unlink(missing_ok=True)
                return False
            self._launch_installer(
                installer,
                expected_subject=EXPECTED_PUBLISHER_SUBJECT,
                allowed_thumbprints=EXPECTED_PUBLISHER_THUMBPRINTS,
            )
            self.on_install()
            return True
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self._log("Update installation failed: %s", exc)
            self._prompt(
                "Lang Checker update failed",
                f"The update could not be installed. Lang Checker will continue running.\n\n{exc}",
                False,
            )
            return False

    @staticmethod
    def _default_prompt(title: str, message: str, confirm: bool) -> bool:
        if os.name != "nt":
            return False
        flags = 0x00000004 if confirm else 0x00000010
        if _message_box(title, message, flags) == 6:
            return True
        return False
