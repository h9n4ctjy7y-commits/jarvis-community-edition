"""Only packaged, fixed absolute executable paths; no arguments or shell."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys

from .providers import InputError


def applications():
    if sys.platform == "win32":
        if ctypes.windll.shell32.IsUserAnAdmin():
            return {}
        buffer = ctypes.create_unicode_buffer(32768)
        if not ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer)):
            return {}
        root = Path(buffer.value)
        candidates = {"Calculator": root / "calc.exe", "Text editor": root / "notepad.exe"}
    elif os.geteuid() == 0:
        return {}
    elif sys.platform == "darwin":
        candidates = {"Calculator": Path("/System/Applications/Calculator.app/Contents/MacOS/Calculator"),
                      "Text editor": Path("/System/Applications/TextEdit.app/Contents/MacOS/TextEdit")}
    else:
        candidates = {"Calculator": Path("/usr/bin/gnome-calculator"), "Text editor": Path("/usr/bin/gedit")}
    return {name: path for name, path in candidates.items() if path.is_file() and os.access(path, os.X_OK)}


def launch(name):
    if not isinstance(name, str) or name not in (allowed := applications()):
        raise InputError("Choose an available application from the list.")
    path = allowed[name]
    try:
        subprocess.Popen([str(path)], shell=False, cwd=path.parent, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise InputError("The operating system could not open this application.") from None
    return "Launch requested."
