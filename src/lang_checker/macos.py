# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import ctypes
import logging
import sys
import threading
from typing import Callable

from .backend import (
    BackendCallbacks,
    BackendCapabilities,
    BackendState,
    CorrectionBackend,
)
from .config import MacOSConfig
from .detector import WrongLayoutDetector
from .errors import BackendUnavailableError, PermissionDeniedError

MAC_KEYCODE_TO_KEY: dict[int, str] = {
    0: "a",
    1: "s",
    2: "d",
    3: "f",
    4: "h",
    5: "g",
    6: "z",
    7: "x",
    8: "c",
    9: "v",
    11: "b",
    12: "q",
    13: "w",
    14: "e",
    15: "r",
    16: "y",
    17: "t",
    30: "]",
    31: "o",
    32: "u",
    33: "[",
    34: "i",
    35: "p",
    37: "l",
    38: "j",
    39: "'",
    40: "k",
    41: ";",
    42: "\\",
    43: ",",
    45: "n",
    46: "m",
}

MAC_KEYCODE_BACKSPACE = 51
MAC_KEYCODE_RETURN = 36
MAC_KEYCODE_TAB = 48
MAC_KEYCODE_SPACE = 49
MAC_KEYCODE_KEYPAD_ENTER = 76
MAC_KEYCODE_F11 = 103
MAC_KEYCODE_F12 = 111

MAC_BOUNDARY_KEYCODES = {
    "space": MAC_KEYCODE_SPACE,
    "tab": MAC_KEYCODE_TAB,
    "enter": MAC_KEYCODE_RETURN,
}

CG_EVENT_KEYDOWN = 10
CG_EVENT_KEYUP = 11
CG_EVENT_TAP_DISABLED_BY_TIMEOUT = 0xFFFFFFFE
CG_EVENT_TAP_DISABLED_BY_USER_INPUT = 0xFFFFFFFF
CG_EVENT_FIELD_KEYBOARD_KEYCODE = 9
CG_EVENT_FIELD_SOURCE_USER_DATA = 42
MAC_EVENT_MARKER = 0x4C434641

CG_FLAG_SHIFT = 1 << 17
CG_FLAG_CONTROL = 1 << 18
CG_FLAG_ALTERNATE = 1 << 19
CG_FLAG_COMMAND = 1 << 20

ENGLISH_INPUT_SOURCE_SUFFIXES = (
    ".us",
    ".abc",
    ".british",
    ".australian",
    ".canadian",
    ".newzealand",
    ".irish",
    ".usinternational",
    ".usextended",
)


def is_english_input_source_id(identifier: str) -> bool:
    lowered = identifier.lower()
    if "persian" in lowered or "farsi" in lowered:
        return False
    return any(lowered.endswith(suffix) for suffix in ENGLISH_INPUT_SOURCE_SUFFIXES)


def is_persian_input_source_id(identifier: str) -> bool:
    lowered = identifier.lower()
    return "persian" in lowered or "farsi" in lowered


