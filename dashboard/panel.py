"""Open the small panel in the bottom right corner of the screen.

A plain browser tab cannot place or size itself, so this opens the panel as an app window: no tabs,
no address bar, parked above the clock. Edge or Chrome does that; without either, it falls back to
the normal browser and the panel simply opens as a tab.

    python panel.py                 open it bottom right
    python panel.py --width 420     a wider panel
    python panel.py --corner top-right

server.py must already be running.
"""
import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from ctypes import wintypes
from pathlib import Path

URL = "http://localhost:8000/panel"
WIDTH, HEIGHT, MARGIN = 380, 560, 16
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]
# Its own small profile, so the window size is honoured even when the browser is already open, so the
# anti-throttling flags below actually take effect (they only apply to a browser process that is
# starting), and so this never touches the person's own browser profile or their logged-in sessions.


def dpi_scale() -> float:
    """How much Windows magnifies everything, e.g. 1.5 at 150 %.

    The browser takes --window-size in physical pixels but lays the page out in CSS pixels, which
    are that many times larger. Without correcting for it, a panel asked to be 380 wide gets a
    250-pixel-wide page and the layout spills over the edge.
    """
    try:
        return ctypes.windll.user32.GetDpiForSystem() / 96.0
    except Exception:
        return 1.0


def work_area() -> tuple[int, int, int, int]:
    """The screen minus the taskbar, in the units the browser uses for window-position."""
    rect = wintypes.RECT()
    if not ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):   # SPI_GETWORKAREA
        width = ctypes.windll.user32.GetSystemMetrics(0)
        height = ctypes.windll.user32.GetSystemMetrics(1)
        return 0, 0, width, height
    return rect.left, rect.top, rect.right, rect.bottom


def find_browser() -> str | None:
    for name in ("msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    for path in BROWSERS:
        if os.path.exists(path):
            return path
    return None


def server_is_up(url: str = URL, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=1).read(1)
            return True
        except OSError:
            time.sleep(0.3)
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--width", type=int, default=WIDTH)
    parser.add_argument("--height", type=int, default=HEIGHT)
    parser.add_argument("--corner", default="bottom-right",
                        choices=["bottom-right", "bottom-left", "top-right", "top-left"])
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--profile", default="ome-panel",
                        help="Browser profile folder. A new name forces a fresh browser process, "
                             "which is the only way the anti-throttling flags take effect.")
    parser.add_argument("--url", default=None)
    args = parser.parse_args()
    args.url = args.url or f"http://localhost:{args.port}/panel"

    if not server_is_up(args.url):
        print(f"De server antwoordt niet op {args.url}.")
        print(f"Start eerst, in deze map:  ..\\.venv\\Scripts\\python.exe server.py --port {args.port}")
        return 1

    scale = dpi_scale()
    width, height = round(args.width * scale), round(args.height * scale)
    left, top, right, bottom = work_area()
    x = (right - width - MARGIN) if args.corner.endswith("right") else left + MARGIN
    y = (bottom - height - MARGIN) if args.corner.startswith("bottom") else top + MARGIN
    browser = find_browser()
    if browser is None:
        import webbrowser
        print("Edge of Chrome niet gevonden; het paneel opent als gewone tab.")
        webbrowser.open(args.url)
        return 0
    profile = Path(tempfile.gettempdir()) / args.profile
    profile.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([browser, f"--app={args.url}",
                      f"--window-size={width},{height}",
                      f"--window-position={x},{y}",
                      f"--user-data-dir={profile}",
                      "--no-first-run", "--no-default-browser-check",
                      # A panel you are not looking at must keep measuring. Browsers freeze timers in
                      # unfocused windows, which stopped the clock and the readings dead.
                      "--disable-background-timer-throttling",
                      "--disable-backgrounding-occluded-windows",
                      "--disable-renderer-backgrounding"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Paneel geopend {args.corner} op {x},{y}  "
          f"({width}x{height} schermpixels, {args.width}x{args.height} in de pagina, schaal {scale:g}x)")
    print("Sluit het venster om te stoppen. Tab wisselt tussen Adem en Agenda.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
