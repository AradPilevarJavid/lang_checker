# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

import sys
import unittest
from unittest.mock import patch

from lang_checker.config import AppConfig, LinuxConfig, MacOSConfig, WindowsConfig
from lang_checker.detector import WrongLayoutDetector
from lang_checker.errors import BackendUnavailableError
from lang_checker.linux_x11 import (
    english_key_for_keysym,
    keysym_events,
    parse_hotkey_keysyms,
)
from lang_checker.linux_x11 import LinuxX11KeyboardCorrector
from lang_checker.macos import (
    MAC_KEYCODE_BACKSPACE,
    MAC_KEYCODE_TO_KEY,
    MacOSKeyboardCorrector,
    is_english_input_source_id,
    is_persian_input_source_id,
)
from lang_checker.windows import (
    WindowsKeyboardCorrector,
    _is_english_language,
    _parse_hotkey,
)


class LinuxPureTests(unittest.TestCase):
    def test_keysym_mapping_and_hotkey_parsing(self):
        self.assertEqual(english_key_for_keysym(ord("a")), "a")
        self.assertEqual(english_key_for_keysym(0x3B), ";")
        self.assertEqual(english_key_for_keysym(0x5C), "\\")
        self.assertIsNone(english_key_for_keysym(0x1000000))
        self.assertEqual(parse_hotkey_keysyms("alt+shift"), (0xFFE9, 0xFFE1))
        with self.assertRaises(ValueError):
            parse_hotkey_keysyms("alt+bogus")

    def test_record_event_parsing_respects_byte_order(self):
        raw = bytearray(32)
        raw[0] = 2
        raw[1] = 38
        raw[28:30] = (0x0001).to_bytes(2, "little")
        self.assertEqual(keysym_events(bytes(raw)), (2, 38, 1))
        swapped = bytearray(raw)
        swapped[28:30] = (1).to_bytes(2, "big")
        self.assertEqual(keysym_events(bytes(swapped), swapped=True), (2, 38, 1))
        self.assertIsNone(keysym_events(b"short"))

    def test_backend_requires_display_to_start(self):
        backend = LinuxX11KeyboardCorrector(WrongLayoutDetector(), LinuxConfig())
        with patch.dict("os.environ", {"DISPLAY": ""}, clear=False):
            with self.assertRaises(BackendUnavailableError):
                backend.start()
        self.assertEqual(backend.state.value, "stopped")


class MacOSPureTests(unittest.TestCase):
    def test_input_source_classification(self):
        self.assertTrue(is_english_input_source_id("com.apple.keylayout.US"))
        self.assertTrue(is_english_input_source_id("com.apple.keylayout.ABC"))
        self.assertFalse(is_english_input_source_id("com.apple.keylayout.Persian"))
        self.assertTrue(is_persian_input_source_id("com.apple.keylayout.Persian"))
        self.assertTrue(is_persian_input_source_id("com.apple.keylayout.Persian-ISIRI"))
        self.assertFalse(is_persian_input_source_id("com.apple.keylayout.US"))

    def test_physical_key_map_covers_mapping_keys(self):
        self.assertEqual(MAC_KEYCODE_TO_KEY[0], "a")
        self.assertEqual(MAC_KEYCODE_TO_KEY[41], ";")
        self.assertEqual(MAC_KEYCODE_TO_KEY[40], "k")

    def test_backend_requires_macos_permissions(self):
        if sys.platform == "darwin":
            self.skipTest("Would prompt for Accessibility permission on macOS")
        backend = MacOSKeyboardCorrector(WrongLayoutDetector(), MacOSConfig())
        with self.assertRaises(BackendUnavailableError):
            backend.start()
        self.assertEqual(backend.state.value, "stopped")


class WindowsPureTests(unittest.TestCase):
    def test_language_and_hotkey_helpers(self):
        self.assertTrue(_is_english_language(0x0409))
        self.assertTrue(_is_english_language(0x0809))
        self.assertFalse(_is_english_language(0x0429))
        self.assertEqual(_parse_hotkey("alt+shift"), (18, 16))
        with self.assertRaises(ValueError):
            _parse_hotkey("alt+wat")

    def test_backend_refuses_on_non_windows(self):
        if sys.platform != "win32":
            with self.assertRaises(BackendUnavailableError):
                WindowsKeyboardCorrector(WrongLayoutDetector(), WindowsConfig())
        else:
            backend = WindowsKeyboardCorrector(WrongLayoutDetector(), WindowsConfig())
            self.assertEqual(backend.state.value, "stopped")


if __name__ == "__main__":
    unittest.main()
