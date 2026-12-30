# Repository Guidelines

after each task, if the tests pass make a commit. if the commit is complex feel free to read the git-authoring skill.

## Agent Skills

The `appknack` skill from <https://github.com/aarmn/appknack> is installed for this
project in `.agents/skills/appknack/` (linked from `.claude/skills/appknack`) and
locked in `skills-lock.json`. Load it with the `skill` tool for release,
packaging, CI, README, and repository-audit work. Follow its checklists where
they fit this repository; do not add `just` or other tools that this project
does not use.

Ask before pushing tags, publishing releases, or making other outward-facing
changes, unless the user already asked for that action.

## Project Structure & Module Organization

`src/main.py` is the CLI entry point. The `src/lang_checker/` package separates
configuration (`config.py`), English-key to Persian mapping (`mapping.py`), word
classification (`detector.py`), the shared engine/service/backend contract
(`engine.py`, `service.py`, `backend.py`, `backends.py`, `errors.py`,
`single_instance.py`), platform backends (`windows.py`, experimental
`linux_x11.py` and `macos.py`), onboarding helpers (`diagnostics.py`,
`startup.py`), the signed-update coordinator (`updates.py`), and generated
release metadata (`release_info.py`, `version.py`). `ARCHITECTURE.md` describes
the layers, platform limitations, and GUI integration plan.

Tests live in `tests/test_detector.py` (mapping, detector, updater),
`tests/test_architecture.py` (engine, service, backend selection, config,
startup, diagnostics), `tests/test_platforms.py` (platform helper and
unavailable-backend paths), and `tests/test_packaging.py` (installer, workflows,
PyInstaller spec, config).
`config.example.json` documents configurable thresholds, shortcuts, and update
settings. `README.md` covers installation, releases, and platform limitations.
`PRIVACY.md`, `NOTICE`, `THIRD_PARTY_NOTICES.md`, `licenses/`, and
`sbom/runtime.cdx.json` cover privacy, licensing, and the runtime SBOM.

Packaging and release helpers live in `packaging/`: `build.ps1`, `installer.iss`,
`install_inno.ps1`, `build_linux.sh`, `build_macos.sh`, `lang_checker.spec`,
`prepare_release.py`, `verify_release.py`, `check_licenses.py`,
`check_build_licenses.py`, `check_sbom.py`, and `linux/` (desktop entry, icons,
and `nfpm.yaml`). Windows builds the signed Inno installer. Linux builds `.deb`,
`.rpm`, and AppImage with `langchecker` under `/usr/bin`; macOS builds arm64 and
x86_64 DMGs containing the `LangChecker` command. Linux X11 and macOS now include experimental native backends; global capture on
Wayland is unsupported, and Linux/macOS packages still expose manual CLI use on
every platform. See `ARCHITECTURE.md` and `README.md` for validation limits.

## Build, Test, and Development Commands

Runtime dependency: `wordfreq==3.1.1`, pinned in `pyproject.toml`,
`requirements.txt`, and `uv.lock`. Python 3.11 or newer is required. From the
repository root:

```bash
uv sync --frozen
uv run --frozen python src/main.py --check sghl
uv run --frozen python src/main.py --stdin
uv run --frozen python src/main.py --version
uv run --frozen python src/main.py --doctor
uv run --frozen python -m unittest discover -s tests -v
uv run --frozen python packaging/check_licenses.py
uv run --frozen python packaging/check_sbom.py
```

The first command installs locked dependencies, the next two classify words, the
third prints the version, and the last three run the tests and license/SBOM
checks. To start the global hook on Windows, install English and Persian
(Standard) keyboard layouts and run `python src\main.py`. Pass
`--config path/to/config.json` to test custom settings.

CI runs the same checks on Linux, Windows, and macOS for Python 3.11, 3.12, and
3.14, plus package jobs that build and verify the unsigned Windows installer,
Linux `.deb`/`.rpm`/AppImage, and macOS DMGs (`packaging/build_linux.sh` and
`packaging/build_macos.sh`). Build tooling is pinned in the `build` dependency
group.

