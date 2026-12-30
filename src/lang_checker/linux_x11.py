# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
import struct
import threading
import time
from collections import deque
from typing import Callable

from .backend import (
    BackendCallbacks,
    BackendCapabilities,
    BackendState,
    CorrectionBackend,
)
from .config import LinuxConfig
from .detector import WrongLayoutDetector
from .diagnostics import list_xkb_layouts
from .errors import BackendUnavailableError

XK_BACKSPACE = 0xFF08
XK_TAB = 0xFF09
XK_RETURN = 0xFF0D
XK_SPACE = 0x0020
XK_SHIFT_L = 0xFFE1
XK_SHIFT_R = 0xFFE2
XK_CONTROL_L = 0xFFE3
XK_CONTROL_R = 0xFFE4
XK_ALT_L = 0xFFE9
XK_ALT_R = 0xFFEA
XK_SUPER_L = 0xFFEB
XK_SUPER_R = 0xFFEC
XK_F11 = 0xFFC8
XK_F12 = 0xFFC9

XKB_USE_CORE_KBD = 0x0100
KEY_PRESS = 2
KEY_RELEASE = 3
BUTTON_PRESS = 4
BUTTON_RELEASE = 5

SHIFT_MASK = 1 << 0
CONTROL_MASK = 1 << 2
MOD1_MASK = 1 << 3
MOD4_MASK = 1 << 6

ENGLISH_LAYOUT_NAMES = {"us", "gb", "au", "ca", "nz", "ie"}
PERSIAN_LAYOUT_NAMES = {"ir", "fa"}

HOTKEY_KEYSYMS = {
    "alt": XK_ALT_L,
    "shift": XK_SHIFT_L,
    "ctrl": XK_CONTROL_L,
    "control": XK_CONTROL_L,
    "win": XK_SUPER_L,
    "windows": XK_SUPER_L,
    "space": XK_SPACE,
}

BOUNDARY_KEYSYMS = {
    "space": XK_SPACE,
    "tab": XK_TAB,
    "enter": XK_RETURN,
}

ENGLISH_KEYSYMS = {
    0x3B: ";",
    0x2C: ",",
    0x5B: "[",
    0x5C: "\\",
    0x5D: "]",
    0x27: "'",
}


def english_key_for_keysym(keysym: int) -> str | None:
    if 0x61 <= keysym <= 0x7A:
        return chr(keysym)
    return ENGLISH_KEYSYMS.get(keysym)


def keysym_events(raw: bytes, swapped: bool = False) -> tuple[int, int, int] | None:
    if len(raw) < 32:
        return None
    event_type = raw[0] & 0x7F
    detail = raw[1]
    state_fmt = ">H" if swapped else "<H"
    state = struct.unpack_from(state_fmt, raw, 28)[0]
    return event_type, detail, state


def parse_hotkey_keysyms(specification: str) -> tuple[int, ...]:
    parts = [part.strip().lower() for part in specification.split("+") if part.strip()]
    if not parts:
        raise ValueError("switch_hotkey cannot be empty")
    result: list[int] = []
    for part in parts:
        if part not in HOTKEY_KEYSYMS:
            supported = ", ".join(sorted(HOTKEY_KEYSYMS))
            raise ValueError(f"Unsupported switch_hotkey key {part!r}; supported: {supported}")
        result.append(HOTKEY_KEYSYMS[part])
    return tuple(result)


class XRecordRange8(ctypes.Structure):
    _fields_ = [("first", ctypes.c_ubyte), ("last", ctypes.c_ubyte)]


class XRecordRange16(ctypes.Structure):
    _fields_ = [("first", ctypes.c_ushort), ("last", ctypes.c_ushort)]


class XRecordExtRange(ctypes.Structure):
    _fields_ = [
        ("ext_major", XRecordRange8),
        ("ext_minor", XRecordRange16),
    ]


class XRecordRange(ctypes.Structure):
    _fields_ = [
        ("core_requests", XRecordRange8),
        ("core_replies", XRecordRange8),
        ("ext_requests", XRecordExtRange),
        ("ext_replies", XRecordExtRange),
        ("delivered_events", XRecordRange8),
        ("device_events", XRecordRange8),
        ("errors", XRecordRange8),
        ("client_started", ctypes.c_int),
        ("client_died", ctypes.c_int),
    ]


