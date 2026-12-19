# Repository Guidelines

after each task, if the tests pass make a commit. if the commit is complex feel free to read the git-authoring skill.


## Project Structure & Module Organization

`src/main.py` is the CLI and Windows entry point. The `src/lang_checker/` package separates configuration (`config.py`), English-key to Persian mapping (`mapping.py`), word classification (`detector.py`), and the Win32 keyboard hook (`windows.py`). Detector and mapping tests live in `tests/test_detector.py`. `config.example.json` documents configurable thresholds and keyboard shortcuts; `README.md` covers installation and platform limitations.

## Build, Test, and Development Commands

Install the single runtime dependency with `python -m pip install -r requirements.txt`. There is no build step. From the repository root, run:

```bash
PYTHONPATH=src python src/main.py --check sghl
PYTHONPATH=src python src/main.py --stdin
PYTHONPATH=src python -m unittest discover -s tests
```

The first command classifies one word, the second reads words from standard input, and the third runs the test suite. On Windows, use `python src\main.py` to start the global hook after installing English and Persian (Standard) keyboard layouts. Pass `--config path/to/config.json` to test custom settings.

## Coding Style & Naming Conventions

Follow the existing Python style: four-space indentation, type hints for public functions, `snake_case` for functions and modules, and `PascalCase` for classes. Keep detector logic independent of Windows APIs so it remains testable on Linux. No formatter or linter is configured; keep imports organized and follow the surrounding code's layout.

## Testing Guidelines

Use the standard-library `unittest` framework. Name test files `test_*.py`, test methods `test_*`, and group related behavior in `unittest.TestCase` classes. Add mapping and detector cases for new key sequences, thresholds, or overrides. Run the full suite with the command above before opening a pull request. No coverage threshold is configured.

## Commit & Pull Request Guidelines

The short Git history does not establish a consistent commit format. Use a concise, descriptive subject in the imperative mood, such as `Add detector case for short words`. In pull requests, describe the behavior changed, include the test command and result, and link any relevant issue. For Windows hook changes, explain how input and layout switching were checked; include screenshots only when visible behavior matters.

## Configuration & Privacy

Copy `config.example.json` to `config.json` for local settings. Avoid committing personal word lists or typed-word logs. Keep verbose logging opt-in because it records candidate words.
