# Persian Wrong-Layout Corrector

A Python utility that watches keyboard input and corrects Persian words
accidentally typed while an English keyboard layout is active. For example,
`sghl` is replaced with `سلام`.

The Windows shipping path uses a native Win32 `WH_KEYBOARD_LL` hook and
`SendInput`. Linux X11 and macOS now have opt-in native backends built on the
same service, engine, and configuration model; they are **experimental** and not
yet live-validated across desktop environments or macOS hardware. Global
capture on Wayland is deliberately unsupported. Manual detection and
correction work on every platform.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the shared layers, backend contract,
platform limitations, and GUI integration plan. See [PRIVACY.md](PRIVACY.md) for
what each backend reads and how updates work.

## Platform support

| Platform | Automatic correction | Notes |
| --- | --- | --- |
| Windows | Supported shipping path | Win32 low-level keyboard hook and `SendInput`; requires Persian (Standard) and English layouts. |
| Linux X11 | Experimental | Requires `libX11`, `libXtst`, an X11 `DISPLAY`, and English/Persian XKB layouts. XRecord cannot swallow the original boundary key, so correction deletes/reinserts and can race with very fast typing. |
| Linux Wayland | Not supported for automatic capture | This includes KDE Plasma, GNOME, and Hyprland Wayland sessions. Use `--check`, `--stdin`, or `--correct`; `--doctor` explains the limitation. |
| macOS | Experimental | Requires Accessibility permission and an enabled Persian input source. Uses `CGEventTap`, Text Input Sources, and Unicode injection. Validate on your macOS version and hardware before relying on it. |

Controls: **Ctrl+Alt+F11** pauses or resumes correction; **Ctrl+Alt+F12** exits
on Windows, Linux X11, and macOS. On X11 and macOS the pause/exit keys are
observed by the backend and may still reach the focused application; the Windows
hook suppresses them.

## Quick start from source

