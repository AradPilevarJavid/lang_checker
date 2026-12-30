# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import re
from dataclasses import dataclass

from .detector import Analysis, WrongLayoutDetector


@dataclass(frozen=True)
class TextCorrection:
    text: str
    replacements: tuple[tuple[str, str], ...]


class CorrectionEngine:
    def __init__(self, detector: WrongLayoutDetector) -> None:
        self.detector = detector

    def analyze(self, word: str) -> Analysis:
        return self.detector.analyze(word)

    def correct_word(self, word: str) -> str:
        result = self.detector.analyze(word)
        return result.persian if result.should_correct else word

    def plan_text(self, text: str) -> TextCorrection:
        output: list[str] = []
        replacements: list[tuple[str, str]] = []
        for token in re.split(r"(\s+)", text):
            if not token or token.isspace():
                output.append(token)
                continue
            result = self.detector.analyze(token)
            if result.should_correct:
                output.append(result.persian)
                replacements.append((token, result.persian))
            else:
                output.append(token)
        return TextCorrection("".join(output), tuple(replacements))

    def correct_text(self, text: str) -> str:
        return self.plan_text(text).text
