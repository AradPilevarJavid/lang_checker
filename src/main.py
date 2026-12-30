# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import argparse
import logging
import platform
import sys
from pathlib import Path

from lang_checker.config import load_config
from lang_checker.detector import WrongLayoutDetector
from lang_checker.updates import UpdateCoordinator
from lang_checker.version import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Correct English-key Persian words system-wide on Windows."
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="Path to a JSON configuration file (defaults to ./config.json if present).",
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
        "--stdin",
        action="store_true",
        help="Linux/development convenience: classify whitespace-separated stdin.",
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


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        config = load_config(args.config)
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    detector = WrongLayoutDetector(config.detection)

    if args.check:
        print(describe_word(detector, args.check))
        return 0
    if args.stdin:
        return run_stdin(detector)

    if platform.system() != "Windows":
        print(
            "The global hook is a Windows deployment feature. "
            "Use --check WORD or --stdin for Linux development/testing.",
            file=sys.stderr,
        )
        return 2

    from lang_checker.windows import WindowsKeyboardCorrector

    corrector = WindowsKeyboardCorrector(detector, config.windows)
    updater = UpdateCoordinator(
        current_version=__version__,
        config=config.updates,
        on_install=corrector.stop,
        logger=logging.info,
    )
    try:
        corrector.run(on_ready=updater.start)
    except KeyboardInterrupt:
        logging.info("Stopping.")
    finally:
        updater.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
