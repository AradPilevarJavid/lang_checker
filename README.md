# Persian Wrong-Layout Corrector

A Windows-first Python utility that watches global keyboard input and corrects
Persian words accidentally typed while an English keyboard layout is active.
For example, `sghl` is replaced with `سلام`.

The shipping path uses a native Win32 `WH_KEYBOARD_LL` hook and `SendInput`;
Linux support is intentionally limited to command-line detector development and
tests.

## How it works

The hook builds one word from physical keys while the foreground window uses an
English layout. On Space, Tab, or Enter it:

1. Maps the physical English keys to the standard Windows Persian layout.
2. Uses `wordfreq` scores to require unlikely English and plausible Persian.
3. Suppresses the boundary key, sends one backspace per original character,
   sends the configured Windows layout-switch hotkey, injects the exact Persian
   Unicode text, and finally reinserts the boundary.
4. Leaves the newly selected Persian layout active.

Only the current word is rewritten. Backspace edits the internal word buffer;
navigation, shortcuts, and other non-word keys discard it. Boundaries are kept
to whitespace because several US punctuation keys produce Persian letters
(`;` -> `ک`, `'` -> `گ`, `,` -> `و`).

## Install and run on Windows

Install **Persian (Standard)** and English keyboard layouts in Windows first,
and configure the same switching shortcut in both Windows and this program.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python src\main.py
```

Copy `config.example.json` to `config.json` to change thresholds or the switch
shortcut. Supported shortcut components are `alt`, `shift`, `ctrl`, `win`, and
`space`, so common values include `alt+shift`, `ctrl+shift`, and `win+space`.

The conservative default skips words shorter than three keys. Add specific
short words to `always_correct`, or known technical terms/usernames to
`never_correct`. Run a classification without installing a hook:

```powershell
python src\main.py --check sghl
```

Use `--verbose` to log candidate words and decisions. Normal mode logs only
actual corrections, which avoids unnecessarily recording everything typed.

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

## Linux development

The global Linux path is not a deployment feature. On Arch (or another Linux
system), use:

```bash
PYTHONPATH=src python src/main.py --check sghl
PYTHONPATH=src python src/main.py --stdin
PYTHONPATH=src python -m unittest discover -s tests
```

X11 and Wayland require materially different capture/injection mechanisms
(Wayland commonly requires compositor support or an input daemon using
`uinput`), so a superficial Linux global hook is deliberately not included.
