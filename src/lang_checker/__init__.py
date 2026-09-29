"""Windows-first English-key to Persian keyboard-layout corrector."""

from .detector import Analysis, WrongLayoutDetector
from .mapping import ENGLISH_KEY_TO_PERSIAN, translate_english_keys
from .updates import UpdateManifest, download_installer, is_newer, launch_installer, load_manifest

__all__ = [
    "Analysis",
    "ENGLISH_KEY_TO_PERSIAN",
    "WrongLayoutDetector",
    "translate_english_keys",
    "UpdateManifest",
    "download_installer",
    "is_newer",
    "launch_installer",
    "load_manifest",
]
