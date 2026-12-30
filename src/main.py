# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from lang_checker.backend import BackendCallbacks
from lang_checker.backends import BACKEND_NAMES
from lang_checker.config import load_config
from lang_checker.detector import WrongLayoutDetector
from lang_checker.diagnostics import diagnose
from lang_checker.engine import CorrectionEngine
from lang_checker.errors import (
    AlreadyRunningError,
    BackendUnavailableError,
    PermissionDeniedError,
)
from lang_checker.service import CorrectionService
from lang_checker.startup import StartupManager
from lang_checker.updates import UpdateCoordinator
from lang_checker.version import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Correct Persian words typed with the English keyboard layout."
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="Path to a JSON configuration file (defaults to ./config.json or the user config file).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"Lang Checker {__version__}",
    )
    parser.add_argument(
        "--check",
        metavar="WORD",
        help="Show how one English-key word is classified, then exit.",
    )
    parser.add_argument(
        "--correct",
        metavar="WORD",
        help="Print the manual correction for one word, then exit.",
    )
    parser.add_argument(
        "--stdin",
        action="store_true",
        help="Classify whitespace-separated words from stdin (development and QA).",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Check the platform, session, keyboard layouts, and permissions.",
    )
    parser.add_argument(
        "--backend",
        choices=BACKEND_NAMES,
        default="auto",
        help="Automatic correction backend (default: auto).",
    )
    parser.add_argument(
        "--startup",
        choices=("status", "enable", "disable"),
        help="Inspect or change start-at-login registration, then exit.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable diagnostic logging. Typed words are only logged in this mode.",
    )
    return parser


def describe_word(detector: WrongLayoutDetector, word: str) -> str:
    result = detector.analyze(word)
    decision = "CORRECT" if result.should_correct else "leave unchanged"
    return (
        f"{word!r} -> {result.persian!r}: {decision} "
        f"(English={result.english_score:.2f}, Persian={result.persian_score:.2f}, "
        f"reason={result.reason})"
    )


def run_stdin(detector: WrongLayoutDetector) -> int:
    print("Development mode: enter English-key words, one line at a time (Ctrl+D to exit).")
    for line in sys.stdin:
        for word in line.split():
            print(describe_word(detector, word))
    return 0


def report_error(message: str) -> None:
    if sys.stderr is not None:
        print(message, file=sys.stderr)
        return
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, message, "Lang Checker", 0x10)


def run_startup(action: str) -> int:
    manager = StartupManager()
    if action == "status":
        print("Startup at login: enabled" if manager.is_enabled() else "Startup at login: disabled")
        return 0
    if action == "enable":
        target = manager.enable()
        print(f"Startup at login enabled: {target}")
        return 0
    manager.disable()
    print("Startup at login disabled")
    return 0


def run_doctor(config_path: Path | None) -> int:
    try:
        config = load_config(config_path)
    except ValueError as exc:
        report_error(f"Configuration error: {exc}")
        return 2
    report = diagnose(config)
    print(report.format())
    return 0 if report.supported else 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    if args.startup:
        return run_startup(args.startup)
    if args.doctor:
        return run_doctor(args.config)

    try:
        config = load_config(args.config)
    except ValueError as exc:
        report_error(f"Configuration error: {exc}")
        return 2
    detector = WrongLayoutDetector(config.detection)
    engine = CorrectionEngine(detector)

    if args.check:
        print(describe_word(detector, args.check))
        return 0
    if args.correct:
        print(engine.correct_word(args.correct))
        return 0
    if args.stdin:
        return run_stdin(detector)

    callbacks = BackendCallbacks(
        on_state_change=lambda state: logging.debug("Backend state: %s", state.value),
        on_exit=lambda: logging.info("Exit requested"),
    )
    try:
        service = CorrectionService.from_config(
            config,
            backend=args.backend,
            callbacks=callbacks,
        )
    except (BackendUnavailableError, PermissionDeniedError) as exc:
        message = str(exc)
        if isinstance(exc, PermissionDeniedError) and exc.hint:
            message = f"{message}\n{exc.hint}"
        report_error(message)
        report_error("Run with --doctor for environment details.")
        return 2

    if service.backend is None:
        print(
            "No automatic backend selected (--backend none). "
            "Use --check, --correct, or --stdin for manual operations."
        )
        return 0

    updater = None
    if sys.platform == "win32" and config.updates.enabled:
        updater = UpdateCoordinator(
            current_version=__version__,
            config=config.updates,
            on_install=service.stop,
            logger=logging.info,
        )

    def on_ready() -> None:
        if updater is not None:
            updater.start()

    try:
        service.run(on_ready=on_ready)
    except AlreadyRunningError as exc:
        report_error(f"{exc} Close the existing instance before starting another.")
        return 1
    except KeyboardInterrupt:
        logging.info("Stopping.")
    except (BackendUnavailableError, PermissionDeniedError) as exc:
        message = str(exc)
        if isinstance(exc, PermissionDeniedError) and exc.hint:
            message = f"{message}\n{exc.hint}"
        report_error(message)
        report_error("Run with --doctor for environment details.")
        return 2
    finally:
        if updater is not None:
            updater.stop()
        service.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
