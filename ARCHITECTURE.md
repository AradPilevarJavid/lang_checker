# Lang Checker architecture

Lang Checker keeps one detection engine and one lifecycle model for every
interface. The CLI is currently the only presentation layer. A future GUI or
system-tray application should call `CorrectionService` and render its state;
it should not reimplement detection, correction, permissions, startup, or update
logic.

## Layers

| Layer | Modules | Responsibility |
| --- | --- | --- |
| Mapping and detection | `mapping.py`, `detector.py`, `engine.py` | Pure, platform-independent conversion of English physical key labels to Persian text and word classification. `CorrectionEngine` provides manual word/text correction. |
| Backend contract | `backend.py` | `CorrectionBackend`, `BackendState`, `BackendCapabilities`, `BackendCallbacks`, and `BackendStatus`. Backends capture physical input, correct the focused application, and expose lifecycle controls. |
| Platform backends | `windows.py`, `linux_x11.py`, `macos.py` | Native capture/injection implementations. Each is imported lazily only on its platform. |
| Selection | `backends.py` | Resolves `auto` from the operating system and session type, validates availability, and constructs a backend. |
| Application service | `service.py`, `single_instance.py` | Owns the backend, enforces one running instance per user/session, exposes programmatic lifecycle and manual correction methods, and releases resources on stop. |
| Configuration | `config.py` | Immutable, validated settings for detection, Windows, Linux, macOS, and updates. User configuration cannot override embedded update trust anchors. |
| Environment and onboarding | `diagnostics.py`, `startup.py` | Checks platform/session/layout/permission readiness and manages start-at-login registration. |
| Updates and release metadata | `updates.py`, `release_info.py`, `version.py` | Existing Windows signed-update flow and generated version/trust metadata. |

## Programmatic API

```python
from lang_checker import (
    BackendCallbacks,
    CorrectionService,
    SingleInstance,
    load_config,
)

config = load_config()
callbacks = BackendCallbacks(
    on_correction=lambda original, replacement: ...,
    on_state_change=lambda state: ...,
    on_pause_change=lambda paused: ...,
    on_exit=lambda: ...,
)
service = CorrectionService.from_config(config, callbacks=callbacks)

service.correct_word("sghl")            # "سلام"
service.correct_text("hello sghl")      # "hello سلام"
service.analyze("sghl")                 # Analysis with scores and reason

service.start()                         # non-blocking; checks single instance
service.pause()
service.resume()
service.stop()
```

`service.run()` starts the backend, blocks until it stops, and always releases
the single-instance lock. `service.status()` reports backend state and
capabilities for a tray icon or settings window.

Backends implement:

- `start(on_ready=...)`, `wait(timeout=...)`, and `run(...)`
- `stop(timeout=...)`
- `pause()` and `resume()`
- `state` / `paused` / `status()`

Callbacks are optional and receive no keystroke history. Correction callbacks
receive only the corrected word and replacement, matching the existing verbose
privacy boundary.

## Platform status

| Platform | Automatic backend | Validation status |
| --- | --- | --- |
| Windows | Native Win32 `WH_KEYBOARD_LL` hook and `SendInput`, including layout hotkey and Unicode injection | Existing supported path; lifecycle code is unit-tested with mocks but live hook behavior still requires Windows verification. |
| Linux X11 | XRecord observation, XTEST injection, XKB group lookup/lock | Implemented as experimental; unit-tested helpers and failure paths only. Live KDE Plasma, GNOME, and other X11 sessions must be validated manually. |
| Linux Wayland | None for global capture | Deliberately unsupported: no portable unprivileged global capture API. This includes Hyprland and Wayland sessions of KDE/GNOME. Use `--check`, `--stdin`, or the manual API. |
| macOS | Quartz `CGEventTap`, Text Input Sources layout selection, Accessibility permission check | Implemented as experimental; native validation on Apple Silicon and Intel hardware is still required. |

