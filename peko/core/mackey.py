"""macOS 全局键盘监听：用 ctypes 直接调用系统自带的 CoreGraphics / CoreFoundation。

为什么不走 pynput：pynput 的 mac 后端建立在 pyobjc 之上，而 pyobjc 是一组动态
加载的原生二进制扩展，被 PyInstaller 打进 .app 后反复出现原生层崩溃——进程直接
被 SIGTRAP 掉，Python 的 excepthook 根本拦不住，表现就是「一开键盘模式就闪退」。

这里只用标准库 ctypes 调系统框架，包里不多带任何第三方二进制，行为完全可控。
本模块在非 macOS 上导入是安全的（不会去加载框架）。
"""
from __future__ import annotations

import ctypes
import sys
import threading
from typing import Callable, Optional, Tuple

# ---- CoreGraphics 常量（CGEventTypes.h / CGEventTypesInternal.h）----
_CG_SESSION_EVENT_TAP = 1        # kCGSessionEventTap：收当前登录会话里所有进程的键
_CG_HEAD_INSERT_EVENT_TAP = 0    # kCGHeadInsertEventTap
_CG_EVENT_TAP_OPTION_DEFAULT = 0  # 监听但放行事件，不吞键

_KEY_DOWN = 10                   # kCGEventKeyDown
_KEY_UP = 11                     # kCGEventKeyUp
_TAP_DISABLED_BY_TIMEOUT = 0xFFFFFFFE  # kCGEventTapDisabledByTimeout
_KEYCODE_FIELD = 9               # kCGKeyboardEventKeycode
_MASK_KEYS = (1 << _KEY_DOWN) | (1 << _KEY_UP)

_CALLBACK = ctypes.CFUNCTYPE(
    ctypes.c_void_p,  # 返回值：原事件（放行）或 None（吞掉）
    ctypes.c_void_p,  # CGEventTapProxy
    ctypes.c_uint32,  # CGEventType
    ctypes.c_void_p,  # CGEventRef
    ctypes.c_void_p,  # userInfo
)

_cg = None
_cf = None


def _core_graphics():
    global _cg
    if _cg is None:
        lib = ctypes.CDLL(
            "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
        )
        lib.CGPreflightListenEventAccess.restype = ctypes.c_bool
        lib.CGPreflightListenEventAccess.argtypes = []
        lib.CGEventTapCreate.restype = ctypes.c_void_p
        lib.CGEventTapCreate.argtypes = [
            ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.c_uint64, _CALLBACK, ctypes.c_void_p,
        ]
        lib.CGEventTapEnable.restype = ctypes.c_bool
        lib.CGEventTapEnable.argtypes = [ctypes.c_void_p, ctypes.c_bool]
        lib.CGEventGetIntegerValueField.restype = ctypes.c_int64
        lib.CGEventGetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        _cg = lib
    return _cg


def _core_foundation():
    global _cf
    if _cf is None:
        lib = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        lib.CFMachPortCreateRunLoopSource.restype = ctypes.c_void_p
        lib.CFMachPortCreateRunLoopSource.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long,
        ]
        lib.CFRunLoopGetCurrent.restype = ctypes.c_void_p
        lib.CFRunLoopAddSource.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        lib.CFRunLoopRemoveSource.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        lib.CFRunLoopStop.argtypes = [ctypes.c_void_p]
        lib.CFRunLoopRun.restype = None
        # kCFRunLoopCommonModes 是导出的 CFStringRef 常量，取它的值当 mode 传进去
        lib._common_modes = ctypes.c_void_p.in_dll(lib, "kCFRunLoopCommonModes").value
        _cf = lib
    return _cf


def preflight_listen_access() -> bool:
    """系统是否已给本 app「输入监控」授权。

    只查询、不弹框：CGRequestListenEventAccess() 会弹系统模态框，在 Qt 主线程
    里同步调用会和主循环打架直接崩，所以这里绝不调用它，授权交给用户手动勾。
    """
    return bool(_core_graphics().CGPreflightListenEventAccess())


# ---------------------------------------------------------------------------
# 虚拟键码 → (字符, 键名)。mac 的 keycode 是 ANSI 虚拟键码，与修饰键无关，
# 所以字母数字统一给「按键本身」的字符，Shift+1 出什么符号都点亮键帽 1。
# 键名沿用 pynput 的命名，直接套用 bongo_keys 里的左右手 / 键帽表。
# ---------------------------------------------------------------------------

