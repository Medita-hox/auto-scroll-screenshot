import os
import re
import sys
import json
import time
import shutil
import ctypes
import threading
from datetime import datetime
from ctypes import wintypes

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageGrab, ImageChops, ImageStat

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG_PATH = os.path.join(BASE_DIR, "scroll_config.json")
PREVIEW_PATH = os.path.join(BASE_DIR, "last_preview.png")
CAPTURES_ROOT = os.path.join(BASE_DIR, "captures")
EXAM_BACKUP_ROOT = os.path.join(BASE_DIR, "saved_exam_files")
EXAM_SRC_DEFAULT = r"C:\Exam"
APP_TITLE = "MemoTool"

EXAM_FILE_EXTS = {
    ".c", ".cpp", ".h", ".hpp", ".py", ".java",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".mdb", ".accdb", ".txt", ".in", ".out", ".dat",
    ".png", ".jpg", ".jpeg", ".pdf", ".md", ".csv", ".json",
}

SCROLL_MODES = [
    "滚轮(SendInput)",
    "PageDown键",
    "方向键↓",
    "滚轮(WM_MOUSEWHEEL)",
]
KEYBOARD_MODES = {"PageDown键", "方向键↓"}
MODE_DEFAULT_STEPS = {
    "滚轮(SendInput)": 4,
    "PageDown键": 1,
    "方向键↓": 12,
    "滚轮(WM_MOUSEWHEEL)": 4,
}
MODE_STEP_LABEL = {
    "滚轮(SendInput)": "每次滚轮格数:",
    "PageDown键": "每次按翻页次数:",
    "方向键↓": "每次按↓次数:",
    "滚轮(WM_MOUSEWHEEL)": "每次滚轮格数:",
}


class FailSafeStop(Exception):
    pass


# ==================== Win32 原生接口 ====================

if sys.platform == "win32":
    INPUT_MOUSE = 0
    INPUT_KEYBOARD = 1
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_WHEEL = 0x0800
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002
    WM_MOUSEWHEEL = 0x020A
    WHEEL_DELTA = 120
    GA_ROOT = 2
    VK_F8 = 0x77
    VK_F9 = 0x78
    VK_NEXT = 0x22
    VK_DOWN = 0x28

    FLASHW_TRAY = 0x00000002
    FLASHW_TIMERNOFG = 0x0000000C

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    TOKEN_QUERY = 0x0008
    TOKEN_ELEVATION_CLASS = 20
    ERROR_ACCESS_DENIED = 5

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [
            ("mi", MOUSEINPUT),
            ("ki", KEYBDINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("u", _INPUTUNION),
        ]

    class FLASHWINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("hwnd", wintypes.HWND),
            ("dwFlags", wintypes.DWORD),
            ("uCount", wintypes.UINT),
            ("dwTimeout", wintypes.DWORD),
        ]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    user32.MapVirtualKeyW.restype = wintypes.UINT
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user32.SetCursorPos.restype = wintypes.BOOL
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = wintypes.SHORT
    user32.WindowFromPoint.argtypes = [wintypes.POINT]
    user32.WindowFromPoint.restype = wintypes.HWND
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.FlashWindowEx.argtypes = [ctypes.POINTER(FLASHWINFO)]
    user32.FlashWindowEx.restype = wintypes.BOOL

    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL
else:
    user32 = kernel32 = advapi32 = shell32 = None
    VK_F8 = 0x77
    VK_F9 = 0x78


def set_dpi_aware():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                user32.SetProcessDPIAware()
            except Exception:
                pass


def is_vk_pressed(vk):
    """仅检测 0x8000（当前按下态），配合 15ms 轮询避免 0x0001 误报与短按漏检"""
    if user32 is None:
        return False
    try:
        return (user32.GetAsyncKeyState(vk) & 0x8000) != 0
    except Exception:
        return False


def get_cursor_pos():
    if user32 is None:
        return (0, 0)
    pt = wintypes.POINT()
    if user32.GetCursorPos(ctypes.byref(pt)):
        return (int(pt.x), int(pt.y))
    return (0, 0)


def check_failsafe():
    """仅主屏左上角 (0..2, 0..2) 触发急停，避免多屏负坐标误判"""
    if user32 is None:
        return
    x, y = get_cursor_pos()
    if 0 <= x <= 2 and 0 <= y <= 2:
        raise FailSafeStop("触发左上角急停")


def is_self_admin():
    if shell32 is None:
        return False
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def get_root_hwnd_at(x, y):
    if user32 is None:
        return 0
    hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    if not hwnd:
        return 0
    root = user32.GetAncestor(hwnd, GA_ROOT)
    return int(root or hwnd)


def get_foreground_root_hwnd():
    if user32 is None:
        return 0
    fg = user32.GetForegroundWindow()
    if not fg:
        return 0
    root = user32.GetAncestor(fg, GA_ROOT)
    return int(root or fg)


def get_hwnd_pid(hwnd):
    if user32 is None or not hwnd:
        return 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    return int(pid.value)


