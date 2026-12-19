# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from dataclasses import dataclass

from wordfreq import _wf_cache, zipf_frequency

from .config import DetectionConfig
from .mapping import translate_english_keys


@dataclass(frozen=True)
class Analysis:
    original: str
    persian: str
    english_score: float
    persian_score: float
    should_correct: bool
    reason: str


def _frequency(word: str, language: str) -> float:
    # wordfreq 3.1.1 otherwise retains up to 100,000 queried words globally.
    try:
        return float(zipf_frequency(word, language))
    finally:
        _wf_cache.clear()


class WrongLayoutDetector:
    def __init__(self, config: DetectionConfig | None = None) -> None:
        self.config = config or DetectionConfig()
        self._always = {word.lower() for word in self.config.always_correct}
        self._never = {word.lower() for word in self.config.never_correct}

    def analyze(self, word: str) -> Analysis:
        normalized = word.lower()
        persian = translate_english_keys(normalized) or ""
        # Comma, brackets, semicolon, and backslash are Persian letter keys but
        # cannot occur inside an ordinary English word. wordfreq may otherwise
        # strip that punctuation and score the remaining fragment as English.
        looks_like_english_token = normalized.isalpha() or (
            "'" in normalized
            and normalized.count("'") == 1
            and all(part.isalpha() for part in normalized.split("'"))
        )
        english_score = (
            _frequency(normalized, "en") if normalized and looks_like_english_token else 0.0
        )
        persian_score = _frequency(persian, "fa") if persian else 0.0

        def result(correct: bool, reason: str) -> Analysis:
            return Analysis(
                original=word,
                persian=persian,
                english_score=english_score,
                persian_score=persian_score,
                should_correct=correct,
                reason=reason,
            )

        if normalized in self._never:
            return result(False, "user exclusion")
        if normalized in self._always:
            if not persian:
                return result(False, "forced word contains an unmapped key")
            return result(True, "user override")
        if not (self.config.minimum_length <= len(normalized) <= self.config.maximum_length):
            return result(False, "outside configured length")
        if not persian:
            return result(False, "contains an unmapped key")
        if english_score > self.config.maximum_english_zipf:
            return result(False, "plausible English")
        if persian_score < self.config.minimum_persian_zipf:
            return result(False, "implausible Persian")
        if persian_score - english_score < self.config.minimum_score_margin:
            return result(False, "insufficient language-score margin")
        return result(True, "unlikely English and plausible Persian")
