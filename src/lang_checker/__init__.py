# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

"""Cross-platform English-key to Persian keyboard-layout corrector."""

from .backend import (
    BackendCallbacks,
    BackendCapabilities,
    BackendState,
    BackendStatus,
    CorrectionBackend,
)
from .config import (
    AppConfig,
    DetectionConfig,
    LinuxConfig,
    MacOSConfig,
    UpdateConfig,
    WindowsConfig,
    load_config,
)
from .detector import Analysis, WrongLayoutDetector
from .diagnostics import Check, EnvironmentReport, diagnose
from .engine import CorrectionEngine, TextCorrection
from .errors import (
    AlreadyRunningError,
    BackendUnavailableError,
    LangCheckerError,
    PermissionDeniedError,
)
from .mapping import ENGLISH_KEY_TO_PERSIAN, translate_english_keys
from .service import CorrectionService
from .single_instance import SingleInstance
from .startup import StartupManager
from .version import __version__
from .updates import (
    AuthenticodeSignature,
    EXPECTED_PUBLISHER_SUBJECT,
    EXPECTED_PUBLISHER_THUMBPRINTS,
    UpdateCheckResult,
    UpdateCoordinator,
    UpdateManifest,
    VerifiedInstaller,
    download_installer,
    is_newer,
    launch_installer,
    load_manifest,
    verify_authenticode_signature,
)

__all__ = [
    "Analysis",
    "AppConfig",
    "AuthenticodeSignature",
    "BackendCallbacks",
    "BackendCapabilities",
    "BackendState",
    "BackendStatus",
    "BackendUnavailableError",
    "Check",
    "CorrectionBackend",
    "CorrectionEngine",
    "CorrectionService",
    "DetectionConfig",
    "ENGLISH_KEY_TO_PERSIAN",
    "EnvironmentReport",
    "EXPECTED_PUBLISHER_SUBJECT",
    "EXPECTED_PUBLISHER_THUMBPRINTS",
    "LangCheckerError",
    "LinuxConfig",
    "MacOSConfig",
    "PermissionDeniedError",
    "SingleInstance",
    "StartupManager",
    "TextCorrection",
    "UpdateCheckResult",
    "UpdateConfig",
    "UpdateCoordinator",
    "UpdateManifest",
    "VerifiedInstaller",
    "WindowsConfig",
    "WrongLayoutDetector",
    "__version__",
    "diagnose",
    "download_installer",
    "is_newer",
    "launch_installer",
    "load_config",
    "load_manifest",
    "translate_english_keys",
    "verify_authenticode_signature",
]