def flash_taskbar_silent(tk_root):
    """若本窗口当前未在前台，静默闪烁任务栏图标提醒（零声音）"""
    if user32 is None:
        return
    try:
        child = wintypes.HWND(tk_root.winfo_id())
        hwnd = user32.GetAncestor(child, GA_ROOT) or child
        if not hwnd:
            return
        if int(get_foreground_root_hwnd()) == int(hwnd):
            return
        info = FLASHWINFO()
        info.cbSize = ctypes.sizeof(FLASHWINFO)
        info.hwnd = hwnd
        info.dwFlags = FLASHW_TRAY | FLASHW_TIMERNOFG
        info.uCount = 3
        info.dwTimeout = 0
        user32.FlashWindowEx(ctypes.byref(info))
    except Exception:
        pass


def is_hwnd_elevated_mismatch(hwnd):
    if user32 is None or not hwnd or is_self_admin():
        return False
    pid = get_hwnd_pid(hwnd)
    if not pid or pid == os.getpid():
        return False
    hproc = None
    htoken = None
    try:
        ctypes.set_last_error(0)
        hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not hproc:
            return ctypes.get_last_error() == ERROR_ACCESS_DENIED

        htoken = wintypes.HANDLE()
        ctypes.set_last_error(0)
        if not advapi32.OpenProcessToken(hproc, TOKEN_QUERY, ctypes.byref(htoken)):
            return ctypes.get_last_error() == ERROR_ACCESS_DENIED

        elev = wintypes.DWORD(0)
        ret_len = wintypes.DWORD(0)
        ok = advapi32.GetTokenInformation(
            htoken, TOKEN_ELEVATION_CLASS, ctypes.byref(elev), ctypes.sizeof(elev), ctypes.byref(ret_len)
        )
        return bool(ok and elev.value != 0)
    except Exception:
        return False
    finally:
        if htoken:
            kernel32.CloseHandle(htoken)
        if hproc:
            kernel32.CloseHandle(hproc)


def grab_region(region):
    rx, ry, rw, rh = region
    bbox = (rx, ry, rx + rw, ry + rh)
    try:
        return ImageGrab.grab(bbox=bbox, all_screens=True)
    except TypeError:
        return ImageGrab.grab(bbox=bbox)


def click_at(x, y):
    if user32 is None:
        return False
    check_failsafe()
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.03)
    arr = (INPUT * 2)()
    arr[0].type = INPUT_MOUSE
    arr[0].u.mi.dwFlags = MOUSEEVENTF_LEFTDOWN
    arr[1].type = INPUT_MOUSE
    arr[1].u.mi.dwFlags = MOUSEEVENTF_LEFTUP
    return int(user32.SendInput(2, arr, ctypes.sizeof(INPUT))) == 2


def send_wheel_sendinput(delta):
    if user32 is None:
        return False
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.u.mi.mouseData = ctypes.c_uint32(delta).value
    inp.u.mi.dwFlags = MOUSEEVENTF_WHEEL
    return int(user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))) == 1


def send_key_sendinput(vk, extended=True):
    """附带硬件扫描码 wScan，提高对老式桌面/内嵌控件的兼容性"""
    if user32 is None:
        return False
    scan = int(user32.MapVirtualKeyW(vk, 0))
    flag = KEYEVENTF_EXTENDEDKEY if extended else 0
    arr = (INPUT * 2)()
    arr[0].type = INPUT_KEYBOARD
    arr[0].u.ki.wVk = vk
    arr[0].u.ki.wScan = scan
    arr[0].u.ki.dwFlags = flag
    arr[1].type = INPUT_KEYBOARD
    arr[1].u.ki.wVk = vk
    arr[1].u.ki.wScan = scan
    arr[1].u.ki.dwFlags = flag | KEYEVENTF_KEYUP
    return int(user32.SendInput(2, arr, ctypes.sizeof(INPUT))) == 2


def post_wheel_at_point(x, y, delta):
    if user32 is None:
        return False
    hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    if not hwnd:
        return False
    wparam = (int(delta) & 0xFFFF) << 16
    lparam = ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)
    return bool(user32.PostMessageW(hwnd, WM_MOUSEWHEEL, wparam, lparam))


def focus_point_for_mode(region, mode):
    rx, ry, rw, rh = region
    fx = rx + int(rw * 0.82)
    fy = ry + int(rh * (0.85 if mode == "方向键↓" else 0.50))
    return fx, fy


def perform_scroll(mode, region, steps, should_stop):
    fx, fy = focus_point_for_mode(region, mode)
    sent_ok = 0

    if mode == "滚轮(SendInput)":
        check_failsafe()
        if user32 is not None:
            user32.SetCursorPos(int(fx), int(fy))
        for _ in range(steps):
            if should_stop():
                return True, ""
            check_failsafe()
            if send_wheel_sendinput(-WHEEL_DELTA):
                sent_ok += 1
            time.sleep(0.04)
        if sent_ok == 0:
            return False, "SendInput 发送失败，疑似被系统权限拦截（请右键以管理员身份运行）"
        return True, ""

    if mode == "滚轮(WM_MOUSEWHEEL)":
        check_failsafe()
        if user32 is not None:
            user32.SetCursorPos(int(fx), int(fy))
        for _ in range(steps):
            if should_stop():
                return True, ""
            check_failsafe()
            if post_wheel_at_point(fx, fy, -WHEEL_DELTA):
                sent_ok += 1
            time.sleep(0.04)
        if sent_ok == 0:
            return False, "WM_MOUSEWHEEL 发送失败，请换其他滚动方式或管理员运行"
        return True, ""

    if mode == "PageDown键":
        for _ in range(steps):
            if should_stop():
                return True, ""
            check_failsafe()
            if send_key_sendinput(VK_NEXT, extended=True):
                sent_ok += 1
            time.sleep(0.06)
        if sent_ok == 0:
            return False, "PageDown 模拟按键失败，请右键以管理员身份运行"
        return True, ""

    if mode == "方向键↓":
        for _ in range(steps):
            if should_stop():
                return True, ""
            check_failsafe()
            if send_key_sendinput(VK_DOWN, extended=True):
                sent_ok += 1
            time.sleep(0.025)
        if sent_ok == 0:
            return False, "方向键↓ 模拟按键失败，请右键以管理员身份运行"
        return True, ""

    return False, f"未知滚动方式: {mode}"


