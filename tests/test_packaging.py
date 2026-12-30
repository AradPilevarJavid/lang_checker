# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

import json
import os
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
        self.assertIn('Subkey: "Software\\Microsoft\\Windows\\CurrentVersion\\Run"', script)
        self.assertIn('ValueName: "LangChecker"', script)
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

    def test_release_verifier_rejects_empty_installer(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            installer = Path(directory) / "installer.exe"
            installer.write_bytes(b"")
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
        self.assertNotEqual(result.returncode, 0)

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
        for expected in (
            "LangChecker-$env:VERSION-setup.exe",
            "LangChecker-${{ needs.validate.outputs.version }}-setup.exe",
            "LangChecker-${{ needs.validate.outputs.version }}-linux-*.deb",
            "LangChecker-${{ needs.validate.outputs.version }}-linux-*.rpm",
            "LangChecker-${{ needs.validate.outputs.version }}-linux-*.AppImage",
            "LangChecker-${{ needs.validate.outputs.version }}-macOS-${{ matrix.arch }}.dmg",
            "dist/release/runtime.cdx.json",
            "SHA256SUMS",
            "Get-AuthenticodeSignature",
            "Get-FileHash",
        ):
            self.assertIn(expected, workflow)
        self.assertNotIn("--clobber", workflow)

    def test_ci_workflow_builds_all_platforms(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(
            encoding="utf-8"
        )
        for expected in (
            "ubuntu-22.04",
            "macos-15",
            "macos-15-intel",
            "packaging/build_linux.sh",
            "packaging/build_macos.sh",
            "dist/LangChecker.exe",
            "--doctor",
        ):
            self.assertIn(expected, workflow)

    def test_linux_packaging_manifest_covers_desktop_binary_and_docs(self) -> None:
        manifest = (ROOT / "packaging" / "linux" / "nfpm.yaml").read_text(
            encoding="utf-8"
        )
        self.assertIn("name: langchecker", manifest)
        self.assertIn("src: __ROOT__/dist/linux/root/usr/", manifest)
        self.assertIn("type: tree", manifest)
        desktop = (ROOT / "packaging" / "linux" / "langchecker.desktop").read_text(
            encoding="utf-8"
        )
        self.assertIn("Exec=langchecker", desktop)
        self.assertIn("Icon=langchecker", desktop)
        script = (ROOT / "packaging" / "build_linux.sh").read_text(encoding="utf-8")
        self.assertIn("LangChecker-$version-linux-$deb_arch.deb", script)
        self.assertIn("LangChecker-$version-linux-$rpm_arch.rpm", script)
        self.assertIn("LangChecker-$version-linux-$appimage_arch.AppImage", script)
        self.assertIn("packaging/verify_release.py", script)

    def test_macos_packaging_builds_architecture_specific_dmg(self) -> None:
        script = (ROOT / "packaging" / "build_macos.sh").read_text(encoding="utf-8")
        self.assertIn("LangChecker-$version-macOS-$arch.dmg", script)
        self.assertIn("hdiutil create", script)
        self.assertIn("--dmg", script)

    def test_prepare_release_can_generate_non_windows_version_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src" / "lang_checker").mkdir(parents=True)
            (root / "pyproject.toml").write_text(
                '[project]\nversion = "1.2.3"\n', encoding="utf-8"
            )
            env = os.environ.copy()
            env.pop("LANG_CHECKER_CERT_THUMBPRINTS", None)
            strict = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "packaging" / "prepare_release.py"),
                    "prepare",
                    "--root",
                    str(root),
                ],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertNotEqual(strict.returncode, 0)
            allowed = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "packaging" / "prepare_release.py"),
                    "prepare",
                    "--root",
                    str(root),
                    "--allow-empty-thumbprints",
                ],
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            self.assertEqual(allowed.returncode, 0, allowed.stderr)
            self.assertEqual(allowed.stdout.strip(), "1.2.3")
            info = (root / "src" / "lang_checker" / "release_info.py").read_text(
                encoding="utf-8"
            )
            self.assertIn('APP_VERSION = "1.2.3"', info)
            self.assertIn("PUBLISHER_THUMBPRINTS: tuple[str, ...] = ()", info)

    def test_pyinstaller_spec_has_only_application_entrypoint(self) -> None:
        spec = (ROOT / "packaging" / "lang_checker.spec").read_text(encoding="utf-8")
        self.assertIn('src_root / "main.py"', spec)
        self.assertIn('name="LangChecker"', spec)
        self.assertIn("lang_checker.linux_x11", spec)
        self.assertIn("lang_checker.macos", spec)
        self.assertIn("lang_checker.windows", spec)
        self.assertNotIn("tests", spec)
        self.assertNotIn("config.example.json", spec)


if __name__ == "__main__":
    unittest.main()