class _CoreFoundation:
    def __init__(self) -> None:
        cf = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        ax = ctypes.CDLL(
            "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
        )
        cg = ctypes.CDLL(
            "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
        )
        carbon = ctypes.CDLL(
            "/System/Library/Frameworks/Carbon.framework/Carbon"
        )
        self.cf = cf
        self.ax = ax
        self.cg = cg
        self.carbon = carbon

        cf.CFStringCreateWithCString.argtypes = (
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_uint32,
        )
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringGetCString.argtypes = (
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_long,
            ctypes.c_uint32,
        )
        cf.CFStringGetCString.restype = ctypes.c_ubyte
        cf.CFRelease.argtypes = (ctypes.c_void_p,)
        cf.CFRelease.restype = None
        cf.CFRetain.argtypes = (ctypes.c_void_p,)
        cf.CFRetain.restype = ctypes.c_void_p
        cf.CFArrayGetCount.argtypes = (ctypes.c_void_p,)
        cf.CFArrayGetCount.restype = ctypes.c_long
        cf.CFArrayGetValueAtIndex.argtypes = (ctypes.c_void_p, ctypes.c_long)
        cf.CFArrayGetValueAtIndex.restype = ctypes.c_void_p
        cf.CFDictionaryCreate.argtypes = (
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.c_void_p,
        )
        cf.CFDictionaryCreate.restype = ctypes.c_void_p
        cf.CFMachPortCreateRunLoopSource.argtypes = (
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_long,
        )
        cf.CFMachPortCreateRunLoopSource.restype = ctypes.c_void_p
        cf.CFRunLoopGetCurrent.argtypes = ()
        cf.CFRunLoopGetCurrent.restype = ctypes.c_void_p
        cf.CFRunLoopAddSource.argtypes = (
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        )
        cf.CFRunLoopAddSource.restype = None
        cf.CFRunLoopRemoveSource.argtypes = (
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        )
        cf.CFRunLoopRemoveSource.restype = None
        cf.CFRunLoopRun.argtypes = ()
        cf.CFRunLoopRun.restype = None
        cf.CFRunLoopStop.argtypes = (ctypes.c_void_p,)
        cf.CFRunLoopStop.restype = None

        ax.AXIsProcessTrusted.argtypes = ()
        ax.AXIsProcessTrusted.restype = ctypes.c_ubyte
        ax.AXIsProcessTrustedWithOptions.argtypes = (ctypes.c_void_p,)
        ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_ubyte

        carbon.TISCreateInputSourceList.argtypes = (
            ctypes.c_void_p,
            ctypes.c_ubyte,
        )
        carbon.TISCreateInputSourceList.restype = ctypes.c_void_p
        carbon.TISGetInputSourceProperty.argtypes = (
            ctypes.c_void_p,
            ctypes.c_void_p,
        )
        carbon.TISGetInputSourceProperty.restype = ctypes.c_void_p
        carbon.TISCopyCurrentKeyboardInputSource.argtypes = ()
        carbon.TISCopyCurrentKeyboardInputSource.restype = ctypes.c_void_p
        carbon.TISSelectInputSource.argtypes = (ctypes.c_void_p,)
        carbon.TISSelectInputSource.restype = ctypes.c_int

        cg.CGEventTapCreate.argtypes = (
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint64,
            ctypes.c_void_p,
            ctypes.c_void_p,
        )
        cg.CGEventTapCreate.restype = ctypes.c_void_p
        cg.CGEventTapEnable.argtypes = (ctypes.c_void_p, ctypes.c_ubyte)
        cg.CGEventTapEnable.restype = None
        cg.CGEventGetIntegerValueField.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        cg.CGEventGetIntegerValueField.restype = ctypes.c_int64
        cg.CGEventSetIntegerValueField.argtypes = (
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_int64,
        )
        cg.CGEventSetIntegerValueField.restype = None
        cg.CGEventGetFlags.argtypes = (ctypes.c_void_p,)
        cg.CGEventGetFlags.restype = ctypes.c_uint64
        cg.CGEventGetType.argtypes = (ctypes.c_void_p,)
        cg.CGEventGetType.restype = ctypes.c_uint32
        cg.CGEventCreateKeyboardEvent.argtypes = (
            ctypes.c_void_p,
            ctypes.c_uint16,
            ctypes.c_ubyte,
        )
        cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
        cg.CGEventKeyboardSetUnicodeString.argtypes = (
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_uint16),
        )
        cg.CGEventKeyboardSetUnicodeString.restype = None
        cg.CGEventPost.argtypes = (ctypes.c_uint32, ctypes.c_void_p)
        cg.CGEventPost.restype = None

        self._cf_run_loop_common_modes = ctypes.c_void_p.in_dll(
            cf, "kCFRunLoopCommonModes"
        )
        self._tis_input_source_id = ctypes.c_void_p.in_dll(
            carbon, "kTISPropertyInputSourceID"
        )


