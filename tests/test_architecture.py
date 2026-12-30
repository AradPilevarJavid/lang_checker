# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

import json
import os
import plistlib
import plistlib as plist
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lang_checker.backend import (
    BackendCallbacks,
    BackendCapabilities,
    BackendState,
    CorrectionBackend,
)
from lang_checker.backends import backend_choices, resolve_backend_name
from lang_checker.config import (
    AppConfig,
    DetectionConfig,
    LinuxConfig,
    MacOSConfig,
    load_config,
)
from lang_checker.detector import WrongLayoutDetector
from lang_checker.diagnostics import (
    diagnose,
    detect_linux_session,
    parse_xkb_layouts,
)
from lang_checker.engine import CorrectionEngine
from lang_checker.errors import AlreadyRunningError, BackendUnavailableError
from lang_checker.service import CorrectionService
from lang_checker.single_instance import SingleInstance
from lang_checker.startup import StartupManager


class FakeBackend(CorrectionBackend):
    name = "fake"
    capabilities = BackendCapabilities(global_capture=True)

    def __init__(self, callbacks=None):
        super().__init__(callbacks)
        self.events: list[str] = []
        self.ready = False
        self.waiter = None

    def start(self, *, on_ready=None):
        self._transition(BackendState.STARTING)
        self._transition(BackendState.RUNNING)
        self.ready = True
        if on_ready is not None:
            on_ready()
        self.events.append("start")

    def wait(self, timeout=None):
        self.events.append("wait")

    def stop(self, timeout=5.0):
        self._transition(BackendState.STOPPING)
        self._transition(BackendState.STOPPED)
        self.events.append("stop")

    def pause(self):
        if self.state is BackendState.RUNNING:
            self._transition(BackendState.PAUSED)
            self._notify_paused(True)
            self.events.append("pause")

    def resume(self):
        if self.state is BackendState.PAUSED:
            self._transition(BackendState.RUNNING)
            self._notify_paused(False)
            self.events.append("resume")


class EngineTests(unittest.TestCase):
    def test_correct_word_and_text(self):
        engine = CorrectionEngine(WrongLayoutDetector(DetectionConfig()))
        self.assertEqual(engine.correct_word("sghl"), "سلام")
        self.assertEqual(engine.correct_word("hello"), "hello")
        result = engine.plan_text("hello sghl\tmnv")
        self.assertEqual(result.text, "hello سلام\tپدر")
        self.assertEqual(result.replacements, (("sghl", "سلام"), ("mnv", "پدر")))


class ServiceTests(unittest.TestCase):
    def test_lifecycle_and_single_instance(self):
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "instance.lock"
            callbacks = BackendCallbacks(
                on_state_change=lambda state: states.append(state),
                on_pause_change=lambda paused: pauses.append(paused),
            )
            states: list[BackendState] = []
            pauses: list[bool] = []
            backend = FakeBackend(callbacks)
            engine = CorrectionEngine(WrongLayoutDetector())
            first = CorrectionService(
                engine,
                backend,
                single_instance=SingleInstance(lock_path=lock_path),
            )
            ready: list[str] = []
            first.start(on_ready=lambda: ready.append("ready"))
            self.assertEqual(ready, ["ready"])
            self.assertTrue(first.paused is False)
            first.pause()
            self.assertTrue(first.paused)
            first.resume()
            self.assertTrue(backend.state is BackendState.RUNNING)
            second = CorrectionService(
                engine,
                FakeBackend(),
                single_instance=SingleInstance(lock_path=lock_path),
            )
            with self.assertRaises(AlreadyRunningError):
                second.start()
            self.assertEqual(first.correct_text("sghl"), "سلام")
            first.stop()
            self.assertIn(BackendState.PAUSED, states)
            self.assertEqual(pauses, [True, False])
            self.assertEqual(backend.events, ["start", "pause", "resume", "stop"])
            second.start()
            second.stop()
            self.assertEqual(
                second.status().capabilities,
                BackendCapabilities(global_capture=True),
            )

    def test_none_backend_supports_manual_service(self):
        service = CorrectionService.from_config(AppConfig(), backend="none")
        self.assertIsNone(service.backend)
        self.assertEqual(service.status().name, "none")
        self.assertEqual(service.correct_word("sghl"), "سلام")
        with self.assertRaises(BackendUnavailableError):
            service.start()

    def test_start_failure_releases_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "instance.lock"

            class BrokenBackend(FakeBackend):
                def start(self, *, on_ready=None):
                    raise BackendUnavailableError("broken")

            service = CorrectionService(
                CorrectionEngine(WrongLayoutDetector()),
                BrokenBackend(),
                single_instance=SingleInstance(lock_path=lock_path),
            )
            with self.assertRaises(BackendUnavailableError):
                service.start()
            second = CorrectionService(
                CorrectionEngine(WrongLayoutDetector()),
                FakeBackend(),
                single_instance=SingleInstance(lock_path=lock_path),
            )
            second.start()
            second.stop()

    def test_run_calls_start_wait_stop(self):
        backend = FakeBackend()
        service = CorrectionService(
            CorrectionEngine(WrongLayoutDetector()),
            backend,
            single_instance=SingleInstance(lock_path=Path(tempfile.mkdtemp()) / "lock"),
        )
        service.run()
        self.assertEqual(backend.events, ["start", "wait", "stop"])

    def test_from_config_reports_wayland_unavailable(self):
        with self.assertRaises(BackendUnavailableError):
            CorrectionService.from_config(
                AppConfig(),
                system="linux",
                environ={"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0"},
            )


