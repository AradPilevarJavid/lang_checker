import unittest

from lang_checker.config import DetectionConfig
from lang_checker.detector import WrongLayoutDetector
from lang_checker.mapping import translate_english_keys
from lang_checker.updates import UpdateManifest, is_newer


class MappingTests(unittest.TestCase):
    def test_standard_windows_layout_mapping(self) -> None:
        self.assertEqual(translate_english_keys("sghl"), "سلام")
        self.assertEqual(translate_english_keys("ohk,hni"), "خانواده")
        self.assertEqual(translate_english_keys("hk'gdsd"), "انگلیسی")
        self.assertEqual(translate_english_keys("mnv"), "پدر")
        self.assertEqual(translate_english_keys("m"), "پ")
        self.assertEqual(translate_english_keys("\\"), "ژ")

    def test_mapping_is_all_or_nothing(self) -> None:
        self.assertIsNone(translate_english_keys("abc1"))


class DetectorTests(unittest.TestCase):
    def test_detects_common_persian_typed_with_english_layout(self) -> None:
        detector = WrongLayoutDetector()
        result = detector.analyze("sghl")
        self.assertEqual(result.persian, "سلام")
        self.assertTrue(result.should_correct)
        self.assertTrue(detector.analyze("]x,v").should_correct)
        self.assertTrue(detector.analyze("n,sj").should_correct)
        self.assertTrue(detector.analyze("mnv").should_correct)

    def test_keeps_real_english(self) -> None:
        detector = WrongLayoutDetector()
        self.assertFalse(detector.analyze("hello").should_correct)
        self.assertFalse(detector.analyze("keyboard").should_correct)

    def test_keeps_random_text_that_is_not_plausible_persian(self) -> None:
        self.assertFalse(WrongLayoutDetector().analyze("qxzq").should_correct)

    def test_short_words_are_conservative_by_default(self) -> None:
        result = WrongLayoutDetector().analyze("lk")
        self.assertEqual(result.persian, "من")
        self.assertFalse(result.should_correct)

    def test_user_overrides(self) -> None:
        detector = WrongLayoutDetector(
            DetectionConfig(always_correct=("lk",), never_correct=("sghl",))
        )
        self.assertTrue(detector.analyze("lk").should_correct)
        self.assertFalse(detector.analyze("sghl").should_correct)


class UpdateTests(unittest.TestCase):
    def test_version_comparison(self) -> None:
        self.assertTrue(
            is_newer(
                "0.1.0",
                UpdateManifest(
                    version="0.2.0",
                    installer_url="https://example.invalid/app.exe",
                    sha256="a" * 64,
                ),
            )
        )
        self.assertFalse(
            is_newer(
                "0.2.0",
                UpdateManifest(
                    version="0.2.0",
                    installer_url="https://example.invalid/app.exe",
                    sha256="a" * 64,
                ),
            )
        )


if __name__ == "__main__":
    unittest.main()
