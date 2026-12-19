# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

import unittest
from io import BytesIO
from datetime import datetime, timedelta, timezone
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lang_checker.config import DetectionConfig, WindowsConfig
from lang_checker.detector import WrongLayoutDetector
from lang_checker.mapping import translate_english_keys
from lang_checker.updates import (
    AuthenticodeSignature,
    UpdateCheckResult,
    UpdateCoordinator,
    UpdateManifest,
    VerifiedInstaller,
    download_installer,
    is_newer,
    load_manifest,
    verify_authenticode_signature,
)
from lang_checker.config import UpdateConfig
from wordfreq import _wf_cache, zipf_frequency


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

    def test_wordfreq_query_cache_is_cleared(self) -> None:
        zipf_frequency("privatecandidate", "en")
        self.assertGreater(len(_wf_cache), 0)
        WrongLayoutDetector().analyze("sghl")
        self.assertEqual(len(_wf_cache), 0)


class ConfigurationTests(unittest.TestCase):
    def test_rejects_invalid_thresholds_and_shortcuts(self) -> None:
        with self.assertRaises(ValueError):
            DetectionConfig(maximum_length=2, minimum_length=3)
        with self.assertRaises(ValueError):
            DetectionConfig(minimum_persian_zipf=float("nan"))
        with self.assertRaises(ValueError):
            WindowsConfig(switch_hotkey="ctrl+ctrl")
        with self.assertRaises(ValueError):
            UpdateConfig(manifest_url="http://example.invalid/update.json")