class BackendSelectionTests(unittest.TestCase):
    def test_resolves_platform_backends(self):
        self.assertEqual(resolve_backend_name("auto", system="win32"), "windows")
        self.assertEqual(resolve_backend_name("auto", system="darwin"), "macos")
        self.assertEqual(
            resolve_backend_name(
                "auto",
                system="linux",
                environ={"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"},
            ),
            "x11",
        )
        with self.assertRaises(BackendUnavailableError):
            resolve_backend_name(
                "auto",
                system="linux",
                environ={"XDG_SESSION_TYPE": "wayland"},
            )
        with self.assertRaises(BackendUnavailableError):
            resolve_backend_name(
                "auto", system="linux", environ={"XDG_SESSION_TYPE": "x11"}
            )
        self.assertEqual(resolve_backend_name("none", system="linux"), "none")
        with self.assertRaises(ValueError):
            resolve_backend_name("unknown", system="linux")

    def test_platform_capability_choices(self):
        choices = backend_choices(system="linux", environ={"DISPLAY": ":0"})
        self.assertTrue(choices[0].available)
        self.assertEqual(choices[0].name, "x11")
        wayland = backend_choices(
            system="linux", environ={"WAYLAND_DISPLAY": "wayland-0"}
        )
        self.assertFalse(wayland[0].available)
        self.assertIn("Wayland", wayland[0].reason or "")