def _require_macos() -> None:
    if sys.platform != "darwin":
        raise BackendUnavailableError("The macOS backend can only run on macOS.")


def _framework() -> _CoreFoundation:
    _require_macos()
    return _CoreFoundation()


def _cf_string(libs: _CoreFoundation, value: str) -> ctypes.c_void_p:
    pointer = libs.cf.CFStringCreateWithCString(None, value.encode("utf-8"), 0x08000100)
    if not pointer:
        raise OSError("Could not create a CoreFoundation string")
    return ctypes.c_void_p(pointer)


def _python_string(libs: _CoreFoundation, value: int | ctypes.c_void_p) -> str:
    if not value:
        return ""
    buffer = ctypes.create_string_buffer(1024)
    if not libs.cf.CFStringGetCString(value, buffer, len(buffer), 0x08000100):
        return ""
    return buffer.value.decode("utf-8", "replace")


def is_accessibility_trusted(prompt: bool = False) -> bool:
    if sys.platform != "darwin":
        return False
    try:
        libs = _framework()
    except OSError:
        return False
    if not prompt:
        return bool(libs.ax.AXIsProcessTrusted())
    try:
        key_name = _cf_string(libs, "AXTrustedCheckOptionPrompt")
        key_pointer = ctypes.c_void_p.in_dll(libs.ax, "kAXTrustedCheckOptionPrompt")
        value_pointer = ctypes.c_void_p.in_dll(libs.cf, "kCFBooleanTrue")
        keys = (ctypes.c_void_p * 1)(key_pointer.value or key_name)
        values = (ctypes.c_void_p * 1)(value_pointer.value)
        options = libs.cf.CFDictionaryCreate(
            None, keys, values, 1, None, None
        )
        try:
            if options:
                return bool(libs.ax.AXIsProcessTrustedWithOptions(options))
        finally:
            if options:
                libs.cf.CFRelease(options)
    except Exception:
        logging.debug("Accessibility prompt API unavailable; using status check", exc_info=True)
    return bool(libs.ax.AXIsProcessTrusted())


def list_input_source_ids() -> list[str]:
    _require_macos()
    libs = _framework()
    array = libs.carbon.TISCreateInputSourceList(None, 0)
    if not array:
        return []
    result: list[str] = []
    try:
        count = libs.cf.CFArrayGetCount(array)
        property_key = ctypes.c_void_p(libs._tis_input_source_id.value)
        for index in range(count):
            source = libs.cf.CFArrayGetValueAtIndex(array, index)
            identifier = libs.carbon.TISGetInputSourceProperty(source, property_key)
            if identifier:
                result.append(_python_string(libs, identifier))
    finally:
        libs.cf.CFRelease(array)
    return result


def _current_input_source_id(libs: _CoreFoundation) -> str:
    source = libs.carbon.TISCopyCurrentKeyboardInputSource()
    if not source:
        return ""
    try:
        property_key = ctypes.c_void_p(libs._tis_input_source_id.value)
        identifier = libs.carbon.TISGetInputSourceProperty(source, property_key)
        return _python_string(libs, identifier)
    finally:
        libs.cf.CFRelease(source)


def _copy_persian_input_source(
    libs: _CoreFoundation,
    configured_id: str | None,
) -> tuple[ctypes.c_void_p | None, str]:
    array = libs.carbon.TISCreateInputSourceList(None, 0)
    if not array:
        return None, ""
    try:
        count = libs.cf.CFArrayGetCount(array)
        property_key = ctypes.c_void_p(libs._tis_input_source_id.value)
        selected: ctypes.c_void_p | None = None
        selected_id = ""
        for index in range(count):
            source = libs.cf.CFArrayGetValueAtIndex(array, index)
            identifier = _python_string(
                libs,
                libs.carbon.TISGetInputSourceProperty(source, property_key),
            )
            matches = (
                identifier == configured_id
                if configured_id
                else is_persian_input_source_id(identifier)
            )
            if matches:
                selected = ctypes.c_void_p(libs.cf.CFRetain(source))
                selected_id = identifier
                break
        return selected, selected_id
    finally:
        libs.cf.CFRelease(array)


