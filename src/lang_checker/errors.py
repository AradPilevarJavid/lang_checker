# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations


class LangCheckerError(Exception):
    """Base exception for user-facing Lang Checker failures."""


class AlreadyRunningError(LangCheckerError):
    """Another Lang Checker instance owns the single-instance lock."""


class BackendUnavailableError(LangCheckerError):
    """No supported automatic correction backend is available."""


class PermissionDeniedError(LangCheckerError):
    """The operating system denied a required accessibility permission."""

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint
