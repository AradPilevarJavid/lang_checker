# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from typing import Callable

from .backend import (
    BackendCallbacks,
    BackendCapabilities,
    BackendState,
    BackendStatus,
    CorrectionBackend,
)
from .config import AppConfig
from .detector import Analysis, WrongLayoutDetector
from .engine import CorrectionEngine, TextCorrection
from .errors import BackendUnavailableError
from .single_instance import SingleInstance


class CorrectionService:
    def __init__(
        self,
        engine: CorrectionEngine,
        backend: CorrectionBackend | None = None,
        *,
        single_instance: SingleInstance | None = None,
        callbacks: BackendCallbacks | None = None,
    ) -> None:
        self.engine = engine
        self.detector = engine.detector
        self.backend = backend
        self._single_instance = single_instance or SingleInstance()
        self._callbacks = callbacks
        self._started = False

    @classmethod
    def from_config(
        cls,
        config: AppConfig,
        *,
        backend: str = "auto",
        callbacks: BackendCallbacks | None = None,
        detector: WrongLayoutDetector | None = None,
        single_instance: SingleInstance | None = None,
        system: str | None = None,
        environ: dict[str, str] | None = None,
    ) -> CorrectionService:
        from .backends import create_backend

        selected_detector = detector or WrongLayoutDetector(config.detection)
        selected_backend = create_backend(
            config,
            selected_detector,
            name=backend,
            callbacks=callbacks,
            system=system,
            environ=environ,
        )
        return cls(
            CorrectionEngine(selected_detector),
            selected_backend,
            single_instance=single_instance,
            callbacks=callbacks,
        )

    @property
    def paused(self) -> bool:
        return self.backend is not None and self.backend.paused

    @property
    def state(self) -> BackendState:
        return self.backend.state if self.backend is not None else BackendState.STOPPED

    def status(self) -> BackendStatus:
        if self.backend is None:
            return BackendStatus("none", BackendState.STOPPED, BackendCapabilities())
        return self.backend.status()

    def analyze(self, word: str) -> Analysis:
        return self.engine.analyze(word)

    def correct_word(self, word: str) -> str:
        return self.engine.correct_word(word)

    def plan_text(self, text: str) -> TextCorrection:
        return self.engine.plan_text(text)

    def correct_text(self, text: str) -> str:
        return self.engine.correct_text(text)

    def start(self, *, on_ready: Callable[[], None] | None = None) -> None:
        if self.backend is None:
            raise BackendUnavailableError("No automatic correction backend is configured.")
        if self._started:
            raise RuntimeError("Lang Checker is already started")
        self._single_instance.acquire()
        try:
            self.backend.start(on_ready=on_ready)
        except BaseException:
            self._single_instance.release()
            raise
        self._started = True

    def wait(self, timeout: float | None = None) -> None:
        if self.backend is None:
            return
        self.backend.wait(timeout)

    def run(self, *, on_ready: Callable[[], None] | None = None) -> None:
        self.start(on_ready=on_ready)
        try:
            self.wait()
        finally:
            self.stop()

    def pause(self) -> None:
        if self.backend is not None:
            self.backend.pause()

    def resume(self) -> None:
        if self.backend is not None:
            self.backend.resume()

    def stop(self, timeout: float = 5.0) -> None:
        try:
            if self.backend is not None:
                self.backend.stop(timeout)
        finally:
            if self._started:
                self._started = False
                self._single_instance.release()
