import logging
import sys

from app.core.config import get_settings


def setup_logging() -> None:
    _keep_window_running()
    logging.basicConfig(
        level=get_settings().log_level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    for noisy in ("httpx", "httpx2", "alembic", "huggingface_hub"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _keep_window_running() -> None:
    """On Windows, one click in a console window selects text and freezes the program. Turn that off."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    standard_input, quick_edit, extended_flags = -10, 0x0040, 0x0080
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetStdHandle.restype = wintypes.HANDLE
    kernel.GetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.LPDWORD)
    kernel.SetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    window, mode = kernel.GetStdHandle(standard_input), wintypes.DWORD()
    if kernel.GetConsoleMode(window, ctypes.byref(mode)):  # it fails when there is no window
        kernel.SetConsoleMode(window, (mode.value & ~quick_edit) | extended_flags)