Python 3.11 or newer and [uv](https://docs.astral.sh/uv/) are recommended; the
runtime dependency is `wordfreq==3.1.1`.

```bash
uv sync --frozen
uv run --frozen python src/main.py --doctor
uv run --frozen python src/main.py --check sghl
uv run --frozen python src/main.py --correct sghl
```

`--doctor` reports the detected platform/session, keyboard layouts, required
libraries or permissions, and actionable next steps. `--check` and `--correct`
do not start a keyboard hook or require display access.

To start automatic correction from source:

```bash
uv run --frozen python src/main.py --backend auto
```

`--backend` accepts `auto`, `windows`, `x11`, `macos`, or `none`. `none`
selects manual-only operation: in the CLI it prints guidance and exits, while a
programmatic `CorrectionService` has no backend and still supports manual
correction and classification. `--verbose` logs candidate words and decisions;
normal mode never logs typed words.

Configuration lookup checks `config.json` in the current directory, then a
per-user location (`%LOCALAPPDATA%\LangChecker\config.json` on Windows,
`~/.config/lang-checker/config.json` on Linux, and
`~/Library/Application Support/LangChecker/config.json` on macOS). Pass
`--config path/to/config.json` to select an explicit file. Copy
`config.example.json` as a starting point.

### Start at login

```bash
uv run --frozen python src/main.py --startup status
uv run --frozen python src/main.py --startup enable
uv run --frozen python src/main.py --startup disable
```

This registers the current launch command as a Windows HKCU Run value, an XDG
autostart desktop entry, or a macOS LaunchAgent plist. The installer also offers
an unchecked-at-install startup task using the same Windows Run value. Startup
registration stores only the launch command, not configuration or keystrokes.

### Windows installation

Install **Persian (Standard)** and English keyboard layouts in Windows first,
and configure the same switching shortcut in both Windows and this program.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python src\main.py --doctor
python src\main.py
```

Run `--doctor` before the first hook start to confirm both layouts, the
configured shortcut, and the backend choice.

### Linux X11 prerequisites

The automatic backend is limited to X11. Install the X11 test library and
ensure `setxkbmap`/XKB layouts are available. On Debian/Ubuntu:

```bash
sudo apt-get install libx11-6 libxtst6
```

Then run `langchecker --doctor` (or `python src/main.py --doctor`) from an X11
session. The backend looks for an English XKB layout (`us`, `gb`, `au`, `ca`,
`nz`, or `ie`) and a Persian layout (`ir` or `fa`). Use X11 session types such
as `x11` in `$XDG_SESSION_TYPE` or a `DISPLAY` with no Wayland session type.
Wayland sessions are rejected with actionable diagnostics instead of a partial
hook.

### macOS permissions

Automatic correction needs Accessibility permission in **System Settings >
Privacy & Security > Accessibility** and an enabled Persian input source. Run
`LangChecker --doctor` from the installed command or `python src/main.py
--doctor` from source. The backend can prompt once for Accessibility permission;
if permission is denied, start fails with instructions to grant it and retry.

## How correction works

The shared engine builds one candidate word from physical keys while the active
layout is English. On a word boundary it:

1. Maps physical English keys to the standard Windows Persian layout.
2. Uses `wordfreq` scores to require unlikely English and plausible Persian.
3. Rewrites the current word and leaves the newly selected Persian layout
   active.

Only the current word is rewritten. Backspace edits the internal word buffer;
navigation, shortcuts, and other non-word keys discard it. Boundaries are kept
to whitespace because several US punctuation keys produce Persian letters
(`;` -> `ک`, `'` -> `گ`, `,` -> `و`).

The Windows and macOS backends suppress the original boundary key before
rewriting. The X11 `XRecord` backend is observe-only, so it waits briefly for the
boundary key to reach the application, deletes the word plus boundary, switches
layout, injects Persian text, and reinserts the boundary; fast typing during that
window can race.

## Configuration

`config.example.json` documents every setting. Supported sections are
`detection`, `windows`, `linux`, `macos`, and `updates`:

- `detection`: word-length threshold, maximum buffer, layout-switch hotkey,
  `always_correct`, `never_correct`, and per-platform validation controls.
- `windows`: `switch_hotkey`, `boundary_keys`, and `require_english_layout`.
- `linux`: `switch_hotkey`, `boundary_keys`, and `require_english_layout`.
- `macos`: `boundary_keys`, `require_english_layout`, and optional
  `persian_input_source_id`.
- `updates`: Windows installer update checks, interval, manifest URL, and
  enable/disable. Publisher subjects and certificate thumbprints are embedded
  release metadata and cannot be overridden in user configuration.

Supported shortcut components are `alt`, `shift`, `ctrl`, `win`, and `space`;
common values include `alt+shift`, `ctrl+shift`, and `win+space`.

The conservative default skips words shorter than three keys. Add specific
short words to `always_correct`, or known technical terms/usernames to
`never_correct`. Classify a word without installing a hook:

```bash
uv run --frozen python src/main.py --check sghl
uv run --frozen python src/main.py --correct sghl
printf 'sghl\n' | uv run --frozen python src/main.py --stdin
```

## Programmatic service API

A future GUI or tray application should use `CorrectionService` instead of
starting a backend directly:

```python
from lang_checker import BackendCallbacks, CorrectionService, load_config

service = CorrectionService.from_config(
    load_config(),
    callbacks=BackendCallbacks(
        on_correction=lambda original, replacement: print(original, "->", replacement),
        on_state_change=lambda state: print("state:", state),
        on_pause_change=lambda paused: print("paused:", paused),
        on_exit=lambda: print("exit requested"),
    ),
)
service.correct_word("sghl")        # "سلام"
service.correct_text("hello sghl")  # "hello سلام"
service.start()                     # non-blocking
print(service.status())
service.pause()
service.resume()
service.stop()
```

`service.run()` blocks until stop, handles single-instance locking, and always
releases resources. `service.status()` reports backend state, pause state, and
capabilities for UI display. See [ARCHITECTURE.md](ARCHITECTURE.md) for callback
and lifecycle details.

## Windows limitations and safety

- `SendInput` is subject to User Interface Privilege Isolation (UIPI). A
  non-elevated process cannot inject into an elevated application. Run this
  utility at the same integrity level as the target; only elevate it if
  correction inside administrator windows is truly needed.
- Secure desktops (UAC consent UI, sign-in, Ctrl+Alt+Delete) do not accept this
  process's hook/input. Some games and applications using raw input may bypass
  normal hooks or ignore Unicode input.
- Password fields are not reliably identifiable from a global low-level hook.
  Pause/exit the utility before entering secrets if global capture is
  unacceptable in your threat model.
- Keyboard hooks and synthesized input can trigger endpoint-security or
  antivirus heuristics. Code signing and transparent deployment help; do not
  attempt to evade security products.
- The low-level hook intentionally ignores events marked as injected, preventing
  its own backspaces and Unicode input from feeding back into detection.
- Switching assumes the configured shortcut cycles from English to Persian.
  If more than two layouts are enabled, a cycling shortcut such as Alt+Shift
  might select a third layout. Prefer a Windows shortcut that deterministically
  selects Persian, or keep only the two relevant layouts enabled.
- The included mapping targets Windows **Persian (Standard)** (KLID `00050429`),
  not the older Windows **Persian** layout (`00000429`). The two differ on keys
  such as `M` and backslash.
- A per-user single-instance guard rejects a second automatic process while the
  first is running.

## Linux and macOS limitations

- **Linux X11:** Experimental. XRecord cannot suppress original keys, so the
  boundary key reaches the application before the rewrite and the backend uses a
  short delete/reinsert window. Pause/exit hotkeys are also not suppressed.
  Injection uses an unused X11 keycode remapped temporarily to Unicode keysyms;
  applications that ignore synthetic Unicode events cannot be corrected.
- **Wayland:** No global capture. The project does not install root input
  daemons, `uinput` helpers, or compositor-specific extensions. KDE Plasma
  Wayland, GNOME Wayland, and Hyprland are explicitly unsupported for automatic
  correction; manual commands and the service API still work.
- **macOS:** Experimental and not live-validated in CI. It relies on
  Accessibility permission, Quartz event taps, and Text Input Sources. The
  physical key table covers the mapped English keys; non-US physical keyboards
  or custom layouts may need validation. Custom Persian input source identifiers
  can be pinned in config.
- The shared mapping matches the standard Windows Persian layout. Linux and
  macOS Persian input sources differ in some places and must be validated before
  claiming full parity.
- Native backends are dynamic ecosystem code: test with `--doctor` and a small
  amount of scratch text before relying on them.

## Build release packages

The end-user Windows distribution is a native Windows executable, not a Docker
container. Docker is useful for reproducible build jobs, but it cannot provide
the interactive desktop session required by the global Win32 keyboard hook and
`SendInput`.

### Windows

Install `uv` 0.14.0 and Inno Setup 6.7.4 on a Windows build machine, then run:

```powershell
$env:LANG_CHECKER_CERT_THUMBPRINTS = "YOUR-40-HEX-SHA1-THUMBPRINT"
$env:LANG_CHECKER_SIGNTOOL = "C:\Program Files (x86)\Windows Kits\10\bin\<sdk>\x64\signtool.exe"
$env:LANG_CHECKER_SIGN_CERT_THUMBPRINT = "YOUR-40-HEX-SHA1-SIGNING-CERT-THUMBPRINT"
$env:LANG_CHECKER_TIMESTAMP_URL = "https://timestamp.digicert.com"
.\packaging\build.ps1
```

`packaging\build.ps1` reads the authoritative version from `pyproject.toml`,
generates the bundled runtime release policy, builds `dist\LangChecker.exe`,
invokes Inno Setup with the same version, signs the final installer, and writes:

- `dist\release\LangChecker-<version>-setup.exe`
- `dist\release\update.json`
- `dist\release\runtime.cdx.json`

The manifest contains the final signed installer's SHA-256 and the GitHub
`releases/latest/download` URL used by the installed application. The installer
places the application under the user's local application data directory,
creates a Start Menu shortcut, offers an optional desktop shortcut, and offers
startup-at-sign-in unchecked by default using the HKCU Run value. The installer
registers normally in Windows installed-apps/programs and uses the same AppId
and directory for safe in-place upgrades. Uninstall removes the executable and
installer-created shortcuts while preserving user-created files such as
`config.json`.

The build fails before producing release artifacts if certificate thumbprints,
`signtool.exe`, a signing certificate thumbprint, or a timestamp URL are not
configured. `LANG_CHECKER_CERT_THUMBPRINTS` is the allowlist baked into the
released application; it must include the certificate used to sign the
installer. `LANG_CHECKER_SIGN_CERT_THUMBPRINT` selects the certificate from the
Windows certificate store. They may be the same value, but are separate
settings so certificate rotation can be reviewed explicitly.

### Linux

On a Linux x86_64 or arm64 build machine with `uv`, `curl`, `tar`, and
`sha256sum`, run:

```bash
./packaging/build_linux.sh
```

The script generates release metadata from `pyproject.toml`, builds and
verifies the PyInstaller executable, and writes:

- `dist/release/LangChecker-<version>-linux-amd64.deb` (or `arm64.deb`)
- `dist/release/LangChecker-<version>-linux-x86_64.rpm` (or `aarch64.rpm`)
- `dist/release/LangChecker-<version>-linux-x86_64.AppImage` (or `aarch64.AppImage`)

It downloads pinned copies of `nfpm`, `appimagetool`, and the AppImage runtime
into `.build-tools/` and verifies their SHA-256 hashes. These packages install
`langchecker` under `/usr/bin` (or inside the AppImage) and include the desktop
entry, icon, license notices, and SBOM. They expose the manual command-line
detector and the experimental X11 automatic backend (subject to the limitations
above); they do not install X11 libraries or require Wayland support.

### macOS

On an arm64 or x86_64 Mac with `uv`, run:

```bash
./packaging/build_macos.sh
```

The script builds and verifies the PyInstaller executable and writes:

- `dist/release/LangChecker-<version>-macOS-arm64.dmg`
- `dist/release/LangChecker-<version>-macOS-x86_64.dmg`

The disk image contains the `LangChecker` binary, install notes, license
notices, and the SBOM. The binary exposes the manual command-line detector and
the experimental native macOS automatic backend. Accessibility permission and a
Persian input source are required for automatic correction; see the install
notes in the disk image.

### Future release procedure

`.github\workflows\ci.yml` runs the unit tests, CLI checks, environment
diagnostics, dependency check, and platform import checks on pushes to `master`
and pull requests. It tests Python 3.11, 3.12, and 3.14 on Linux, Windows, and
macOS, then builds and verifies unsigned packages on Windows, Linux, and macOS.
The release workflow runs the same checks for the tagged source before the
release jobs start.

Release automation is defined in `.github\workflows\release.yml`. A push of a tag
matching `vMAJOR.MINOR.PATCH` starts the release jobs for Windows, Linux, and
macOS. The workflow also supports manually rerunning an existing tag with
`workflow_dispatch`; it always checks out that tag and validates it against
`[project].version` in `pyproject.toml`.

Configure these GitHub Actions **environment secrets** in the `release`
environment:

- `LANG_CHECKER_SIGNING_PFX_BASE64`: base64-encoded PFX containing the private
  Authenticode signing key.
- `LANG_CHECKER_SIGNING_PFX_PASSWORD`: password for that PFX.
- `LANG_CHECKER_SIGN_CERT_THUMBPRINT`: normalized SHA-1 thumbprint selected for
  signing.
- `LANG_CHECKER_CERT_THUMBPRINTS`: semicolon- or comma-separated allowlist
  embedded into the release and enforced by the updater.

The PFX and password exist only as masked workflow secrets and an ephemeral
runner file/certificate-store entry. They are never committed. Rotate a
certificate by updating the environment secrets and allowlist; no updater
source change is required. The workflow requires the selected signing
thumbprint to be in the allowlist.

For a future release:

1. Change `[project].version` in `pyproject.toml` and run `uv lock`.
2. Commit and push the version change.
3. Create and push the matching tag, for example `git tag v0.3.0; git push origin v0.3.0`.
4. The validation job checks the tag, version, and that the tag is on `master`.
5. The Windows job checks out that tag, installs Python/Inno Setup, imports the
   signing PFX, locates the Windows SDK `signtool.exe`, and runs
   `packaging\build.ps1`. It builds, signs, and verifies the installer and
   update manifest.
6. The Linux job builds and verifies the `.deb`, `.rpm`, and AppImage. The
   macOS jobs build and verify DMGs for arm64 and x86_64.
7. The publish job checks all expected assets, verifies the update manifest,
   creates `SHA256SUMS`, and creates the GitHub Release for the exact tag with
   the installer, Linux packages, macOS disk images, `update.json`,
   `runtime.cdx.json`, and `SHA256SUMS`.
8. Test the published release from an older installed version. The running
   application uses `releases/latest/download/update.json`, so the published
   release must be the repository's latest release and the asset names must
   not be changed.

The generated `src\lang_checker\release_info.py` is a build artifact. Do not
edit its version manually; the build regenerates it from `pyproject.toml`.
Do not add publisher subjects or certificate thumbprints to `config.json`;
those trust anchors are release metadata embedded in the executable. User
configuration should only control whether checks are enabled, their interval,
and the manifest channel.

Packaging hides the Python source from normal users, but it is not a security
boundary. Release installers should be Authenticode-signed before publishing.

## Updates

Updates are a Windows installer feature. The helper functions in
`lang_checker.updates` support a release manifest containing:

```json
{
  "version": "0.3.0",
  "installer_url": "https://example.invalid/releases/LangChecker-0.3.0-setup.exe",
  "sha256": "64-character-sha256-digest"
}
```

The manifest and installer must be served over HTTPS. The downloaded installer
is checksum-verified and then validated with Windows Authenticode before it can
be launched. The updater requires a valid Windows trust-chain result and an
exact signer subject of `CN=Lang Checker`; it rejects unsigned, invalid,
untrusted, expired, and differently signed installers. An optional certificate
thumbprint allowlist is required as an additional publisher pin; an empty
allowlist fails closed.

Release prerequisites:

- Obtain an Authenticode code-signing certificate whose subject is exactly the
  configured publisher subject.
- Set the certificate's normalized SHA-1 thumbprint in
  `LANG_CHECKER_CERT_THUMBPRINTS` before building the release. The build embeds
  it in the application as a deliberate trust anchor; the development default
  is empty and rejects updates.
- Sign the final installer after building it, for example with Microsoft's
  `signtool.exe`, using a certificate-backed key and a timestamp authority.
- Publish the signed installer and its SHA-256 digest only after signing.
- Keep the publisher subject stable. If the certificate is renewed with a new
  thumbprint, update the controlled thumbprint allowlist as part of a reviewed
  release before publishing it.

Certificate signing does not make Python packaging irreversible or prevent
reverse engineering; it authenticates the release publisher and protects the
update installation boundary. Keep the update prompt user-controlled and do
not silently replace a running keyboard-hook process.

The updater is intentionally separate from the hook callback. On Windows, the
application starts a daemon update coordinator at launch. It checks the
configured manifest immediately and then at the configured interval (default:
24 hours). When a newer release is found, a Windows confirmation dialog is
shown. Only an explicit Yes downloads the installer; after verification, a
second confirmation closes the hook, launches the installer, and lets the
installer's existing post-install action start the new application. Declining,
unavailable updates, network errors, malformed manifests, failed downloads,
failed verification, or installer launch errors leave the current application
running. Linux and macOS builds do not run this Windows installer updater;
update them through their package/image or build process.

The default manifest endpoint is the project's GitHub release download URL. Set
`updates.manifest_url` to another HTTPS manifest endpoint when using a different
release channel. Set `updates.enabled` to `false` (or clear the URL) to disable
checks. Update work runs on a daemon thread and never runs in the low-level
keyboard-hook callback.

## License and dependencies

The original Lang Checker code is licensed under the [Apache License 2.0](LICENSE).
[NOTICE](NOTICE) credits the original developer, Arad Pilevar. Bundled Python
packages, language datasets, the Python runtime, and installer components retain
their own licenses. [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) lists the
resolved versions and required attributions; the complete texts are in
[`licenses/`](licenses/). In particular, `wordfreq` language data is separately
licensed and is not covered by the project's Apache license.

`uv.lock` pins cross-platform runtime and build dependencies with package
hashes. `sbom/runtime.cdx.json` records the resolved runtime components in
CycloneDX format. CI checks the locked inventory, copied license texts, SBOM,
vulnerabilities, tests, and Windows installer contents before a release can run.
