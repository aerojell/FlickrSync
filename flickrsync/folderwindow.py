"""The folder window itself, run as its own program by :mod:`pickfolder` (decisions #104 to #106).

It imports nothing from FlickrSync, only ``tkinter`` from the standard library, so it starts fast and can't touch the
data folder or the log. It shows the system's folder dialog in front of the browser and prints the chosen path
(nothing if cancelled). Exit code 0 means the window was shown; :data:`EXIT_NO_TK` means ``tkinter`` can't be used.
"""
import os
import sys

EXIT_NO_TK = 2


def main() -> int:
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        return EXIT_NO_TK
    try:
        root = tkinter.Tk()
    except tkinter.TclError:  # no screen to show it on
        return EXIT_NO_TK
    try:
        root.withdraw()
        root.attributes("-topmost", True)  # in front of the browser
        root.update()
        chosen = filedialog.askdirectory(parent=root, mustexist=True, title="Choose a folder for FlickrSync")
    finally:
        root.destroy()
    if chosen:  # an empty answer (or an empty tuple, on some systems) means the window was cancelled
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        print(os.path.normpath(str(chosen)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