class ConfigurationStageTests(unittest.TestCase):
    def test_new_platform_sections_load_and_validate(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(
                json.dumps(
                    {
                        "linux": {"switch_hotkey": "ctrl+alt", "require_english_layout": False},
                        "macos": {
                            "boundary_keys": ["space"],
                            "persian_input_source_id": "com.apple.keylayout.Persian",
                        },
                    }
                ),
                encoding="utf-8",
            )
            config = load_config(path)
        self.assertEqual(config.linux.switch_hotkey, "ctrl+alt")
        self.assertFalse(config.linux.require_english_layout)
        self.assertEqual(config.macos.boundary_keys, ("space",))
        with self.assertRaises(ValueError):
            LinuxConfig(switch_hotkey="ctrl+ctrl")
        with self.assertRaises(ValueError):
            MacOSConfig(boundary_keys=("escape",))
        with self.assertRaises(ValueError):
            MacOSConfig(persian_input_source_id="")


class SingleInstanceTests(unittest.TestCase):
    def test_second_instance_is_rejected_and_release_allows_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "lock"
            name = f"LangCheckerTest-{os.getpid()}-{id(self)}"
            first = SingleInstance(lock_path=path, name=name)
            second = SingleInstance(lock_path=path, name=name)
            first.acquire()
            try:
                with self.assertRaises(AlreadyRunningError):
                    second.acquire()
            finally:
                first.release()
            second.acquire()
            second.release()

    def test_context_manager_releases(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "lock"
            with SingleInstance(lock_path=path, name=f"test-{os.getpid()}"):
                self.assertTrue(SingleInstance(lock_path=path).lock_path == path)
            with SingleInstance(lock_path=path, name=f"test-{os.getpid()}"):
                pass


class StartupTests(unittest.TestCase):
    def test_linux_autostart_desktop_file_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = {"XDG_CONFIG_HOME": str(root / "config")}
            manager = StartupManager(
                command=["/opt/Lang Checker/langchecker", "--quiet"],
                platform_name="linux",
                environ=env,
                home=root,
            )
            self.assertFalse(manager.is_enabled())
            path = Path(manager.enable())
            self.assertTrue(path.is_file())
            self.assertTrue(manager.is_enabled())
            text = path.read_text(encoding="utf-8")
            self.assertIn('Exec="/opt/Lang Checker/langchecker" --quiet', text)
            self.assertIn("X-GNOME-Autostart-enabled=true", text)
            manager.disable()
            self.assertFalse(manager.is_enabled())
            self.assertFalse(path.exists())

    def test_macos_launch_agent_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manager = StartupManager(
                command=["/Applications/LangChecker", "--background"],
                platform_name="darwin",
                environ={},
                home=root,
            )
            self.assertFalse(manager.is_enabled())
            path = Path(manager.enable())
            payload = plistlib.loads(path.read_bytes())
            self.assertEqual(payload["Label"], "com.langchecker.agent")
            self.assertEqual(
                payload["ProgramArguments"],
                ["/Applications/LangChecker", "--background"],
            )
            self.assertTrue(payload["RunAtLoad"])
            self.assertTrue(manager.is_enabled())
            manager.disable()
            self.assertFalse(manager.is_enabled())

    def test_windows_command_quotes_arguments(self):
        manager = StartupManager(
            command=[r"C:\Program Files\LangChecker\LangChecker.exe", "--quiet"],
            platform_name="win32",
        )
        self.assertEqual(
            manager._windows_command(),
            r'"C:\Program Files\LangChecker\LangChecker.exe" --quiet',
        )


class DiagnosticsTests(unittest.TestCase):
    def test_linux_session_detection(self):
        self.assertEqual(detect_linux_session({"XDG_SESSION_TYPE": "x11"}), "x11")
        self.assertEqual(detect_linux_session({"WAYLAND_DISPLAY": "wayland-0"}), "wayland")
        self.assertEqual(
            detect_linux_session({"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-0"}),
            "wayland",
        )
        self.assertEqual(detect_linux_session({}), "unknown")

    def test_xkb_layout_parser(self):
        text = "rules: evdev\nmodel: pc105\nlayout: us,ir\nvariant: ,\n"
        self.assertEqual(parse_xkb_layouts(text), [("us", ""), ("ir", "")])
        self.assertEqual(
            parse_xkb_layouts("layout: gb,us\nvariant: intl,\n"),
            [("gb", "intl"), ("us", "")],
        )

    def test_diagnose_x11_supported_and_actionable_failures(self):
        config = AppConfig()
        report = diagnose(
            config,
            system="linux",
            environ={"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0", "XDG_CURRENT_DESKTOP": "KDE"},
            library_probe=lambda name: f"lib{name}.so",
            layout_probe=lambda env: [("us", ""), ("ir", "")],
        )
        self.assertTrue(report.supported)
        self.assertEqual(report.backend, "x11")
        self.assertEqual(report.session_type, "x11")
        self.assertIn("[OK] English keyboard layout", report.format())

        missing_lib = diagnose(
            config,
            system="linux",
            environ={"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"},
            library_probe=lambda name: None if name == "Xtst" else "libX11.so",
            layout_probe=lambda env: [("us", ""), ("ir", "")],
        )
        self.assertFalse(missing_lib.supported)
        self.assertIn("Xtst", missing_lib.format())

        missing_persian = diagnose(
            config,
            system="linux",
            environ={"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"},
            library_probe=lambda name: "lib",
            layout_probe=lambda env: [("us", "")],
        )
        self.assertFalse(missing_persian.supported)
        self.assertIn("Persian keyboard layout", missing_persian.format())

    def test_diagnose_wayland_and_headless(self):
        wayland = diagnose(
            AppConfig(),
            system="linux",
            environ={"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "Hyprland"},
        )
        self.assertFalse(wayland.supported)
        self.assertEqual(wayland.backend, "none")
        self.assertIn("Wayland", wayland.format())
        headless = diagnose(AppConfig(), system="linux", environ={})
        self.assertFalse(headless.supported)
        self.assertIn("No X11 DISPLAY", headless.format())


if __name__ == "__main__":
    unittest.main()
