"""Asks for a folder with the system's own dialog, then searches it. The dialog runs in a
process of its own, since tkinter wants a main thread."""

import os
import subprocess
import sys
import threading

from .words import say

ASK = """
import sys, tkinter
from tkinter import filedialog
root = tkinter.Tk(); root.withdraw(); root.attributes("-topmost", True)
sys.stdout.buffer.write((filedialog.askdirectory(parent=root, title=sys.argv[2], initialdir=sys.argv[1] or None, mustexist=True) or "").encode("utf-8"))
"""


def ask(start, title, stop):
    """The folder picked, "" when the dialog was closed."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    p = subprocess.Popen([sys.executable, "-c", ASK, start, title], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, creationflags=flags)
    while True:
        try:
            out, _ = p.communicate(timeout=0.5)
            break
        except subprocess.TimeoutExpired:
            if stop.is_set():
                p.kill()
                p.communicate()
                return ""
    if p.returncode:
        raise RuntimeError("the folder dialog didn't open")
    path = out.decode("utf-8").strip()
    return os.path.normpath(path) if path else ""


class Picked:
    """A job that waits for the dialog and then becomes the folder's search."""

    def __init__(self, begin, start, locale, log, ask=ask):
        self.begin, self.start, self.locale, self.log, self.dialog = begin, start, locale, log, ask
        self.stop = threading.Event()
        self.job = None
        self.ended = self.failed = None

    @property
    def finished(self):
        return self.job.finished if self.job else self.ended is not None

    @property
    def error(self):
        return self.job.error if self.job else self.failed

    def state(self):
        if self.job:
            return self.job.state()
        if self.failed:
            return {"done": 0, "total": 0, "text": "", "error": self.failed}
        if self.ended is not None:
            return {"done": 0, "total": 0, "text": "", "finished": True, "message": self.ended}
        return {"done": 0, "total": 0, "text": say(self.locale, "picking")}

    def run(self):
        try:
            path = self.dialog(self.start, say(self.locale, "pick_title"), self.stop)
            if not path:
                self.ended = say(self.locale, "not_picked")
                return
            job = self.begin(path)
            job.stop = self.stop
        except Exception as e:
            self.log(f"folder dialog: {type(e).__name__}: {e}")
            self.failed = say(self.locale, "no_dialog")
            return
        self.job = job
        job.run()