# ==================== 预检、判底、PDF 与素材备份 ====================

def precheck_region_content(region, save_preview_path=None):
    """检查定位区域是否包含有效文字内容，并保存预览图供零遮罩核对"""
    try:
        img = grab_region(region)
        if save_preview_path:
            try:
                img.save(save_preview_path, compress_level=1)
            except OSError:
                pass
        gray = img.convert("L")
        std = ImageStat.Stat(gray).stddev[0]
        if std < 3.5:
            return False, f"定位区域几乎是纯色空白（方差 {std:.1f}），可点「查看预览」确认后重定"
        return True, ""
    except Exception:
        return True, ""


def is_same_page(img1, img2):
    """无条件归一化到 1000px 宽度再判底，确保各分辨率下阈值与光标容差一致"""
    a = img1.convert("L")
    b = img2.convert("L")
    if a.size != b.size:
        return False

    target_w = 1000
    nh = max(1, int(round(a.height * (target_w / max(1, a.width)))))
    resample = getattr(Image, "Resampling", Image).BILINEAR
    if a.width != target_w:
        a = a.resize((target_w, nh), resample)
        b = b.resize((target_w, nh), resample)

    diff = ImageChops.difference(a, b)
    mask = diff.point(lambda p: 255 if p > 22 else 0)
    bbox = mask.getbbox()
    if bbox is None:
        return True

    bw = bbox[2] - bbox[0]
    bh = bbox[3] - bbox[1]
    changed = mask.histogram()[255]
    if bw <= 18 and bh <= 55 and changed < 240:
        return True
    return changed < 50


def save_pdf_from_paths(paths, pdf_path):
    if not paths:
        return
    resample = getattr(Image, "Resampling", Image).LANCZOS
    imgs = []
    try:
        for p in paths:
            with Image.open(p) as im:
                rgb = im.convert("RGB")
                if rgb.width > 1800:
                    nh = max(1, int(rgb.height * (1800.0 / rgb.width)))
                    rgb = rgb.resize((1800, nh), resample)
                imgs.append(rgb)
        first, rest = imgs[0], imgs[1:]
        first.save(pdf_path, "PDF", save_all=True, append_images=rest, resolution=150.0)
    finally:
        for im in imgs:
            im.close()


def _has_exam_file(filenames):
    for fn in filenames:
        if os.path.splitext(fn)[1].lower() in EXAM_FILE_EXTS:
            return True
    return False


def _dir_has_any_exam_file(path):
    for _, _, fs in os.walk(path):
        if _has_exam_file(fs):
            return True
    return False


def backup_exam_folders(src_dir=EXAM_SRC_DEFAULT):
    """
    精准备份 C:\\Exam 试题目录：
    - 优先匹配第 3 层（学号\\题型\\题号，如 87000045\\BC\\1243），校验白名单文件后原子拷贝并停止下钻；
    - 第 2 层仅作为扁平化结构的兜底（无子目录且直接含白名单文件时才拷贝）。
    """
    if not src_dir or not os.path.isdir(src_dir):
        return 0
    src_abs = os.path.abspath(src_dir)
    dst_abs = os.path.abspath(EXAM_BACKUP_ROOT)
    os.makedirs(dst_abs, exist_ok=True)
    added = 0

    for root, dirs, files in os.walk(src_abs):
        root_abs = os.path.abspath(root)
        if root_abs == dst_abs or root_abs.startswith(dst_abs + os.sep):
            dirs[:] = []
            continue
        if root_abs == src_abs:
            continue

        rel = os.path.relpath(root_abs, src_abs)
        parts = rel.split(os.sep)
        depth = len(parts)

        should_copy = False
        if depth == 3 and _dir_has_any_exam_file(root_abs):
            should_copy = True
        elif depth == 2 and not dirs and _has_exam_file(files):
            # 标准「学号\题型\题号」结构在 depth==2 时仍有题号子目录（dirs 非空），会下钻到 depth==3；
            # 此处仅兼容扁平两层无子目录的旧结构。
            should_copy = True

        if should_copy:
            key = re.sub(r'[<>:"/\\|?*]', "_", f"{parts[-2]}_{parts[-1]}")
            target = os.path.join(dst_abs, key)
            tmp_target = target + ".tmp"
            if not os.path.exists(target):
                try:
                    if os.path.exists(tmp_target):
                        shutil.rmtree(tmp_target, ignore_errors=True)
                    shutil.copytree(root_abs, tmp_target)
                    os.replace(tmp_target, target)
                    added += 1
                except OSError:
                    shutil.rmtree(tmp_target, ignore_errors=True)
            dirs[:] = []
        elif depth >= 3:
            dirs[:] = []

    return added


