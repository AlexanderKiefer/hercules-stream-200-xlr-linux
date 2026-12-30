"""monitors.py — on which monitor a window is. Tk only knows the whole desktop."""
import ctypes


class _Screen(ctypes.Structure):
    _fields_ = [("number", ctypes.c_int)] + [(n, ctypes.c_short) for n in ("x", "y", "w", "h")]


def found():
    """[(x, y, width, height)], empty if the system does not tell."""
    try:
        x11, xin = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXinerama.so.1")
    except OSError:
        return []
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XCloseDisplay.argtypes = x11.XFree.argtypes = [ctypes.c_void_p]
    xin.XineramaQueryScreens.restype = ctypes.POINTER(_Screen)
    xin.XineramaQueryScreens.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
    display = x11.XOpenDisplay(None)
    if not display:
        return []
    try:
        n = ctypes.c_int()
        got = xin.XineramaQueryScreens(display, ctypes.byref(n))
        if not got:
            return []
        all_ = [(s.x, s.y, s.w, s.h) for s in got[:n.value] if s.w > 0 and s.h > 0]
        x11.XFree(got)
        return all_
    finally:
        x11.XCloseDisplay(display)


def choose(screens, x, y):
    """The one with this point, else the nearest."""
    return min(screens, key=lambda s: max(s[0] - x, 0, x - s[0] - s[2] + 1) + max(s[1] - y, 0, y - s[1] - s[3] + 1))


def around(window):
    """The monitor with the middle of the window."""
    screens = found() or [(0, 0, window.winfo_screenwidth(), window.winfo_screenheight())]
    return choose(screens, window.winfo_rootx() + window.winfo_width() // 2, window.winfo_rooty() + window.winfo_height() // 2)


def inside(area, x, y, w, h, top=0):
    """Where a window of this size has to be to be seen completely; top = height of its title bar."""
    ax, ay, aw, ah = area
    return max(ax, min(x, ax + aw - w)), max(ay + top, min(y, ay + ah - h))


def selftest():
    two = [(0, 0, 1920, 1080), (1920, 0, 2560, 1440)]
    ok = (choose(two, 100, 100), choose(two, 1920, 5), choose(two, 9000, 5), choose(two, -50, 2000)) == (two[0], two[1], two[1], two[0])
    ok = ok and inside(two[0], 100, 900, 168, 500, 30) == (100, 580) and inside(two[1], 100, -5, 168, 1500, 30) == (1920, 30)
    print("  monitors: %s" % ("OK" if ok else "FAIL"))
    return ok
