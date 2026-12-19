# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

"""Build-generated release metadata.

`packaging\\prepare_release.py` replaces this file during a release build.
Development defaults intentionally do not trust any signing certificate.
"""

APP_VERSION = "0.1.0"
PUBLISHER_SUBJECT = "CN=Lang Checker"
PUBLISHER_THUMBPRINTS: tuple[str, ...] = ()