CGEventTapCallBack = ctypes.CFUNCTYPE(
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_uint32,
    ctypes.c_void_p,
    ctypes.c_void_p,
)


class MacOSKeyboardCorrector(CorrectionBackend):
    name = "macos"
    capabilities = BackendCapabilities(
        global_capture=True,
        layout_switching=True,
        unicode_injection=True,
        requires_accessibility_permission=True,
    )

    def __init__(
        self,
        detector: WrongLayoutDetector,
        config: MacOSConfig | None = None,
        callbacks: BackendCallbacks | None = None,
    ) -> None:
        super().__init__(callbacks)
        self.detector = detector
        self.config = config or MacOSConfig()
        try:
            self._boundary_keycodes = {
                MAC_BOUNDARY_KEYCODES[name.lower()] for name in self.config.boundary_keys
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
        self._libs: _CoreFoundation | None = None
        self._tap = None
        self._run_loop = None
        self._source = None
        self._run_loop_source = None
        self._callback = CGEventTapCallBack(self._event_callback)
        self._suppressed_keyups: set[int] = set()
        self._rewriting = False
        self._persian_source_id = ""

    def start(self, *, on_ready: Callable[[], None] | None = None) -> None:
        with self._state_lock:
            if self.state in (
                BackendState.STARTING,
                BackendState.RUNNING,
                BackendState.PAUSED,
                BackendState.STOPPING,
            ):
                raise RuntimeError("The macOS keyboard backend is already active")
            self._ready.clear()
            self._stop_requested = False
            self._error = None
            self._on_ready = on_ready
            self._transition(BackendState.STARTING)
            self._thread = threading.Thread(
                target=self._run_loop_main,
                name="lang-checker-macos",
                daemon=True,
            )
            self._thread.start()
        self._ready.wait()
        if self._error is not None:
            error = self._error
            self._error = None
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
            self._stop_run_loop()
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

    def _stop_run_loop(self) -> None:
        if self._libs is not None and self._run_loop:
            try:
                self._libs.cf.CFRunLoopStop(self._run_loop)
            except Exception:
                logging.exception("Could not stop the macOS run loop")

    def _run_loop_main(self) -> None:
        try:
            _require_macos()
            if not is_accessibility_trusted(prompt=True):
                raise PermissionDeniedError(
                    "macOS Accessibility permission is required for global correction.",
                    hint="Open System Settings > Privacy & Security > Accessibility, "
                    "enable Lang Checker (or its terminal while running from source), "
                    "then restart it.",
                )
            libs = _framework()
            self._libs = libs
            source, source_id = _copy_persian_input_source(
                libs, self.config.persian_input_source_id
            )
            if source is None:
                raise BackendUnavailableError(
                    "No enabled Persian keyboard input source was found. Add one in "
                    "System Settings > Keyboard, or set macos.persian_input_source_id."
                )
            self._source = source
            self._persian_source_id = source_id
            if self.config.require_english_layout:
                current = _current_input_source_id(libs)
                if not is_english_input_source_id(current):
                    logging.warning(
                        "Current input source is not recognized as English (%s); "
                        "correction only runs while an English input source is active.",
                        current or "unknown",
                    )

            event_mask = (1 << CG_EVENT_KEYDOWN) | (1 << CG_EVENT_KEYUP)
            tap = libs.cg.CGEventTapCreate(
                1,
                0,
                0,
                event_mask,
                ctypes.cast(self._callback, ctypes.c_void_p),
                None,
            )
            if not tap:
                raise PermissionDeniedError(
                    "macOS refused to create the keyboard event tap.",
                    hint="Check Accessibility permission for this application or terminal.",
                )
            self._tap = tap
            run_loop_source = libs.cf.CFMachPortCreateRunLoopSource(None, tap, 0)
            if not run_loop_source:
                raise BackendUnavailableError("Could not create a macOS run loop source.")
            self._run_loop_source = run_loop_source
            run_loop = libs.cf.CFRunLoopGetCurrent()
            self._run_loop = run_loop
            common_modes = libs._cf_run_loop_common_modes.value
            libs.cf.CFRunLoopAddSource(run_loop, run_loop_source, common_modes)
            libs.cg.CGEventTapEnable(tap, 1)
            self._transition(BackendState.RUNNING)
            if self._on_ready is not None:
                self._on_ready()
            self._ready.set()
            if not self._stop_requested:
                libs.cf.CFRunLoopRun()
        except BaseException as exc:
            self._error = exc
            if self._ready.is_set() and not self._stop_requested:
                self._transition(BackendState.FAILED)
        finally:
            self._ready.set()
            self._cleanup()
            self._buffer.clear()
            if self.state not in (BackendState.FAILED, BackendState.STOPPED):
                self._transition(BackendState.STOPPED)

    def _cleanup(self) -> None:
        libs = self._libs
        if libs is not None:
            if self._run_loop and self._run_loop_source:
                try:
                    libs.cf.CFRunLoopRemoveSource(
                        self._run_loop,
                        self._run_loop_source,
                        libs._cf_run_loop_common_modes.value,
                    )
                except Exception:
                    pass
            if self._tap:
                try:
                    libs.cg.CGEventTapEnable(self._tap, 0)
                except Exception:
                    pass
            if self._run_loop_source:
                libs.cf.CFRelease(self._run_loop_source)
            if self._tap:
                libs.cf.CFRelease(self._tap)
            if self._source:
                libs.cf.CFRelease(self._source)
        for name in ("_run_loop_source", "_tap", "_source", "_run_loop"):
            setattr(self, name, None)

    def _post_key_event(self, keycode: int, key_down: bool) -> None:
        libs = self._libs
        assert libs is not None
        event = libs.cg.CGEventCreateKeyboardEvent(None, keycode, 1 if key_down else 0)
        if not event:
            raise OSError("Could not create a macOS keyboard event")
        try:
            libs.cg.CGEventSetIntegerValueField(
                event, CG_EVENT_FIELD_SOURCE_USER_DATA, MAC_EVENT_MARKER
            )
            libs.cg.CGEventPost(0, event)
        finally:
            libs.cf.CFRelease(event)

    def _tap_key(self, keycode: int) -> None:
        self._post_key_event(keycode, True)
        self._post_key_event(keycode, False)

    def _post_unicode(self, text: str) -> None:
        libs = self._libs
        assert libs is not None
        encoded = text.encode("utf-16-le")
        units = (ctypes.c_uint16 * (len(encoded) // 2)).from_buffer_copy(encoded)
        for key_down in (True, False):
            event = libs.cg.CGEventCreateKeyboardEvent(None, 0, 1 if key_down else 0)
            if not event:
                raise OSError("Could not create a macOS Unicode event")
            try:
                libs.cg.CGEventSetIntegerValueField(
                    event, CG_EVENT_FIELD_SOURCE_USER_DATA, MAC_EVENT_MARKER
                )
                libs.cg.CGEventKeyboardSetUnicodeString(event, len(units), units)
                libs.cg.CGEventPost(0, event)
            finally:
                libs.cf.CFRelease(event)

    def _select_persian_source(self) -> None:
        libs = self._libs
        if libs is None or self._source is None:
            raise BackendUnavailableError("Persian input source is unavailable")
        status = libs.carbon.TISSelectInputSource(self._source)
        if status != 0:
            raise OSError(f"TISSelectInputSource failed with status {status}")

    def _rewrite(self, original: str, persian: str, boundary_keycode: int) -> bool:
        self._rewriting = True
        try:
            for _ in range(len(original)):
                self._tap_key(MAC_KEYCODE_BACKSPACE)
            self._select_persian_source()
            self._post_unicode(persian)
            self._tap_key(boundary_keycode)
            logging.info("Corrected a word")
            logging.debug("Correction %r -> %r", original, persian)
            callback = self.callbacks.on_correction
            if callback is not None:
                try:
                    callback(original, persian)
                except Exception:
                    logging.exception("Correction callback failed")
            return True
        except Exception:
            logging.exception("Could not rewrite candidate")
            return False
        finally:
            self._rewriting = False

    def _event_callback(
        self,
        proxy: int,
        event_type: int,
        event: int,
        user_info: int,
    ) -> int:
        try:
            if event_type in (
                CG_EVENT_TAP_DISABLED_BY_TIMEOUT,
                CG_EVENT_TAP_DISABLED_BY_USER_INPUT,
            ):
                if self._tap:
                    assert self._libs is not None
                    self._libs.cg.CGEventTapEnable(self._tap, 1)
                return event
            if not event:
                return event
            libs = self._libs
            if libs is None:
                return event
            if (
                libs.cg.CGEventGetIntegerValueField(
                    event, CG_EVENT_FIELD_SOURCE_USER_DATA
                )
                == MAC_EVENT_MARKER
            ):
                return event
            keycode = int(
                libs.cg.CGEventGetIntegerValueField(
                    event, CG_EVENT_FIELD_KEYBOARD_KEYCODE
                )
            )
            is_key_down = event_type == CG_EVENT_KEYDOWN
            if not is_key_down:
                if keycode in self._suppressed_keyups:
                    self._suppressed_keyups.discard(keycode)
                    return 0
                return event
            if keycode in self._suppressed_keyups:
                return 0
            flags = int(libs.cg.CGEventGetFlags(event))
            if keycode in (MAC_KEYCODE_F11, MAC_KEYCODE_F12) and (
                flags & CG_FLAG_CONTROL and flags & CG_FLAG_ALTERNATE
            ):
                self._buffer.clear()
                if keycode == MAC_KEYCODE_F11:
                    if self.state is BackendState.PAUSED:
                        self.resume()
                    else:
                        self.pause()
                else:
                    logging.info("Exiting Lang Checker")
                    callback = self.callbacks.on_exit
                    if callback is not None:
                        try:
                            callback()
                        except Exception:
                            logging.exception("Exit callback failed")
                    self.stop()
                return 0
            if self.state is not BackendState.RUNNING:
                self._buffer.clear()
                return event
            if self._rewriting:
                self._buffer.clear()
                return event
            if flags & (
                CG_FLAG_SHIFT | CG_FLAG_CONTROL | CG_FLAG_ALTERNATE | CG_FLAG_COMMAND
            ):
                self._buffer.clear()
                return event
            if keycode == MAC_KEYCODE_BACKSPACE:
                if self._buffer:
                    self._buffer.pop()
                return event
            if keycode in self._boundary_keycodes:
                word = "".join(self._buffer)
                self._buffer.clear()
                if not word:
                    return event
                if self.config.require_english_layout and not is_english_input_source_id(
                    _current_input_source_id(libs)
                ):
                    return event
                analysis = self.detector.analyze(word)
                logging.debug(
                    "Candidate %r -> %r: %s", word, analysis.persian, analysis.reason
                )
                if not analysis.should_correct:
                    return event
                if self._rewrite(word, analysis.persian, keycode):
                    self._suppressed_keyups.add(keycode)
                    return 0
                return event
            key = MAC_KEYCODE_TO_KEY.get(keycode)
            if key is not None:
                if not self.config.require_english_layout or is_english_input_source_id(
                    _current_input_source_id(libs)
                ):
                    if len(self._buffer) < self.detector.config.maximum_length + 1:
                        self._buffer.append(key)
                    else:
                        self._buffer.clear()
                else:
                    self._buffer.clear()
            else:
                self._buffer.clear()
            return event
        except Exception:
            logging.exception("macOS event callback failed")
            return event
