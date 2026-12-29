"""Send the normal quit command to run.py's private Windows server console."""
import ctypes as c
import os
import sys

import psutil


def stop_child(pid):
    sibling = psutil.Process(pid)
    if sibling.ppid() != os.getppid() or sibling.name().lower() not in {"srcds_win64.exe", "srcds_console_win64.exe"}:
        return False
    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.FreeConsole()
    if not kernel.AttachConsole(pid):
        return False

    class Input(c.Structure):
        _fields_ = [("event", c.c_uint16), ("down", c.c_int), ("repeat", c.c_uint16),
                    ("vk", c.c_uint16), ("scan", c.c_uint16), ("char", c.c_wchar),
                    ("mod", c.c_uint32)]

    kernel.CreateFileW.restype = c.c_void_p
    handle = kernel.CreateFileW("CONIN$", 0xC0000000, 3, None, 3, 0, None)
    if handle == c.c_void_p(-1).value:
        return False
    records = []
    for char in "quit\r":
        vk = ord(char.upper())
        scan = c.windll.user32.MapVirtualKeyW(vk, 0)
        for down in (1, 0):
            records.append(Input(1, down, 1, vk, scan, char, 0))
    count = c.c_uint32()
    ok = kernel.WriteConsoleInputW(c.c_void_p(handle), (Input * len(records))(*records),
                                   len(records), c.byref(count))
    kernel.CloseHandle(c.c_void_p(handle))
    kernel.FreeConsole()
    return bool(ok and count.value == len(records))


if __name__ == "__main__":
    sys.exit(0 if stop_child(int(sys.argv[1])) else 1)
