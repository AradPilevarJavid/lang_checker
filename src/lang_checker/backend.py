# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Callable, ClassVar


class BackendState(str, Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    FAILED = "failed"


@dataclass(frozen=True)
class BackendCapabilities:
    global_capture: bool = False
    layout_switching: bool = False
    unicode_injection: bool = False
    requires_accessibility_permission: bool = False
    requires_display_server: bool = False


@dataclass(frozen=True)
class BackendCallbacks:
    on_correction: Callable[[str, str], None] | None = None
    on_state_change: Callable[[BackendState], None] | None = None
    on_pause_change: Callable[[bool], None] | None = None
    on_exit: Callable[[], None] | None = None


@dataclass(frozen=True)
class BackendStatus:
    name: str
    state: BackendState
    capabilities: BackendCapabilities
    detail: str = ""


class CorrectionBackend:
    name: ClassVar[str] = "base"
    capabilities: ClassVar[BackendCapabilities] = BackendCapabilities()

    def __init__(self, callbacks: BackendCallbacks | None = None) -> None:
        self.callbacks = callbacks or BackendCallbacks()
        self._state = BackendState.STOPPED

    @property
    def state(self) -> BackendState:
        return self._state

    @property
    def paused(self) -> bool:
        return self._state is BackendState.PAUSED

    def status(self) -> BackendStatus:
        return BackendStatus(self.name, self.state, self.capabilities)

    def start(self, *, on_ready: Callable[[], None] | None = None) -> None:
        raise NotImplementedError

    def wait(self, timeout: float | None = None) -> None:
        raise NotImplementedError

    def run(self, *, on_ready: Callable[[], None] | None = None) -> None:
        self.start(on_ready=on_ready)
        self.wait()

    def stop(self, timeout: float = 5.0) -> None:
        raise NotImplementedError

    def pause(self) -> None:
        raise NotImplementedError

    def resume(self) -> None:
        raise NotImplementedError

    def _transition(self, state: BackendState) -> None:
        if self._state is state:
            return
        self._state = state
        callback = self.callbacks.on_state_change
        if callback is not None:
            try:
                callback(state)
            except Exception:
                logging.exception("Backend state callback failed")

    def _notify_paused(self, paused: bool) -> None:
        callback = self.callbacks.on_pause_change
        if callback is not None:
            try:
                callback(paused)
            except Exception:
                logging.exception("Backend pause callback failed")
