"""Reading single keys (arrow keys, Enter, Esc...) on Windows (msvcrt) and macOS/Linux (termios)."""

import os
import sys
from contextlib import contextmanager


def decode_key(data):
    """Raw key bytes (as str) -> "up", "down", "enter", "cancel", a digit, or ""."""
    table = {
        "\x1b[A": "up", "\x1bOA": "up", "k": "up",
        "\x1b[B": "down", "\x1bOB": "down", "j": "down",
        "\x1b[C": "right", "\x1bOC": "right", "l": "right",
        "\x1b[D": "left", "\x1bOD": "left", "h": "left",
        "\r": "enter", "\n": "enter", "\r\n": "enter",
        "\x1b": "cancel", "\x03": "cancel", "\x04": "cancel", "q": "cancel",
    }
    if data in table:
        return table[data]
    return data if data.isdigit() and len(data) == 1 else ""


def split_keys(data):
    """Raw input that may hold several keys -> one string per key, e.g.
    "\x1b[B\r" -> ["\x1b[B", "\r"]. Arrow keys are 3-character escape
    sequences; a lone Esc stays one key."""
    found, i = [], 0
    while i < len(data):
        if data[i] == "\x1b" and data[i + 1:i + 2] in ("[", "O") and i + 2 < len(data):
            found.append(data[i:i + 3])
            i += 3
        elif data[i:i + 2] == "\r\n":
            found.append("\r")
            i += 2
        else:
            found.append(data[i])
            i += 1
    return found


def decode_windows_key(first, second=""):
    """msvcrt.getwch() result(s) -> key name. Arrows are "\\xe0" or "\\x00" + "H"/"P"."""
    if first in ("\x00", "\xe0"):
        return {"H": "up", "P": "down", "K": "left", "M": "right"}.get(second, "")
    return decode_key(first)


@contextmanager
def _single_keys():
    """Yield a function that waits for one key and returns its name."""
    if os.name == "nt":
        import msvcrt

        def read():
            first = msvcrt.getwch()
            return decode_windows_key(first, msvcrt.getwch() if first in ("\x00", "\xe0") else "")

        yield read
        return

    import termios
    import tty

    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    pending = []  # keys that arrived together (fast typing, a laggy SSH link)

    def read():
        if not pending:
            try:
                pending.extend(split_keys(os.read(fd, 64).decode(errors="ignore")))
            except KeyboardInterrupt:
                return "cancel"
        return decode_key(pending.pop(0)) if pending else ""

    try:
        tty.setcbreak(fd)
        yield read
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