class XRecordInterceptData(ctypes.Structure):
    _fields_ = [
        ("id_base", ctypes.c_ulong),
        ("server_time", ctypes.c_ulong),
        ("client_seq", ctypes.c_ulong),
        ("category", ctypes.c_int),
        ("client_swapped", ctypes.c_int),
        ("data", ctypes.POINTER(ctypes.c_ubyte)),
        ("data_len", ctypes.c_ulong),
    ]


class XkbStateRec(ctypes.Structure):
    _fields_ = [
        ("group", ctypes.c_ubyte),
        ("locked_group", ctypes.c_ubyte),
        ("base_group", ctypes.c_ushort),
        ("latched_group", ctypes.c_ushort),
        ("mods", ctypes.c_ubyte),
        ("base_mods", ctypes.c_ubyte),
        ("latched_mods", ctypes.c_ubyte),
        ("locked_mods", ctypes.c_ubyte),
        ("compat_state", ctypes.c_ubyte),
        ("grab_mods", ctypes.c_ubyte),
        ("compat_grab_mods", ctypes.c_ubyte),
        ("lookup_mods", ctypes.c_ubyte),
        ("compat_lookup_mods", ctypes.c_ubyte),
        ("ptr_buttons", ctypes.c_ushort),
    ]


XRecordInterceptProc = ctypes.CFUNCTYPE(
    None,
    ctypes.c_void_p,
    ctypes.POINTER(XRecordInterceptData),
)


