import ctypes
import os
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Win32 constants for Explorer SysListView32 manipulation (read/move/restore only — ZERO file changes!)
LVM_FIRST = 0x1000
LVM_GETITEMCOUNT = LVM_FIRST + 4
LVM_GETITEMPOSITION = LVM_FIRST + 16
LVM_SETITEMPOSITION = LVM_FIRST + 15
LVM_GETITEMTEXTW = LVM_FIRST + 115
LVM_GETEXTENDEDLISTVIEWSTYLE = LVM_FIRST + 55
LVM_SETEXTENDEDLISTVIEWSTYLE = LVM_FIRST + 54
LVS_AUTOARRANGE = 0x0100
GWL_STYLE = -16

PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04

kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.VirtualAllocEx.restype = ctypes.c_void_p
kernel32.VirtualAllocEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
kernel32.VirtualFreeEx.restype = wintypes.BOOL
kernel32.VirtualFreeEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
kernel32.ReadProcessMemory.restype = wintypes.BOOL
kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.WriteProcessMemory.restype = wintypes.BOOL
kernel32.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class LVITEMW(ctypes.Structure):
    _fields_ = [
        ("mask", wintypes.UINT),
        ("iItem", ctypes.c_int),
        ("iSubItem", ctypes.c_int),
        ("state", wintypes.UINT),
        ("stateMask", wintypes.UINT),
        ("pszText", ctypes.c_void_p),
        ("cchTextMax", ctypes.c_int),
        ("iImage", ctypes.c_int),
        ("lParam", ctypes.c_void_p),
        ("iIndent", ctypes.c_int),
        ("iGroupId", ctypes.c_int),
        ("cColumns", wintypes.UINT),
        ("puColumns", ctypes.c_void_p),
        ("piColFmt", ctypes.c_void_p),
        ("iGroup", ctypes.c_int),
    ]


def find_desktop_listview() -> int:
    """Locate Windows 10 & Windows 11 (incl. 24H2) Desktop SysListView32 handle."""
    progman = user32.FindWindowW("Progman", None)
    defview = user32.FindWindowExW(progman, 0, "SHELLDLL_DefView", None) if progman else 0

    if not defview and progman:
        # Windows 11 24H2 sometimes nests WorkerW inside Progman
        ww = user32.FindWindowExW(progman, 0, "WorkerW", None)
        while ww and not defview:
            defview = user32.FindWindowExW(ww, 0, "SHELLDLL_DefView", None)
            ww = user32.FindWindowExW(progman, ww, "WorkerW", None)

    if not defview:
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _enum_cb(hwnd, _lp):
            dv = user32.FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None)
            if dv:
                found.append(dv)
                return False
            return True

        user32.EnumWindows(_enum_cb, 0)
        if found:
            defview = found[0]

    if not defview:
        return 0
    return user32.FindWindowExW(defview, 0, "SysListView32", None) or 0