# 字母 / 数字行 / 标点（US ANSI 布局的位置码）
_CHARS = {
    0: "a", 1: "s", 2: "d", 3: "f", 4: "h", 5: "g", 6: "z", 7: "x", 8: "c", 9: "v",
    10: "b", 11: "q", 12: "w", 13: "e", 14: "r", 15: "y", 16: "t",
    17: "1", 18: "2", 19: "3", 20: "4", 21: "6", 22: "5", 24: "=", 25: "9", 26: "7",
    27: "-", 28: "8", 29: "0", 30: "]", 31: "o", 32: "u", 33: "[", 34: "i", 35: "p",
    37: "l", 39: "'", 40: "k", 41: ";", 42: "\\", 43: ",", 44: "/", 45: "n", 46: "m",
    47: ".", 50: "`",
    # 小键盘数字：点亮数字行同款键帽
    82: "0", 83: "1", 84: "2", 85: "3", 86: "4", 87: "5", 88: "6", 89: "7", 91: "8", 92: "9",
}

_NAMES = {
    48: "tab", 49: "space", 51: "backspace", 53: "esc",
    36: "enter", 76: "enter",  # 主键盘回车 / 小键盘回车
    55: "cmd_l", 54: "cmd_r",
    56: "shift_l", 60: "shift_r",
    57: "caps_lock",
    58: "alt_l", 61: "alt_r",
    59: "ctrl_l", 62: "ctrl_r",
    116: "page_up", 121: "page_down", 115: "home", 119: "end",
    123: "left", 124: "right", 125: "down", 126: "up",
    122: "f1", 120: "f2", 99: "f3", 118: "f4", 96: "f5", 97: "f6",
    98: "f7", 101: "f8", 103: "f9", 109: "f10", 106: "f11", 107: "f12",
}

_CHARS_LOWER = {code: ch.lower() for code, ch in _CHARS.items()}


def describe_key(keycode: int) -> Tuple[Optional[str], Optional[str]]:
    """把虚拟键码转成 (字符, 键名)，供 bongo_keys.side_for / cap_for 使用。"""
    name = _NAMES.get(keycode)
    if name:
        return None, name
    char = _CHARS_LOWER.get(keycode)
    if char is not None:
        return char, None
    return None, None


class MacKeyTap:
    """在后台线程里跑一个 CGEventTap 的 runloop。

    on_key(keycode, pressed) 在监听线程里被调用，里面不要直接碰 Qt 对象，
    由调用方排队回主线程。
    """

    def __init__(self, on_key: Callable[[int, bool], None]):
        self._on_key = on_key
        self._callback = _CALLBACK(self._handle)  # 必须持引用，否则回调对象被回收
        self._tap = None
        self._source = None
        self._loop = None
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self.error = ""

    def _handle(self, proxy, event_type, event, user_info):
        try:
            if event_type == _TAP_DISABLED_BY_TIMEOUT:
                # 回调处理慢了系统会停掉 tap，重新打开即可
                if self._tap:
                    _core_graphics().CGEventTapEnable(self._tap, True)
            elif event_type == _KEY_DOWN or event_type == _KEY_UP:
                code = _core_graphics().CGEventGetIntegerValueField(event, _KEYCODE_FIELD)
                self._on_key(int(code), event_type == _KEY_DOWN)
        except Exception:
            # 回调里任何异常都不能往外抛，否则会穿过 C 边界
            pass
        return event

    def start(self, timeout: float = 3.0) -> bool:
        """建 tap 并开始监听，成功返回 True；失败原因在 self.error。"""
        if sys.platform != "darwin":
            self.error = "仅支持 macOS"
            return False
        self._thread = threading.Thread(target=self._run, name="peko-keytap", daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        return not self.error and self._tap is not None

    def _run(self) -> None:
        try:
            cg = _core_graphics()
            cf = _core_foundation()
            tap = cg.CGEventTapCreate(
                _CG_SESSION_EVENT_TAP, _CG_HEAD_INSERT_EVENT_TAP,
                _CG_EVENT_TAP_OPTION_DEFAULT, _MASK_KEYS, self._callback, None,
            )
            if not tap:
                self.error = "CGEventTapCreate 返回空（输入监控未授权或被系统拒绝）"
                self._ready.set()
                return
            self._tap = tap
            self._source = cf.CFMachPortCreateRunLoopSource(None, tap, 0)
            self._loop = cf.CFRunLoopGetCurrent()
            cf.CFRunLoopAddSource(self._loop, self._source, cf._common_modes)
            self._ready.set()
            cf.CFRunLoopRun()
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"
            self._ready.set()

    def stop(self) -> None:
        """停掉监听线程，可重复调用。"""
        try:
            if self._loop:
                _core_foundation().CFRunLoopStop(self._loop)
            if self._thread is not None:
                self._thread.join(timeout=1.0)
        except Exception:
            pass
        self._thread = None
