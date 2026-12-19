# Privacy

Lang Checker uses a global Windows keyboard hook while it is running. It reads
physical key events to hold the current English-key candidate word in memory,
up to the configured maximum length plus one key. It does not identify password
fields reliably, so pause it with **Ctrl+Alt+F11** before typing sensitive
material. Press the same shortcut to resume, or **Ctrl+Alt+F12** to exit. The
hook does not run on the Windows secure desktop.

The current word is processed locally using bundled English and Persian
`wordfreq` datasets. The hook clears its buffer on a word boundary, window
change, mouse action, navigation key, shortcut, pause, or exit. It does not
write typed words to a file. `wordfreq`'s query cache is cleared after each
lookup, although Python may retain freed memory until the process exits.
The configured `always_correct` and `never_correct` lists remain in memory
while the application runs and are stored wherever the user saves their
configuration file.

Normal logging reports events such as correction, pause, and update status
without including typed words. `--verbose` explicitly enables diagnostic
logging of candidate and replacement words. Logs go to the process's standard
error stream; the application does not create a log file. A terminal, service
manager, or other host may retain that output. The `--check` and `--stdin`
development modes print the words supplied to them by design.

Update checks are enabled by default. On launch and then at the configured
interval (24 hours by default), the application requests the configured HTTPS
manifest URL. With the default URL, GitHub receives the usual network metadata,
including the connecting IP address. If a newer release is offered, the
installer is downloaded only after confirmation. Its SHA-256 hash and Windows
Authenticode signature are checked before another confirmation to run it.
No typed words or word scores are included in update requests. Set
`updates.enabled` to `false` in `config.json` to disable update traffic.

The application does not include telemetry or an analytics service. The global
hook and synthesized input may not work in elevated windows, secure desktops,
games using raw input, or applications that reject Unicode input. Correction
may switch to an unintended keyboard layout when Windows is configured to cycle
among more than two layouts.