The same Persian mapping is used everywhere. It matches the standard Windows
Persian layout; Linux `ir`/`fa` and macOS Persian input sources must be checked
against that mapping before claiming full layout parity.

### Linux details and limitations

- Requires `libX11` and `libXtst`, an X11 `DISPLAY`, an XKB English layout
  (`us`, `gb`, `au`, `ca`, `nz`, or `ie`), and an XKB Persian layout (`ir` or
  `fa`) when `linux.require_english_layout` is enabled.
- The active XKB group is checked before buffering and correction; switching
  uses `XkbLockGroup` when the Persian group is known, falling back to the
  configured hotkey.
- XRecord is observe-only. Unlike the Windows hook, it cannot swallow the
  original boundary keypress. The backend waits briefly for the boundary to
  reach the application, deletes the word plus that boundary, and reinjects the
  replacement. Fast typing during that short window can still race; this is an
  accepted experimental limitation, not a claim of perfect interception.
- Pause/exit hotkeys are observed but not suppressed on X11, so the original
  F11/F12 key may also reach the focused application.
- Unicode injection temporarily remaps an unused X11 keycode to a Unicode keysym
  and restores it afterward. Applications that ignore synthetic Unicode events
  will not accept corrections.
- No `uinput`, root daemon, compositor extension, or screen-reader permission
  bypass is used. Wayland users get explicit diagnostics instead of a broken
  hook.

### macOS details and limitations

- Requires Accessibility permission; the backend prompts once through
  `AXIsProcessTrustedWithOptions` and reports an actionable error if denied.
- Uses `CGEventTap` for global key events, `TISCreateInputSourceList` /
  `TISSelectInputSource` to select an enabled Persian input source, and
  `CGEventKeyboardSetUnicodeString` for text injection.
- `macos.persian_input_source_id` can pin a specific input source; otherwise the
  first enabled source whose identifier mentions Persian/Farsi is selected.
- The current input source is checked for known English layout identifiers when
  `require_english_layout` is enabled. Custom English input sources may need
  configuration changes or future UI support.
- The physical US keycode table covers the mapped letters and punctuation.
  Non-US physical keyboards and custom layouts need manual validation.
- The DMG intentionally still documents manual verification because this
  backend has not been live-validated in CI or on both Apple Silicon and Intel.

## Security and privacy decisions

- Keystroke buffers stay in memory and are cleared on boundaries, window or
  outside interaction (Windows), pause, stop, and failed rewrite. Default logs
  never include typed words.
- Wayland restrictions and macOS Accessibility are respected as user-consent
  boundaries. The application does not install root input daemons or ask users
  to weaken OS security.
- Single-instance enforcement prevents two hooks from racing each other:
  Windows uses a per-session named mutex; POSIX uses a non-blocking `flock` on a
  per-user runtime lock file.
- The Windows signed-update verification model is unchanged. Linux and macOS
  builds do not run the Windows installer updater.
- Startup registration stores only the launch command: HKCU Run on Windows,
  XDG autostart on Linux, and a LaunchAgent plist on macOS.

## Remaining work for future GUI integration

1. Build a presentation layer around `CorrectionService` callbacks and status.
2. Add a tray menu for pause/resume, status, diagnostics, startup, config, and
   exit; backends already emit the required state/pause/exit callbacks.
3. Replace direct JSON editing with a settings screen backed by validated
   `AppConfig` values; keep update trust anchors out of editable settings.
4. Surface `diagnostics.diagnose()` results during onboarding, with permission
   and layout repair guidance per platform.
5. Live-test Windows, Linux X11 (KDE Plasma, GNOME, others), Wayland refusal
   messaging, and macOS (Apple Silicon and Intel) before advertising stable
   cross-platform automatic correction.
6. Decide whether macOS/Linux automatic correction should eventually use
   per-platform Persian layout mappings instead of the shared Windows mapping.
7. Add integration tests with real input devices or a VM desktop for the native
   backends; current CI covers pure logic, lifecycle, packaging, and failure
   paths only.
