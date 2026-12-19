# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lang_checker.config import load_config

ROOT = Path(__file__).parents[1]


class PackagingTests(unittest.TestCase):
    def test_installer_uses_owned_files_and_preserves_user_files(self) -> None:
        script = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
        self.assertIn('Source: "..\\dist\\LangChecker.exe"', script)
        for name in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md", "PRIVACY.md"):
            self.assertIn(f'Source: "..\\{name}"', script)
        self.assertIn('Source: "..\\licenses\\*"', script)
        self.assertIn('Source: "..\\sbom\\runtime.cdx.json"', script)
        self.assertNotIn("Type: filesandordirs", script)
        self.assertIn('Name: "{autodesktop}\\{#AppName}"', script)
        self.assertIn('Name: "{group}\\{#AppName}"', script)
        self.assertIn('Name: "{userstartup}\\{#AppName}"', script)
        self.assertIn('#define AppName "Lang Checker"', script)
        self.assertIn('Flags: unchecked', script)

    def test_windows_package_uses_pyinstaller_one_file_output(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(
            encoding="utf-8"
        )
        build_script = (ROOT / "packaging" / "build.ps1").read_text(encoding="utf-8")
        self.assertIn("--pyinstaller dist/LangChecker.exe", workflow)
        self.assertIn(r"--pyinstaller dist\LangChecker.exe", build_script)

    def test_inno_setup_install_quotes_target_directory(self) -> None:
        script = (ROOT / "packaging" / "install_inno.ps1").read_text(
            encoding="utf-8"
        )
        self.assertIn('"/DIR=`"$target`""', script)

    def test_release_verifier_accepts_installer_without_archive_reader(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            installer = Path(directory) / "installer.exe"
            installer.write_bytes(b"compiled installer")
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "packaging" / "verify_release.py"),
                    "--installer",
                    str(installer),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_example_config_does_not_override_embedded_update_trust(self) -> None:
        config = json.loads(
            (ROOT / "config.example.json").read_text(encoding="utf-8")
        )
        self.assertNotIn("expected_publisher_subject", config["updates"])
        self.assertNotIn("allowed_publisher_thumbprints", config["updates"])

    def test_legacy_trust_config_still_loads_without_being_used(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy-config.json"
            path.write_text(
                json.dumps(
                    {
                        "updates": {
                            "manifest_url": "https://example.invalid/update.json",
                            "expected_publisher_subject": "CN=Untrusted Override",
                            "allowed_publisher_thumbprints": ["BAD"],
                        }
                    }
                ),
                encoding="utf-8",
            )
            config = load_config(path)
        self.assertEqual(config.updates.expected_publisher_subject, "CN=Untrusted Override")

    def test_release_workflow_publishes_expected_assets(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("LangChecker-$env:VERSION-setup.exe", workflow)
        self.assertIn("dist\\release\\update.json", workflow)
        self.assertIn("dist\\release\\runtime.cdx.json", workflow)
        self.assertIn("Get-AuthenticodeSignature", workflow)
        self.assertIn("Get-FileHash", workflow)
        self.assertNotIn("--clobber", workflow)

    def test_pyinstaller_spec_has_only_application_entrypoint(self) -> None:
        spec = (ROOT / "packaging" / "lang_checker.spec").read_text(encoding="utf-8")
        self.assertIn('src_root / "main.py"', spec)
        self.assertIn('name="LangChecker"', spec)
        self.assertNotIn("tests", spec)
        self.assertNotIn("config.example.json", spec)


if __name__ == "__main__":
    unittest.main()