## Coding Style & Naming Conventions

Use the existing Python style: four-space indentation, type hints for public
functions, `snake_case` for functions and modules, and `PascalCase` for classes.
Keep detector and updater logic independent of live Windows input so it remains
testable on Linux. Include the existing SPDX copyright headers on new source
files. No formatter or linter is configured; keep imports organized and follow
the surrounding layout.

## Testing Guidelines

Use the standard-library `unittest` framework. Name test files `test_*.py`, test
methods `test_*`, and group related behavior in `unittest.TestCase` classes. Add
mapping and detector cases for new key sequences, thresholds, or overrides, and
packaging cases for installer, workflow, or config changes. Run the full suite
with the command above before opening a pull request. No coverage threshold is
configured.

## Release Process

The authoritative version is `[project].version` in `pyproject.toml`; run
`uv lock` after changing it. Never edit `src/lang_checker/release_info.py` by
hand; `packaging/prepare_release.py` regenerates it during a release build
(non-Windows builds pass `--allow-empty-thumbprints` because update trust anchors
are used only by the Windows updater).

`.github/workflows/release.yml` runs on a pushed `vMAJOR.MINOR.PATCH` tag that
matches `pyproject.toml` and points to a commit on `master`. It runs CI, builds
and signs the installer on Windows with `packaging/build.ps1`, builds Linux
`.deb`/`.rpm`/AppImage with `packaging/build_linux.sh`, builds arm64 and x86_64
macOS DMGs with `packaging/build_macos.sh`, verifies the manifest and
Authenticode signature, creates `SHA256SUMS`, and publishes the GitHub Release
with `LangChecker-<version>-setup.exe`, `LangChecker-<version>-linux-amd64.deb`,
`LangChecker-<version>-linux-x86_64.rpm`,
`LangChecker-<version>-linux-x86_64.AppImage`,
`LangChecker-<version>-macOS-arm64.dmg`, `LangChecker-<version>-macOS-x86_64.dmg`,
`update.json`, `runtime.cdx.json`, and `SHA256SUMS`.

The `release` GitHub environment must contain these secrets:
`LANG_CHECKER_SIGNING_PFX_BASE64`, `LANG_CHECKER_SIGNING_PFX_PASSWORD`,
`LANG_CHECKER_SIGN_CERT_THUMBPRINT`, and `LANG_CHECKER_CERT_THUMBPRINTS`. The
signing certificate must be trusted, unexpired, and have the subject
`CN=Lang Checker`. Do not release until the tagged CI run is green and signing
secrets are configured. Never commit certificates, PFX files, passwords, or
private keys.

For a local Windows build, install `uv` 0.14.0 and Inno Setup 6.7.4, set
`LANG_CHECKER_CERT_THUMBPRINTS`, `LANG_CHECKER_SIGNTOOL`,
`LANG_CHECKER_SIGN_CERT_THUMBPRINT`, and `LANG_CHECKER_TIMESTAMP_URL`, then run
`.\packaging\build.ps1`. For a local Linux build run `./packaging/build_linux.sh`;
for a local macOS build run `./packaging/build_macos.sh`.

## Commit & Pull Request Guidelines

Use a concise, descriptive subject in the imperative mood, such as
`Add detector case for short words`. In pull requests, describe the behavior
changed, include the test command and result, and link any relevant issue. For
Windows hook changes, explain how input and layout switching were checked;
include screenshots only when visible behavior matters.

## Configuration & Privacy

Copy `config.example.json` to `config.json` for local settings; it is ignored by
git. Avoid committing personal word lists, typed-word logs, or secrets. Keep
verbose logging opt-in because it records candidate words. Normal mode reports
corrections without recording the words. Update trust anchors come from embedded
release metadata and must not be overridden in `config.json`.
