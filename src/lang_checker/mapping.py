# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

# Physical keys on the standard Windows Persian keyboard layout. Keys are stored
# as their unshifted US-English characters because that is what appears when the
# wrong (English) layout is active.
ENGLISH_KEY_TO_PERSIAN: dict[str, str] = {
    "q": "ض",
    "w": "ص",
    "e": "ث",
    "r": "ق",
    "t": "ف",
    "y": "غ",
    "u": "ع",
    "i": "ه",
    "o": "خ",
    "p": "ح",
    "[": "ج",
    "]": "چ",
    "a": "ش",
    "s": "س",
    "d": "ی",
    "f": "ب",
    "g": "ل",
    "h": "ا",
    "j": "ت",
    "k": "ن",
    "l": "م",
    ";": "ک",
    "'": "گ",
    "\\": "ژ",
    "z": "ظ",
    "x": "ط",
    "c": "ز",
    "v": "ر",
    "b": "ذ",
    "n": "د",
    "m": "پ",
    ",": "و",
}


def translate_english_keys(text: str) -> str | None:
    """Translate physical US-English key labels into standard Persian output.

    None means at least one key has no unambiguous Persian-letter mapping. This
    is deliberately all-or-nothing so detection never silently drops a key.
    """

    translated: list[str] = []
    for character in text.lower():
        persian = ENGLISH_KEY_TO_PERSIAN.get(character)
        if persian is None:
            return None
        translated.append(persian)
    return "".join(translated)