# ==================== 主界面（彻底静音、无置顶、无遮罩） ====================

class MemoToolApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.region = None
        self.running = False
        self.closing = False
        self.hidden_during_run = False

        self.stop_event = threading.Event()
        self.worker_thread = None
        self.f9_thread = None
        self.f9_done_event = None
        self.backup_thread = None
        self.precheck_thread = None
        self.pick_thread = None
        self.backup_lock = threading.Lock()

        self.var_mode = tk.StringVar(value=SCROLL_MODES[0])
        self.var_steps = tk.IntVar(value=4)
        self.var_delay = tk.DoubleVar(value=0.45)
        self.var_countdown = tk.DoubleVar(value=1.5)
        self.var_max_pages = tk.IntVar(value=80)
        # 默认不合成 PDF，减轻 U 盘写盘和内存占用；回家跑 OCR 仅依赖 PNG
        self.var_make_pdf = tk.BooleanVar(value=False)
        self.var_backup_exam = tk.BooleanVar(value=True)

        self._load_config()
        self._build_ui()

    def _ui(self, func, *args):
        if self.closing:
            return
        try:
            self.root.after(0, lambda: None if self.closing else func(*args))
        except tk.TclError:
            pass

    def _set_title(self, suffix=""):
        title = f"{APP_TITLE} [{suffix}]" if suffix else APP_TITLE
        self._ui(lambda t=title: self.root.title(t))

    def _set_status(self, msg, color="#555555", force=False):
        if force or not self.hidden_during_run:
            self._ui(lambda m=msg, c=color: self.lbl_status.config(text=m, foreground=c))

    def _build_ui(self):
        pad = {"padx": 8, "pady": 4}
        frm = ttk.Frame(self.root, padding=10)
        frm.pack(fill="both", expand=True)

        self.lbl_region = ttk.Label(frm, text=self._region_text(), foreground="#1F4E79")
        self.lbl_region.grid(row=0, column=0, columnspan=4, sticky="w", **pad)

        ttk.Label(frm, text="滚动方式:").grid(row=1, column=0, sticky="e", **pad)
        self.combo_mode = ttk.Combobox(
            frm, textvariable=self.var_mode, values=SCROLL_MODES, state="readonly", width=18
        )
        self.combo_mode.grid(row=1, column=1, columnspan=3, sticky="w", **pad)
        self.combo_mode.bind("<<ComboboxSelected>>", self.on_mode_change)

        self.lbl_step = ttk.Label(frm, text=MODE_STEP_LABEL.get(self.var_mode.get(), "每次步数:"))
        self.lbl_step.grid(row=2, column=0, sticky="e", **pad)
        ttk.Entry(frm, textvariable=self.var_steps, width=7).grid(row=2, column=1, sticky="w", **pad)
        ttk.Label(frm, text="等待渲染(秒):").grid(row=2, column=2, sticky="e", **pad)
        ttk.Entry(frm, textvariable=self.var_delay, width=7).grid(row=2, column=3, sticky="w", **pad)

        ttk.Label(frm, text="开始倒计时(秒):").grid(row=3, column=0, sticky="e", **pad)
        ttk.Entry(frm, textvariable=self.var_countdown, width=7).grid(row=3, column=1, sticky="w", **pad)
        ttk.Label(frm, text="最多页数:").grid(row=3, column=2, sticky="e", **pad)
        ttk.Entry(frm, textvariable=self.var_max_pages, width=7).grid(row=3, column=3, sticky="w", **pad)

        ttk.Checkbutton(frm, text="完成后额外合并 PDF", variable=self.var_make_pdf).grid(
            row=4, column=0, columnspan=2, sticky="w", **pad
        )
        ttk.Checkbutton(frm, text="后台异步备份 C:\\Exam 素材", variable=self.var_backup_exam).grid(
            row=4, column=2, columnspan=2, sticky="w", **pad
        )

        btn_bar = ttk.Frame(frm)
        btn_bar.grid(row=5, column=0, columnspan=4, pady=(8, 4))

        self.btn_select = ttk.Button(btn_bar, text="1. 两点定位(F8)", command=self.start_pick_region)
        self.btn_select.pack(side="left", padx=2)

        self.btn_preview = ttk.Button(btn_bar, text="查看预览", command=self.open_preview)
        self.btn_preview.pack(side="left", padx=2)

        self.btn_test = ttk.Button(btn_bar, text="测试滚动1次", command=self.start_test_scroll)
        self.btn_test.pack(side="left", padx=2)

        self.btn_start = ttk.Button(btn_bar, text="2. 开始采集", command=self.start_capture)
        self.btn_start.pack(side="left", padx=2)

        self.btn_stop = ttk.Button(btn_bar, text="停止 (F9)", command=self.request_stop, state="disabled")
        self.btn_stop.pack(side="left", padx=2)

        ttk.Button(btn_bar, text="打开目录", command=self.open_captures).pack(side="left", padx=2)

        self.lbl_status = ttk.Label(
            frm,
            text="就绪（静音无遮罩模式）· 点「1. 两点定位」后在白框左上/右下各按 F8；运行中按 F9 或甩左上角急停",
            foreground="#555555",
            wraplength=490,
        )
        self.lbl_status.grid(row=6, column=0, columnspan=4, sticky="w", **pad)

        self.lbl_backup = ttk.Label(frm, text="", foreground="#666666", wraplength=490)
        self.lbl_backup.grid(row=7, column=0, columnspan=4, sticky="w", padx=8, pady=(0, 2))

    def on_mode_change(self, _event=None):
        mode = self.var_mode.get()
        self.lbl_step.config(text=MODE_STEP_LABEL.get(mode, "每次步数:"))
        self.var_steps.set(MODE_DEFAULT_STEPS.get(mode, 4))

    def _region_text(self):
        if not self.region:
            return "采集区域：未定位（请先点「1. 两点定位(F8)」）"
        x, y, w, h = self.region
        return f"采集区域：X={x}, Y={y}, W={w}, H={h}"

    def _load_config(self):
        if not os.path.exists(CONFIG_PATH):
            return
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            if isinstance(cfg.get("region"), list) and len(cfg["region"]) == 4:
                self.region = [int(v) for v in cfg["region"]]
            mode = cfg.get("scroll_mode", SCROLL_MODES[0])
            if mode in SCROLL_MODES:
                self.var_mode.set(mode)
            if "scroll_steps" in cfg:
                self.var_steps.set(max(1, int(cfg["scroll_steps"])))
            elif "scroll_amt" in cfg:
                self.var_steps.set(max(1, round(abs(int(cfg["scroll_amt"])) / 120)))
            self.var_delay.set(float(cfg.get("delay", 0.45)))
            self.var_countdown.set(float(cfg.get("countdown", 1.5)))
            self.var_max_pages.set(int(cfg.get("max_pages", 80)))
            if "make_pdf" in cfg:
                self.var_make_pdf.set(bool(cfg["make_pdf"]))
            if "backup_exam" in cfg:
                self.var_backup_exam.set(bool(cfg["backup_exam"]))
        except Exception:
            pass

    def _save_config(self):
        cfg = {
            "region": self.region,
            "scroll_mode": self.var_mode.get(),
            "scroll_steps": self.var_steps.get(),
            "delay": self.var_delay.get(),
            "countdown": self.var_countdown.get(),
            "max_pages": self.var_max_pages.get(),
            "make_pdf": self.var_make_pdf.get(),
            "backup_exam": self.var_backup_exam.get(),
        }
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _window_overlaps_region(self, region):
        self.root.update_idletasks()
        wx, wy = self.root.winfo_rootx(), self.root.winfo_rooty()
        ww, wh = self.root.winfo_width(), self.root.winfo_height()
        rx, ry, rw, rh = region
        return not (wx + ww <= rx or wx >= rx + rw or wy + wh <= ry or wy >= ry + rh)

    def _lock_ui(self, hide_window=False):
        self.stop_event.clear()
        self.running = True
        self.btn_start.config(state="disabled")
        self.btn_select.config(state="disabled")
        self.btn_test.config(state="disabled")
        self.btn_preview.config(state="disabled")
        self.btn_stop.config(state="normal")
        self.hidden_during_run = hide_window
        if hide_window:
            self.root.withdraw()

    def _unlock_and_restore(self, notify_user=True):
        """无条件恢复并抬起主窗口；若仍未在前台则静默闪烁任务栏"""
        self.running = False
        self.btn_start.config(state="normal")
        self.btn_select.config(state="normal")
        self.btn_test.config(state="normal")
        self.btn_preview.config(state="normal")
        self.btn_stop.config(state="disabled")
        self.root.title(APP_TITLE)
        self.hidden_during_run = False
        self.root.deiconify()
        self.root.lift()
        if notify_user:
            self.root.after(80, lambda: None if self.closing else flash_taskbar_silent(self.root))

    # -------------------- 静音无遮罩两点定位 (F8) + 预览图 --------------------

    def start_pick_region(self):
        if self.running:
            return
        self._lock_ui(hide_window=False)
        self.root.title(f"{APP_TITLE} [1/2 按F8定左上角]")
        self.lbl_status.config(
            text="步骤 1/2：把鼠标移到白色正文框【左上角】，然后按 F8 键（按 F9 取消）",
            foreground="#1F4E79",
        )
        t = threading.Thread(target=self._pick_worker, daemon=True)
        self.pick_thread = t
        t.start()

    def _wait_for_f8(self):
        while is_vk_pressed(VK_F8):
            if self.stop_event.is_set() or self.closing or is_vk_pressed(VK_F9):
                return None
            time.sleep(0.015)

        while True:
            if self.stop_event.is_set() or self.closing or is_vk_pressed(VK_F9):
                return None
            if is_vk_pressed(VK_F8):
                pt = get_cursor_pos()
                while is_vk_pressed(VK_F8):
                    if self.stop_event.is_set() or self.closing:
                        break
                    time.sleep(0.015)
                return pt
            time.sleep(0.015)

    def _pick_worker(self):
        p1 = self._wait_for_f8()
        if p1 is None:
            self._ui(self._on_pick_finished, None, "已取消定位")
            return

        self._set_title("2/2 按F8定右下角")
        self._set_status(
            f"步骤 2/2：已记录左上角 {p1}，再把鼠标移到白框【右下角】按 F8（F9 取消）",
            color="#1F4E79",
            force=True,
        )

        p2 = self._wait_for_f8()
        if p2 is None:
            self._ui(self._on_pick_finished, None, "已取消定位")
            return

        x1, y1 = min(p1[0], p2[0]), min(p1[1], p2[1])
        x2, y2 = max(p1[0], p2[0]), max(p1[1], p2[1])
        w, h = x2 - x1, y2 - y1
        if w < 50 or h < 50:
            self._ui(self._on_pick_finished, None, "定位区域过小（宽高需大于 50 像素），请重新定位")
            return
        self._ui(self._on_pick_finished, [int(x1), int(y1), int(w), int(h)], "")

    def _on_pick_finished(self, region, err_msg):
        if region is None:
            self._unlock_and_restore(notify_user=False)
            self.lbl_status.config(
                text=err_msg or "已取消定位",
                foreground="#B3261E" if "过小" in err_msg else "#555555",
            )
            return

        self.region = region
        self.lbl_region.config(text=self._region_text())
        self._save_config()

        overlaps = self._window_overlaps_region(region)
        if overlaps:
            self.hidden_during_run = True
            self.root.withdraw()

        def _precheck_job():
            ok, warn_msg = True, ""
            try:
                if overlaps:
                    time.sleep(0.12)
                if not self.closing:
                    ok, warn_msg = precheck_region_content(region, save_preview_path=PREVIEW_PATH)
            finally:
                self._ui(self._on_precheck_finished, region, ok, warn_msg)

        t = threading.Thread(target=_precheck_job, daemon=True)
        self.precheck_thread = t
        t.start()

    def _on_precheck_finished(self, region, ok, warn_msg):
        self._unlock_and_restore(notify_user=False)
        if self.region != region:
            return
        if ok:
            self.lbl_status.config(
                text="定位成功！可点「查看预览」核对边界，再点「测试滚动1次」确认下滑",
                foreground="#188038",
            )
        else:
            self.lbl_status.config(text=f"预检提醒：{warn_msg}", foreground="#B3261E")

    def open_preview(self):
        if not os.path.exists(PREVIEW_PATH):
            self.lbl_status.config(
                text="尚未生成预览图，请先完成一次「1. 两点定位(F8)」。",
                foreground="#B3261E",
            )
            return
        try:
            os.startfile(PREVIEW_PATH)
        except Exception:
            self.lbl_status.config(text=f"预览图位置：{PREVIEW_PATH}", foreground="#1F4E79")

    # -------------------- 后台监听与异步备份 --------------------

    def _start_f9_watcher(self, run_done):
        if self.f9_done_event is not None:
            self.f9_done_event.set()
        if self.f9_thread is not None and self.f9_thread.is_alive():
            self.f9_thread.join(timeout=0.5)

        self.f9_done_event = run_done

        def _watch():
            while not run_done.is_set() and not self.stop_event.is_set() and not self.closing:
                if is_vk_pressed(VK_F9):
                    self.stop_event.set()
                    break
                time.sleep(0.015)

        t = threading.Thread(target=_watch, daemon=True)
        self.f9_thread = t
        t.start()

    def _start_backup_async(self):
        if not self.backup_lock.acquire(blocking=False):
            return

        def _job():
            try:
                added = backup_exam_folders()
                if added > 0:
                    ts = datetime.now().strftime("%H:%M:%S")
                    self._ui(
                        lambda: self.lbl_backup.config(
                            text=f"[{ts}] 后台已新备份 {added} 个 C:\\Exam 试题素材目录至 saved_exam_files/",
                            foreground="#188038",
                        )
                    )
            finally:
                self.backup_lock.release()

        t = threading.Thread(target=_job, daemon=True)
        self.backup_thread = t
        t.start()

    def _sleep_check(self, sec):
        end = time.time() + max(0.0, sec)
        while time.time() < end:
            if self.stop_event.is_set() or self.closing:
                self.stop_event.set()
                return False
            check_failsafe()
            time.sleep(0.03)
        return True

    def _acquire_target_window(self, fx, fy, mode):
        """
        检查目标窗口与权限：
        - 滚轮模式且目标已在前台：跳过 click，仅移动光标；
        - 键盘模式（PageDown/↓）或目标不在前台：点击白框空白处确保内部正文控件拿到焦点。
        """
        target_hwnd = get_root_hwnd_at(fx, fy)
        if not target_hwnd:
            return 0, "未检测到定位区域对应的目标窗口，请确认试卷窗口未被最小化"
        if get_hwnd_pid(target_hwnd) == os.getpid():
            return 0, "定位区域落点被本工具自身遮挡，请移开本窗口后重试"
        if is_hwnd_elevated_mismatch(target_hwnd):
            return 0, "检测到目标程序是管理员权限！请关闭本软件后右键「以管理员身份运行」"

        need_click = (mode in KEYBOARD_MODES) or (get_foreground_root_hwnd() != target_hwnd)
        if not need_click:
            check_failsafe()
            if user32 is not None:
                user32.SetCursorPos(int(fx), int(fy))
            if not self._sleep_check(0.08):
                return 0, "手动停止"
            return target_hwnd, ""

        click_at(fx, fy)
        if not self._sleep_check(0.22):
            return 0, "手动停止"

        fg_hwnd = get_foreground_root_hwnd()
        if fg_hwnd and fg_hwnd != target_hwnd:
            return 0, "点击后目标窗口未获得焦点（可能被系统弹窗遮挡或需要管理员权限）"
        return target_hwnd, ""

    def _check_target_status(self, target_hwnd, fx, fy):
        """校验目标窗口是否仍活跃；若焦点切回本程序，稍等 50ms 区分手动点击「停止」与切窗"""
        if not target_hwnd or user32 is None:
            return "ok"
        fg = get_foreground_root_hwnd()
        if fg and get_hwnd_pid(fg) == os.getpid():
            time.sleep(0.05)
            if self.stop_event.is_set() or self.closing:
                return "manual_stop"
            return "switched"
        pt_hwnd = get_root_hwnd_at(fx, fy)
        if fg != target_hwnd or pt_hwnd != target_hwnd:
            return "switched"
        return "ok"

    def _read_params(self):
        if not self.region:
            self.lbl_status.config(
                text="请先点击「1. 两点定位(F8)」确定正文区域。",
                foreground="#B3261E",
            )
            return None
        try:
            mode = self.var_mode.get()
            steps = max(1, int(self.var_steps.get()))
            delay = max(0.15, float(self.var_delay.get()))
            countdown = max(0.0, float(self.var_countdown.get()))
            max_pages = max(1, int(self.var_max_pages.get()))
            make_pdf = bool(self.var_make_pdf.get())
            backup_exam = bool(self.var_backup_exam.get())
            return mode, steps, delay, countdown, max_pages, make_pdf, backup_exam
        except Exception:
            self.lbl_status.config(
                text="参数错误：步数、等待时间、页数请输入有效数字。",
                foreground="#B3261E",
            )
            return None

    # -------------------- 测试滚动与主采集 --------------------

    def start_test_scroll(self):
        if self.running:
            return
        params = self._read_params()
        if not params:
            return
        mode, steps, delay, _, _, _, _ = params
        self._save_config()
        self._lock_ui(hide_window=True)
        t = threading.Thread(
            target=self._test_worker, args=(list(self.region), mode, steps, delay), daemon=True
        )
        self.worker_thread = t
        t.start()

    def _test_worker(self, region, mode, steps, delay):
        run_done = threading.Event()
        self._start_f9_watcher(run_done)
        ok = False
        msg = ""
        try:
            if not self._sleep_check(0.25):
                msg = "已取消测试"
                return
            fx, fy = focus_point_for_mode(region, mode)
            target_hwnd, err = self._acquire_target_window(fx, fy, mode)
            if err:
                msg = err
                return

            before = grab_region(region)
            status = self._check_target_status(target_hwnd, fx, fy)
            if status != "ok":
                msg = "已取消测试" if status == "manual_stop" else "检测到前台窗口已切换，测试已停止"
                return

            sent_ok, err_tip = perform_scroll(mode, region, steps, lambda: self.stop_event.is_set())
            if not sent_ok:
                msg = f"测试失败：{err_tip}"
                return
            if not self._sleep_check(delay + 0.15):
                msg = "已取消测试"
                return
            after = grab_region(region)
            if is_same_page(before, after):
                msg = f"测试失败：[{mode}] 发出后画面未变！请换一种滚动方式，或确认未在最底部"
            else:
                ok = True
                msg = f"测试成功：[{mode}] 已正常向下滚动！请把页面拉回顶部后点「2. 开始采集」"
        except FailSafeStop as e:
            msg = f"测试中止：{e}"
        except Exception as e:
            msg = f"测试出错：{e}"
        finally:
            run_done.set()
            self._ui(self._on_test_finished, ok, msg)

    def _on_test_finished(self, ok, msg):
        self._unlock_and_restore(notify_user=True)
        self.lbl_status.config(text=msg, foreground="#188038" if ok else "#B3261E")

    def start_capture(self):
        if self.running:
            return
        params = self._read_params()
        if not params:
            return
        mode, steps, delay, countdown, max_pages, make_pdf, backup_exam = params
        self._save_config()
        # 采集期间统一隐藏，既防遮挡又确保结束后能明确弹回提示
        self._lock_ui(hide_window=True)
        if backup_exam:
            self._start_backup_async()
        t = threading.Thread(
            target=self._worker,
            args=(list(self.region), mode, steps, delay, countdown, max_pages, make_pdf),
            daemon=True,
        )
        self.worker_thread = t
        t.start()

    def request_stop(self):
        self.stop_event.set()

    def _worker(self, region, mode, steps, delay, countdown, max_pages, make_pdf):
        run_done = threading.Event()
        self._start_f9_watcher(run_done)

        paper_dir = ""
        saved_paths = []
        stop_reason = "已达页数上限"
        is_error = False
        pdf_ok = False

        try:
            if not self._sleep_check(max(0.25, countdown)):
                stop_reason = "已取消"
                return

            fx, fy = focus_point_for_mode(region, mode)
            target_hwnd, err = self._acquire_target_window(fx, fy, mode)
            if err:
                is_error = True
                stop_reason = err
                return

            prev_img = None
            same_hits = 0
            loop_count = 0
            max_loops = max_pages * 3 + 10

            while len(saved_paths) < max_pages:
                loop_count += 1
                if loop_count > max_loops:
                    stop_reason = "重试次数过多，已自动停止"
                    break
                if self.stop_event.is_set() or self.closing:
                    stop_reason = "手动停止 (F9)"
                    break

                status = self._check_target_status(target_hwnd, fx, fy)
                if status == "manual_stop":
                    stop_reason = "手动停止 (F9/按钮)"
                    break
                if status == "switched":
                    is_error = True
                    stop_reason = "检测到前台窗口已切换，为防误操作已自动停止"
                    break

                img = grab_region(region)
                if prev_img is not None and is_same_page(prev_img, img):
                    same_hits += 1
                    prev_img = img
                    if same_hits >= 2:
                        if len(saved_paths) <= 1:
                            is_error = True
                            stop_reason = "第1次滚动画面未变！请切换「滚动方式」或右键管理员运行"
                        else:
                            stop_reason = "已滚到底部，自动停止"
                        break

                    status = self._check_target_status(target_hwnd, fx, fy)
                    if status == "manual_stop":
                        stop_reason = "手动停止 (F9/按钮)"
                        break
                    if status == "switched":
                        is_error = True
                        stop_reason = "检测到前台窗口已切换，为防误操作已自动停止"
                        break

                    sent_ok, err_tip = perform_scroll(mode, region, steps, lambda: self.stop_event.is_set())
                    if not sent_ok:
                        is_error = True
                        stop_reason = err_tip
                        break
                    if not self._sleep_check(delay + 0.35):
                        stop_reason = "手动停止 (F9)"
                        break
                    continue

                same_hits = 0
                if not paper_dir:
                    os.makedirs(CAPTURES_ROOT, exist_ok=True)
                    folder_name = f"paper_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                    paper_dir = os.path.join(CAPTURES_ROOT, folder_name)
                    os.makedirs(paper_dir, exist_ok=True)

                out_path = os.path.join(paper_dir, f"{len(saved_paths) + 1:03d}.png")
                img.save(out_path, compress_level=1)
                saved_paths.append(out_path)
                prev_img = img

                if len(saved_paths) >= max_pages:
                    stop_reason = "已达页数上限"
                    break

                status = self._check_target_status(target_hwnd, fx, fy)
                if status == "manual_stop":
                    stop_reason = "手动停止 (F9/按钮)"
                    break
                if status == "switched":
                    is_error = True
                    stop_reason = "检测到前台窗口已切换，为防误操作已自动停止"
                    break

                sent_ok, err_tip = perform_scroll(mode, region, steps, lambda: self.stop_event.is_set())
                if not sent_ok:
                    is_error = True
                    stop_reason = err_tip
                    break
                if not self._sleep_check(delay):
                    stop_reason = "手动停止 (F9)"
                    break

            # 若第 1 次滚动就出错，清理掉仅含 1 张残缺图的目录，避免污染 captures/
            if is_error and len(saved_paths) <= 1 and paper_dir:
                try:
                    shutil.rmtree(paper_dir, ignore_errors=True)
                except Exception:
                    pass
                paper_dir = ""
                saved_paths.clear()

            if make_pdf and saved_paths and not self.closing:
                try:
                    save_pdf_from_paths(saved_paths, os.path.join(paper_dir, "完整试卷.pdf"))
                    pdf_ok = True
                except Exception as pdf_err:
                    stop_reason += f"（PDF合成失败: {pdf_err}，但PNG已完整保存）"

        except FailSafeStop as e:
            stop_reason = str(e)
        except Exception as e:
            is_error = True
            stop_reason = f"运行出错：{e}"
        finally:
            run_done.set()
            self._ui(self._on_finished, paper_dir, len(saved_paths), stop_reason, pdf_ok, is_error)

    def _on_finished(self, paper_dir, count, stop_reason, pdf_ok, is_error):
        self._unlock_and_restore(notify_user=True)
        color = "#B3261E" if is_error else "#188038"
        if count > 0 and paper_dir:
            folder_tip = os.path.basename(paper_dir)
            pdf_tip = "（含PDF）" if pdf_ok else ""
            msg = f"{stop_reason}！共 {count} 张 → captures/{folder_tip}{pdf_tip}"
        else:
            msg = f"{stop_reason}（未保存图片）"
        self.lbl_status.config(text=msg, foreground=color)

    def open_captures(self):
        os.makedirs(CAPTURES_ROOT, exist_ok=True)
        try:
            os.startfile(CAPTURES_ROOT)
        except Exception:
            self.lbl_status.config(text=f"目录位置：{CAPTURES_ROOT}", foreground="#1F4E79")

    def on_close(self):
        self.closing = True
        self.stop_event.set()
        if self.f9_done_event is not None:
            self.f9_done_event.set()
        for t in (
            self.worker_thread,
            self.f9_thread,
            self.backup_thread,
            self.precheck_thread,
            self.pick_thread,
        ):
            if t is not None and t.is_alive():
                t.join(timeout=1.5)
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main():
    set_dpi_aware()
    root = tk.Tk()
    MemoToolApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