class UpdateTests(unittest.TestCase):
    def test_download_does_not_delete_preexisting_target(self) -> None:
        class Response(BytesIO):
            def geturl(self) -> str:
                return "https://example.invalid/installer.exe"

        manifest = UpdateManifest(
            "1.0.0", "https://example.invalid/installer.exe", "a" * 64
        )
        with TemporaryDirectory() as directory:
            target = Path(directory) / "LangChecker-update.exe"
            target.write_bytes(b"existing")
            with patch("lang_checker.updates.urlopen", return_value=Response(b"new")):
                with self.assertRaises(FileExistsError):
                    download_installer(manifest, directory=Path(directory))
            self.assertEqual(target.read_bytes(), b"existing")

    def test_manifest_rejects_http_redirect_and_oversize_response(self) -> None:
        class Response(BytesIO):
            def __init__(self, payload: bytes, url: str) -> None:
                super().__init__(payload)
                self.url = url

            def geturl(self) -> str:
                return self.url

        with patch("lang_checker.updates.urlopen", return_value=Response(b"{}", "http://example.invalid/m")):
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                load_manifest("https://example.invalid/m")
        with patch("lang_checker.updates.MAX_MANIFEST_BYTES", 4), patch(
            "lang_checker.updates.urlopen",
            return_value=Response(b"12345", "https://example.invalid/m"),
        ):
            with self.assertRaisesRegex(ValueError, "too large"):
                load_manifest("https://example.invalid/m")

    def _signature_runner(
        self,
        status: str,
        subject: str = "CN=Lang Checker",
        *,
        expired: bool = False,
    ):
        now = datetime.now(timezone.utc)
        not_before = now - timedelta(days=365)
        not_after = now - timedelta(days=1) if expired else now + timedelta(days=365)
        payload = (
            '{"Status":"'
            + status
            + '","Subject":"'
            + subject
            + '","Thumbprint":"ABC123","NotBefore":"'
            + not_before.isoformat()
            + '","NotAfter":"'
            + not_after.isoformat()
            + '"}'
        )
        return lambda command: CompletedProcess(command, 0, payload, "")

    def test_accepts_valid_expected_publisher(self) -> None:
        with TemporaryDirectory() as directory:
            installer = Path(directory) / "installer.exe"
            installer.write_bytes(b"installer")
            signature = verify_authenticode_signature(
                installer,
                allowed_thumbprints=frozenset({"ABC123"}),
                runner=self._signature_runner("Valid"),
            )
        self.assertEqual(signature.subject, "CN=Lang Checker")

    def test_rejects_invalid_signature(self) -> None:
        with TemporaryDirectory() as directory:
            installer = Path(directory) / "installer.exe"
            installer.write_bytes(b"installer")
            with self.assertRaisesRegex(ValueError, "NotSigned"):
                verify_authenticode_signature(
                    installer,
                    allowed_thumbprints=frozenset({"ABC123"}),
                    runner=self._signature_runner("NotSigned"),
                )

    def test_rejects_wrong_publisher(self) -> None:
        with TemporaryDirectory() as directory:
            installer = Path(directory) / "installer.exe"
            installer.write_bytes(b"installer")
            with self.assertRaisesRegex(ValueError, "does not match"):
                verify_authenticode_signature(
                    installer,
                    allowed_thumbprints=frozenset({"ABC123"}),
                    runner=self._signature_runner("Valid", "CN=Other Publisher"),
                )

    def test_rejects_unapproved_thumbprint(self) -> None:
        with TemporaryDirectory() as directory:
            installer = Path(directory) / "installer.exe"
            installer.write_bytes(b"installer")
            with self.assertRaisesRegex(ValueError, "thumbprint"):
                verify_authenticode_signature(
                    installer,
                    allowed_thumbprints=frozenset({"DEF456"}),
                    runner=self._signature_runner("Valid"),
                )

    def test_rejects_expired_certificate(self) -> None:
        with TemporaryDirectory() as directory:
            installer = Path(directory) / "installer.exe"
            installer.write_bytes(b"installer")
            with self.assertRaisesRegex(ValueError, "validity period"):
                verify_authenticode_signature(
                    installer,
                    allowed_thumbprints=frozenset({"ABC123"}),
                    runner=self._signature_runner("Valid", expired=True),
                )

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

    def test_coordinator_does_nothing_when_no_update_exists(self) -> None:
        prompts: list[str] = []
        coordinator = UpdateCoordinator(
            current_version="0.2.0",
            config=UpdateConfig(manifest_url="https://example.invalid/update.json"),
            on_install=lambda: prompts.append("install"),
            manifest_loader=lambda url: UpdateManifest(
                "0.2.0", "https://example.invalid/app.exe", "a" * 64
            ),
            prompt=lambda title, message, confirm: prompts.append(title) or True,
        )
        self.assertEqual(coordinator.check_once(), UpdateCheckResult(None))
        self.assertEqual(prompts, [])

    def test_coordinator_prompts_then_stops_for_verified_update(self) -> None:
        events: list[str] = []
        manifest = UpdateManifest(
            "0.2.0", "https://example.invalid/app.exe", "a" * 64
        )
        installer = VerifiedInstaller(
            Path("installer.exe"),
            "a" * 64,
            AuthenticodeSignature(
                "Valid", "CN=Lang Checker", "ABC123", "before", "after"
            ),
        )
        coordinator = UpdateCoordinator(
            current_version="0.1.0",
            config=UpdateConfig(
                manifest_url="https://example.invalid/update.json",
            ),
            on_install=lambda: events.append("stop"),
            manifest_loader=lambda url: manifest,
            installer_downloader=lambda *args, **kwargs: installer,
            installer_launcher=lambda *args, **kwargs: events.append("launch"),
            prompt=lambda title, message, confirm: True,
        )
        self.assertTrue(coordinator._offer_update(manifest))
        self.assertEqual(events, ["launch", "stop"])

    def test_coordinator_keeps_running_after_update_failure(self) -> None:
        messages: list[str] = []
        manifest = UpdateManifest(
            "0.2.0", "https://example.invalid/app.exe", "a" * 64
        )
        coordinator = UpdateCoordinator(
            current_version="0.1.0",
            config=UpdateConfig(manifest_url="https://example.invalid/update.json"),
            on_install=lambda: messages.append("stop"),
            installer_downloader=lambda *args, **kwargs: (_ for _ in ()).throw(
                ValueError("verification failed")
            ),
            prompt=lambda title, message, confirm: messages.append(title) or True,
        )
        self.assertFalse(coordinator._offer_update(manifest))
        self.assertEqual(messages, ["Lang Checker update available", "Lang Checker update failed"])


if __name__ == "__main__":
    unittest.main()
