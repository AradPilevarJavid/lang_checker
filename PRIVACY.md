# Privacy

Lang Checker reads global keyboard input only while an automatic backend is
running:

- **Windows:** a low-level Win32 keyboard hook reads physical key events.
- **Linux X11:** the experimental backend observes X11 key events through
  `XRecord`; it cannot suppress the original key event.
- **macOS:** the experimental backend uses a Quartz `CGEventTap` and requires
  Accessibility permission.
- **Wayland:** no global capture is attempted or supported; manual commands
  (`--check`, `--stdin`, `--correct`) and the programmatic service API process
  only the text explicitly provided to them.

The backend keeps the current candidate word in memory, up to the configured
maximum length plus one key. It does not reliably identify password fields, so
pause automatic correction with **Ctrl+Alt+F11** before typing sensitive
material. Press the same shortcut to resume, or **Ctrl+Alt+F12** to exit. On
Windows the hook does not run on the secure desktop. On Linux X11 and macOS the
pause/exit keys are observed and may still reach the focused application.

Candidate words are processed locally using bundled English and Persian
`wordfreq` datasets. Backends clear their buffers on a word boundary, window or
application change, mouse action, navigation key, shortcut, pause, stop, or
failed rewrite. They do not write typed words to a file. `wordfreq`'s query
cache is cleared after each lookup, although Python may retain freed memory
until the process exits. The configured `always_correct` and `never_correct`
lists remain in memory while the application runs and are stored wherever the
user saves their configuration file.

Normal logging reports events such as correction, pause, and update status
without including typed words. `--verbose` explicitly enables diagnostic
logging of candidate and replacement words. Logs go to the process's standard
error stream; the application does not create a log file. A terminal, service
manager, or other host may retain that output. `--check`, `--stdin`, and
`--correct` development/manual modes print the words supplied to them by
design.

On Windows, update checks are enabled by default. On launch and then at the
configured interval (24 hours by default), the application requests the
configured HTTPS manifest URL. With the default URL, GitHub receives the usual
network metadata, including the connecting IP address. If a newer release is
offered, the installer is downloaded only after confirmation. Its SHA-256 hash
and Windows Authenticode signature are checked before another confirmation to
run it. No typed words or word scores are included in update requests. Set
`updates.enabled` to `false` in `config.json` to disable update traffic. Linux
and macOS builds do not run the Windows installer updater.

Start-at-login registration stores only a local launch command in the Windows
HKCU Run key, an XDG autostart desktop entry, or a macOS LaunchAgent plist.
Single-instance protection uses a per-user Windows named mutex or a POSIX lock
file in the user runtime/temp directory; the POSIX lock file records the
process ID only. Diagnostics (`--doctor`) inspect local platform, session,
library, layout, input-source, and permission state without reading typed text.

The application does not include telemetry or an analytics service. Global
capture and synthesized input may not work in elevated windows, secure
desktops, games using raw input, Wayland sessions, or applications that reject
synthetic Unicode input. Correction may switch to an unintended keyboard layout
when layout switching cycles among more than two layouts.