class DesktopIconController:
    """Safely lists, animates, and losslessly restores Windows desktop icon positions."""

    def __init__(self):
        self.lv_hwnd = find_desktop_listview()
        self.saved_positions: dict[int, tuple[int, int]] = {}
        self.icons: list[dict] = []  # [{index, name, x, y, file_path}]
        self.refresh()

    def _match_desktop_file(self, name: str) -> str:
        """Try to locate the underlying desktop file/.lnk so Qt can extract its crisp native icon."""
        dirs = [
            Path(os.environ.get("USERPROFILE", "")) / "Desktop",
            Path(r"C:\Users\Public\Desktop"),
        ]
        low = name.lower().strip()
        for d in dirs:
            if not d.exists():
                continue
            for p in d.iterdir():
                if p.stem.lower() == low or p.name.lower() == low:
                    return str(p)
        return ""

    def refresh(self) -> list[dict]:
        self.lv_hwnd = find_desktop_listview()
        self.icons = []
        if not self.lv_hwnd:
            return self._scan_desktop_files_fallback()

        count = user32.SendMessageW(self.lv_hwnd, LVM_GETITEMCOUNT, 0, 0)
        if count <= 0:
            return self._scan_desktop_files_fallback()

        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(self.lv_hwnd, ctypes.byref(pid))
        hproc = kernel32.OpenProcess(PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE, False, pid.value)
        if not hproc:
            return self._scan_desktop_files_fallback()

        remote_pt = kernel32.VirtualAllocEx(hproc, None, ctypes.sizeof(POINT), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
        remote_item = kernel32.VirtualAllocEx(hproc, None, ctypes.sizeof(LVITEMW), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
        remote_text = kernel32.VirtualAllocEx(hproc, None, 512, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)

        try:
            for i in range(min(count, 200)):
                pt = POINT()
                user32.SendMessageW(self.lv_hwnd, LVM_GETITEMPOSITION, i, remote_pt)
                read_n = ctypes.c_size_t(0)
                kernel32.ReadProcessMemory(hproc, remote_pt, ctypes.byref(pt), ctypes.sizeof(POINT), ctypes.byref(read_n))

                lvi = LVITEMW()
                lvi.iSubItem = 0
                lvi.pszText = remote_text
                lvi.cchTextMax = 250
                written = ctypes.c_size_t(0)
                kernel32.WriteProcessMemory(hproc, remote_item, ctypes.byref(lvi), ctypes.sizeof(LVITEMW), ctypes.byref(written))
                user32.SendMessageW(self.lv_hwnd, LVM_GETITEMTEXTW, i, remote_item)

                buf = ctypes.create_unicode_buffer(256)
                kernel32.ReadProcessMemory(hproc, remote_text, buf, 512, ctypes.byref(read_n))
                name = buf.value.strip()
                if not name:
                    continue
                self.icons.append({
                    "index": i,
                    "name": name,
                    "x": int(pt.x),
                    "y": int(pt.y),
                    "file_path": self._match_desktop_file(name),
                    "real_lv": True,
                })
        finally:
            if remote_pt:
                kernel32.VirtualFreeEx(hproc, remote_pt, 0, MEM_RELEASE)
            if remote_item:
                kernel32.VirtualFreeEx(hproc, remote_item, 0, MEM_RELEASE)
            if remote_text:
                kernel32.VirtualFreeEx(hproc, remote_text, 0, MEM_RELEASE)
            kernel32.CloseHandle(hproc)

        return self.icons if self.icons else self._scan_desktop_files_fallback()

    def _scan_desktop_files_fallback(self) -> list[dict]:
        """Fallback: list real desktop shortcuts so the rocket still displays authentic app icons."""
        seen = set()
        out = []
        for d in (Path(os.environ.get("USERPROFILE", "")) / "Desktop", Path(r"C:\Users\Public\Desktop")):
            if not d.exists():
                continue
            for p in sorted(d.iterdir()):
                if p.name.startswith(".") or p.name.lower() == "desktop.ini":
                    continue
                nm = p.stem
                if nm.lower() in seen:
                    continue
                seen.add(nm.lower())
                out.append({"index": -1, "name": nm, "x": 60, "y": 120, "file_path": str(p), "real_lv": False})
        self.icons = out
        return out

    def save_icon_pos(self, idx: int, x: int, y: int):
        if idx >= 0 and idx not in self.saved_positions:
            self.saved_positions[idx] = (x, y)

    def move_icon(self, idx: int, x: int, y: int):
        """Move a real desktop icon smoothly without touching any files."""
        if not self.lv_hwnd or idx < 0:
            return
        lparam = (int(y) & 0xFFFF) << 16 | (int(x) & 0xFFFF)
        user32.SendMessageW(self.lv_hwnd, LVM_SETITEMPOSITION, idx, lparam)

    def restore_all(self):
        """Losslessly snap every moved desktop icon back to its exact original coordinate."""
        if not self.lv_hwnd:
            self.saved_positions.clear()
            return
        for idx, (ox, oy) in list(self.saved_positions.items()):
            self.move_icon(idx, ox, oy)
        self.saved_positions.clear()