class LinuxX11KeyboardCorrector(CorrectionBackend):
    name = "x11"
    capabilities = BackendCapabilities(
        global_capture=True,
        layout_switching=True,
        unicode_injection=True,
        requires_display_server=True,
    )

    def __init__(
        self,
        detector: WrongLayoutDetector,
        config: LinuxConfig | None = None,
        callbacks: BackendCallbacks | None = None,
    ) -> None:
        super().__init__(callbacks)
        self.detector = detector
        self.config = config or LinuxConfig()
        self._hotkey_keysyms = parse_hotkey_keysyms(self.config.switch_hotkey)
        try:
            self._boundary_keysyms = {
                BOUNDARY_KEYSYMS[name.lower()] for name in self.config.boundary_keys
            }
        except KeyError as exc:
            raise ValueError(
                f"Unsupported boundary key {exc.args[0]!r}; use space, tab, or enter"
            ) from exc
        self._buffer: list[str] = []
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._stop_requested = False
        self._error: BaseException | None = None
        self._on_ready: Callable[[], None] | None = None
        self._state_lock = threading.RLock()
        self._x11_lock = threading.RLock()
        self._injected_lock = threading.Lock()
        self._injected: deque[tuple[int, int]] = deque()
        self._rewriting = False
        self._x11 = None
        self._xtst = None
        self._control_display = None
        self._data_display = None
        self._inject_display = None
        self._context = 0
        self._callback = XRecordInterceptProc(self._record_callback)
        self._layouts: list[tuple[str, str]] = []
        self._english_groups: set[int] = set()
        self._persian_group: int | None = None
        self._english_group = 0
        self._spare_keycode: int | None = None
        self._keycode_bounds = (8, 255)
        self._keycodes: dict[str, int] = {}
        self._hotkey_keycodes: tuple[int, ...] = ()
        self._modifier_keycodes: set[int] = set()

    def start(self, *, on_ready: Callable[[], None] | None = None) -> None:
        with self._state_lock:
            if self.state in (
                BackendState.STARTING,
                BackendState.RUNNING,
                BackendState.PAUSED,
                BackendState.STOPPING,
            ):
                raise RuntimeError("The X11 keyboard backend is already active")
            self._ready.clear()
            self._stop_requested = False
            self._error = None
            self._on_ready = on_ready
            self._transition(BackendState.STARTING)
            self._thread = threading.Thread(
                target=self._run_loop,
                name="lang-checker-x11",
                daemon=True,
            )
            self._thread.start()
        if not self._ready.wait(timeout=5.0):
            self.stop()
            raise BackendUnavailableError("The X11 keyboard recorder did not start.")
        if self._error is not None:
            error = self._error
            self._error = None
            self.stop()
            raise error

    def wait(self, timeout: float | None = None) -> None:
        thread = self._thread
        if thread is None or thread is threading.current_thread():
            return
        thread.join(timeout)
        if thread.is_alive():
            return
        if self._error is not None and not self._stop_requested:
            error = self._error
            self._error = None
            raise error

    def stop(self, timeout: float = 5.0) -> None:
        with self._state_lock:
            self._stop_requested = True
            self._buffer.clear()
            if self.state in (
                BackendState.STARTING,
                BackendState.RUNNING,
                BackendState.PAUSED,
            ):
                self._transition(BackendState.STOPPING)
            self._disable_context()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)

    def pause(self) -> None:
        with self._state_lock:
            if self.state is not BackendState.RUNNING:
                return
            self._buffer.clear()
            self._transition(BackendState.PAUSED)
        logging.info("Correction paused")
        self._notify_paused(True)

    def resume(self) -> None:
        with self._state_lock:
            if self.state is not BackendState.PAUSED:
                return
            self._transition(BackendState.RUNNING)
        logging.info("Correction resumed")
        self._notify_paused(False)

    def _load_libraries(self) -> None:
        x11_name = ctypes.util.find_library("X11") or "libX11.so.6"
        xtst_name = ctypes.util.find_library("Xtst") or "libXtst.so.6"
        try:
            x11 = ctypes.CDLL(x11_name)
            xtst = ctypes.CDLL(xtst_name)
        except OSError as exc:
            raise BackendUnavailableError(
                "The X11 backend needs libX11 and libXtst. Install them and retry."
            ) from exc
        if hasattr(x11, "XInitThreads"):
            x11.XInitThreads()

        x11.XOpenDisplay.argtypes = (ctypes.c_char_p,)
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XCloseDisplay.argtypes = (ctypes.c_void_p,)
        x11.XCloseDisplay.restype = ctypes.c_int
        x11.XFree.argtypes = (ctypes.c_void_p,)
        x11.XFree.restype = ctypes.c_int
        x11.XSync.argtypes = (ctypes.c_void_p, ctypes.c_int)
        x11.XSync.restype = ctypes.c_int
        x11.XDisplayKeycodes.argtypes = (
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
        )
        x11.XDisplayKeycodes.restype = ctypes.c_int
        x11.XGetKeyboardMapping.argtypes = (
            ctypes.c_void_p,
            ctypes.c_ubyte,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int),
        )
        x11.XGetKeyboardMapping.restype = ctypes.POINTER(ctypes.c_ulong)
        x11.XChangeKeyboardMapping.argtypes = (
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.c_int,
        )
        x11.XChangeKeyboardMapping.restype = ctypes.c_int
        x11.XKeysymToKeycode.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
        x11.XKeysymToKeycode.restype = ctypes.c_ubyte
        x11.XkbKeycodeToKeysym.argtypes = (
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.c_int,
        )
        x11.XkbKeycodeToKeysym.restype = ctypes.c_ulong
        x11.XkbGetState.argtypes = (
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.POINTER(XkbStateRec),
        )
        x11.XkbGetState.restype = ctypes.c_int
        x11.XkbLockGroup.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint)
        x11.XkbLockGroup.restype = ctypes.c_int

        xtst.XRecordQueryVersion.argtypes = (
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
        )
        xtst.XRecordQueryVersion.restype = ctypes.c_int
        xtst.XRecordAllocRange.argtypes = ()
        xtst.XRecordAllocRange.restype = ctypes.POINTER(XRecordRange)
        xtst.XRecordCreateContext.argtypes = (
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.c_int,
            ctypes.POINTER(ctypes.POINTER(XRecordRange)),
            ctypes.c_int,
        )
        xtst.XRecordCreateContext.restype = ctypes.c_ulong
        xtst.XRecordEnableContext.argtypes = (
            ctypes.c_void_p,
            ctypes.c_ulong,
            XRecordInterceptProc,
            ctypes.c_void_p,
        )
        xtst.XRecordEnableContext.restype = ctypes.c_int
        xtst.XRecordDisableContext.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
        xtst.XRecordDisableContext.restype = ctypes.c_int
        xtst.XRecordFreeContext.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
        xtst.XRecordFreeContext.restype = ctypes.c_int
        xtst.XRecordFreeData.argtypes = (ctypes.POINTER(XRecordInterceptData),)
        xtst.XRecordFreeData.restype = None
        xtst.XTestFakeKeyEvent.argtypes = (
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.c_ulong,
        )
        xtst.XTestFakeKeyEvent.restype = ctypes.c_int
        self._x11 = x11
        self._xtst = xtst

    def _setup(self) -> None:
        self._load_libraries()
        x11 = self._x11
        xtst = self._xtst
        assert x11 is not None and xtst is not None
        control = x11.XOpenDisplay(None)
        data = x11.XOpenDisplay(None)
        inject = x11.XOpenDisplay(None)
        if not control or not data or not inject:
            for display in (control, data, inject):
                if display:
                    x11.XCloseDisplay(display)
            raise BackendUnavailableError(
                "Could not open an X11 display. Ensure DISPLAY points to a running "
                "X11 server; Wayland sessions require an XWayland display and are not "
                "supported for global capture."
            )
        self._control_display = control
        self._data_display = data
        self._inject_display = inject
        major = ctypes.c_int()
        minor = ctypes.c_int()
        if not xtst.XRecordQueryVersion(control, ctypes.byref(major), ctypes.byref(minor)):
            raise BackendUnavailableError("The X server does not support the RECORD extension.")
        record_range = xtst.XRecordAllocRange()
        if not record_range:
            raise BackendUnavailableError("Could not allocate an XRecord range.")
        record_range.contents.device_events.first = KEY_PRESS
        record_range.contents.device_events.last = BUTTON_RELEASE
        client_spec = (ctypes.c_ulong * 1)(3)
        ranges = (ctypes.POINTER(XRecordRange) * 1)(record_range)
        context = xtst.XRecordCreateContext(
            control, 0, client_spec, 1, ranges, 1
        )
        x11.XFree(record_range)
        if not context:
            raise BackendUnavailableError("Could not create an XRecord context.")
        self._context = context

        self._layouts = list_xkb_layouts(os.environ) or []
        for index, (name, _variant) in enumerate(self._layouts):
            lowered = name.lower()
            if lowered in ENGLISH_LAYOUT_NAMES:
                self._english_groups.add(index)
            if lowered in PERSIAN_LAYOUT_NAMES and self._persian_group is None:
                self._persian_group = index
        if self._layouts:
            self._english_group = (
                min(self._english_groups) if self._english_groups else 0
            )
        if self.config.require_english_layout and not self._english_groups:
            raise BackendUnavailableError(
                "An English XKB layout could not be confirmed. Run --doctor or "
                "configure an English layout (for example us), or set "
                "linux.require_english_layout to false."
            )

        minimum = ctypes.c_int()
        maximum = ctypes.c_int()
        if not x11.XDisplayKeycodes(inject, ctypes.byref(minimum), ctypes.byref(maximum)):
            raise BackendUnavailableError("Could not read the X11 keycode range.")
        self._keycode_bounds = (minimum.value, maximum.value)
        self._spare_keycode = self._find_spare_keycode()
        if self._spare_keycode is None:
            raise BackendUnavailableError(
                "No unused X11 keycode is available for Unicode injection."
            )
        self._keycodes = {
            "backspace": self._find_keycode(XK_BACKSPACE),
            "f11": self._find_keycode(XK_F11),
            "f12": self._find_keycode(XK_F12),
        }
        for name, keysym in BOUNDARY_KEYSYMS.items():
            self._keycodes[name] = self._find_keycode(keysym)
        if self._keycodes["backspace"] is None:
            raise BackendUnavailableError("The X11 Backspace keycode could not be resolved.")
        self._hotkey_keycodes = tuple(
            keycode
            for keysym in self._hotkey_keysyms
            if (keycode := int(x11.XKeysymToKeycode(inject, keysym)))
        )
        modifier_keysyms = {
            XK_SHIFT_L,
            XK_SHIFT_R,
            XK_CONTROL_L,
            XK_CONTROL_R,
            XK_ALT_L,
            XK_ALT_R,
            XK_SUPER_L,
            XK_SUPER_R,
        }
        self._modifier_keycodes = set()
        for keysym in modifier_keysyms:
            keycode = int(x11.XKeysymToKeycode(inject, keysym))
            if keycode:
                self._modifier_keycodes.add(keycode)

    def _find_keycode(self, keysym: int) -> int | None:
        x11 = self._x11
        inject = self._inject_display
        assert x11 is not None and inject is not None
        minimum, maximum = self._keycode_bounds
        for keycode in range(minimum, maximum + 1):
            if (
                int(
                    x11.XkbKeycodeToKeysym(
                        inject, keycode, self._english_group, 0
                    )
                )
                == keysym
            ):
                return keycode
        keycode = int(x11.XKeysymToKeycode(inject, keysym))
        return keycode or None

    def _find_spare_keycode(self) -> int | None:
        x11 = self._x11
        inject = self._inject_display
        assert x11 is not None and inject is not None
        minimum, maximum = self._keycode_bounds
        count = maximum - minimum + 1
        per_code = ctypes.c_int()
        mapping = x11.XGetKeyboardMapping(
            inject, minimum, count, ctypes.byref(per_code)
        )
        if not mapping:
            return None
        try:
            width = max(per_code.value, 1)
            for index in range(count):
                start = index * width
                if all(mapping[start + offset] == 0 for offset in range(width)):
                    return minimum + index
            return None
        finally:
            x11.XFree(mapping)

    def _run_loop(self) -> None:
        try:
            self._setup()
            enabled = self._xtst.XRecordEnableContext(
                self._data_display,
                self._context,
                self._callback,
                None,
            )
            if not enabled and not self._stop_requested and self._error is None:
                raise BackendUnavailableError(
                    "The X11 recorder stopped unexpectedly before correction could start."
                )
        except BaseException as exc:
            self._error = exc
            if self._ready.is_set() and not self._stop_requested:
                self._transition(BackendState.FAILED)
        finally:
            self._ready.set()
            with self._x11_lock:
                x11 = self._x11
                xtst = self._xtst
                if xtst is not None and self._control_display and self._context:
                    try:
                        xtst.XRecordFreeContext(self._control_display, self._context)
                    except Exception:
                        pass
                self._context = 0
                for name in ("_inject_display", "_data_display", "_control_display"):
                    display = getattr(self, name)
                    if display and x11 is not None:
                        try:
                            x11.XCloseDisplay(display)
                        except Exception:
                            pass
                    setattr(self, name, None)
            self._buffer.clear()
            if self.state not in (BackendState.FAILED, BackendState.STOPPED):
                self._transition(BackendState.STOPPED)

    def _disable_context(self) -> None:
        with self._x11_lock:
            if (
                self._xtst is not None
                and self._control_display
                and self._context
            ):
                try:
                    self._xtst.XRecordDisableContext(
                        self._control_display, self._context
                    )
                except Exception:
                    logging.exception("Could not disable the X11 recorder")

    def _record_callback(self, closure, data_pointer) -> None:
        try:
            data = data_pointer.contents
            try:
                if data.category == 4:
                    with self._state_lock:
                        if self.state is BackendState.STARTING:
                            self._transition(BackendState.RUNNING)
                    if self._on_ready is not None:
                        try:
                            self._on_ready()
                        except BaseException as exc:
                            self._error = exc
                            self._ready.set()
                            return
                    self._ready.set()
                    return
                if data.category != 0 or not data.data or data.data_len < 8:
                    return
                raw = ctypes.string_at(data.data, data.data_len * 4)
                self._handle_raw_event(raw, bool(data.client_swapped))
            finally:
                self._xtst.XRecordFreeData(data_pointer)
        except Exception:
            logging.exception("X11 event callback failed")

    def _handle_raw_event(self, raw: bytes, swapped: bool) -> None:
        parsed = keysym_events(raw, swapped)
        if parsed is None:
            return
        event_type, detail, state = parsed
        if event_type in (BUTTON_PRESS, BUTTON_RELEASE):
            self._buffer.clear()
            return
        if event_type == KEY_RELEASE:
            return
        if event_type != KEY_PRESS:
            return
        keycode = detail
        with self._injected_lock:
            if self._injected and self._injected[0] == (event_type, keycode):
                self._injected.popleft()
                return
        if keycode in self._modifier_keycodes:
            return
        if (
            keycode == self._keycodes.get("f11")
            and state & CONTROL_MASK
            and state & MOD1_MASK
        ):
            self._buffer.clear()
            if self.state is BackendState.PAUSED:
                self.resume()
            else:
                self.pause()
            return
        if (
            keycode == self._keycodes.get("f12")
            and state & CONTROL_MASK
            and state & MOD1_MASK
        ):
            self._buffer.clear()
            logging.info("Exiting Lang Checker")
            callback = self.callbacks.on_exit
            if callback is not None:
                try:
                    callback()
                except Exception:
                    logging.exception("Exit callback failed")
            self.stop()
            return
        if state & (SHIFT_MASK | CONTROL_MASK | MOD1_MASK | MOD4_MASK):
            self._buffer.clear()
            return
        if self.state is not BackendState.RUNNING:
            self._buffer.clear()
            return
        if self._rewriting:
            self._buffer.clear()
            return
        if keycode == self._keycodes.get("backspace"):
            if self._buffer:
                self._buffer.pop()
            return
        boundary_name = next(
            (
                name
                for name in BOUNDARY_KEYSYMS
                if keycode == self._keycodes.get(name)
            ),
            None,
        )
        if boundary_name is not None:
            word = "".join(self._buffer)
            self._buffer.clear()
            if not word:
                return
            group = self._current_group()
            if self.config.require_english_layout and group not in self._english_groups:
                return
            analysis = self.detector.analyze(word)
            logging.debug(
                "Candidate %r -> %r: %s", word, analysis.persian, analysis.reason
            )
            if not analysis.should_correct:
                return
            self._rewrite(word, analysis.persian, keycode)
            return
        key = self._key_for_keycode(keycode)
        if key is not None:
            group = self._current_group()
            if not self.config.require_english_layout or group in self._english_groups:
                if len(self._buffer) < self.detector.config.maximum_length + 1:
                    self._buffer.append(key)
                else:
                    self._buffer.clear()
            else:
                self._buffer.clear()
        elif keycode not in self._modifier_keycodes:
            self._buffer.clear()

    def _current_group(self) -> int | None:
        if self._x11 is None or self._inject_display is None:
            return None
        state = XkbStateRec()
        result = self._x11.XkbGetState(
            self._inject_display, XKB_USE_CORE_KBD, ctypes.byref(state)
        )
        return int(state.group) if result else None

    def _key_for_keycode(self, keycode: int) -> str | None:
        if self._x11 is None or self._inject_display is None:
            return None
        keysym = int(
            self._x11.XkbKeycodeToKeysym(
                self._inject_display,
                keycode,
                self._english_group,
                0,
            )
        )
        return english_key_for_keysym(keysym)

    def _queue_injected(self, event_type: int, keycode: int) -> None:
        with self._injected_lock:
            self._injected.append((event_type, keycode))

    def _tap(self, keycode: int) -> None:
        assert self._xtst is not None and self._inject_display is not None
        self._queue_injected(KEY_PRESS, keycode)
        self._queue_injected(KEY_RELEASE, keycode)
        self._xtst.XTestFakeKeyEvent(self._inject_display, keycode, 1, 0)
        self._xtst.XTestFakeKeyEvent(self._inject_display, keycode, 0, 0)

    def _press(self, keycode: int) -> None:
        assert self._xtst is not None and self._inject_display is not None
        self._queue_injected(KEY_PRESS, keycode)
        self._xtst.XTestFakeKeyEvent(self._inject_display, keycode, 1, 0)

    def _release(self, keycode: int) -> None:
        assert self._xtst is not None and self._inject_display is not None
        self._queue_injected(KEY_RELEASE, keycode)
        self._xtst.XTestFakeKeyEvent(self._inject_display, keycode, 0, 0)

    def _rewrite(self, original: str, persian: str, boundary_keycode: int) -> None:
        self._rewriting = True
        try:
            time.sleep(0.015)
            x11 = self._x11
            inject = self._inject_display
            assert x11 is not None and inject is not None
            backspace = self._keycodes["backspace"]
            for _ in range(len(original) + 1):
                self._tap(backspace)
            x11.XSync(inject, 0)
            if self._persian_group is not None:
                x11.XkbLockGroup(inject, XKB_USE_CORE_KBD, self._persian_group)
            else:
                for keycode in self._hotkey_keycodes:
                    self._press(keycode)
                for keycode in reversed(self._hotkey_keycodes):
                    self._release(keycode)
            x11.XSync(inject, 0)
            spare = self._spare_keycode
            assert spare is not None
            for character in persian:
                keysym = 0x01000000 | ord(character)
                array = (ctypes.c_ulong * 1)(keysym)
                x11.XChangeKeyboardMapping(inject, spare, 1, array, 1)
                x11.XSync(inject, 0)
                self._tap(spare)
                x11.XSync(inject, 0)
            restore = (ctypes.c_ulong * 1)(0)
            x11.XChangeKeyboardMapping(inject, spare, 1, restore, 1)
            x11.XSync(inject, 0)
            self._tap(boundary_keycode)
            x11.XSync(inject, 0)
            logging.info("Corrected a word")
            logging.debug("Correction %r -> %r", original, persian)
            callback = self.callbacks.on_correction
            if callback is not None:
                try:
                    callback(original, persian)
                except Exception:
                    logging.exception("Correction callback failed")
        except Exception:
            logging.exception("Could not rewrite candidate")
        finally:
            self._rewriting = False
