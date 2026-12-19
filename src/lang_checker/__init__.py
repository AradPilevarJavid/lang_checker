# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

"""Windows-first English-key to Persian keyboard-layout corrector."""

from .detector import Analysis, WrongLayoutDetector
from .mapping import ENGLISH_KEY_TO_PERSIAN, translate_english_keys
from .version import __version__
from .updates import (
    AuthenticodeSignature,
    EXPECTED_PUBLISHER_SUBJECT,
    EXPECTED_PUBLISHER_THUMBPRINTS,
    UpdateManifest,
    UpdateCheckResult,
    UpdateCoordinator,
    VerifiedInstaller,
    download_installer,
    is_newer,
    launch_installer,
    load_manifest,
    verify_authenticode_signature,
)

__all__ = [
    "Analysis",
    "ENGLISH_KEY_TO_PERSIAN",
    "WrongLayoutDetector",
    "translate_english_keys",
    "__version__",
    "UpdateManifest",
    "UpdateCheckResult",
    "UpdateCoordinator",
    "AuthenticodeSignature",
    "EXPECTED_PUBLISHER_SUBJECT",
    "EXPECTED_PUBLISHER_THUMBPRINTS",
    "VerifiedInstaller",
    "download_installer",
    "is_newer",
    "launch_installer",
    "load_manifest",
    "verify_authenticode_signature",
]
