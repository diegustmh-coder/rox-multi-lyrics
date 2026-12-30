"""Drives the plugin the way rox does."""
import json, os, queue, subprocess, sys, tempfile, threading

MAIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugin", "main.py")


class Plugin:
    def __init__(self, config=None, data_dir=None, locale="es"):
        self.p = subprocess.Popen([sys.executable, "-B", "-u", MAIN], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env={**os.environ, "PYTHONUTF8": "1"})
        self.err, self.answers, self.n = [], {}, 0
        self.cond = threading.Condition()
        threading.Thread(target=self._out, daemon=True).start()
        threading.Thread(target=lambda: self.err.extend(l.decode("utf-8", "replace") for l in self.p.stderr), daemon=True).start()
        self.hello = self.call("hello", {"api": 1, "config": config or {}, "data_dir": data_dir or tempfile.mkdtemp(),
                                         "platform": "windows-x86_64", "locale": locale, "features": ["notice"]})

    def _out(self):
        for line in self.p.stdout:
            frame = json.loads(line)
            with self.cond:
                self.answers[frame["id"]] = frame
                self.cond.notify_all()

    def post(self, method, params):
        self.n += 1
        self.p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}) + "\n").encode())
        self.p.stdin.flush()
        return self.n

    def wait(self, rid, timeout=20):
        with self.cond:
            if not self.cond.wait_for(lambda: rid in self.answers, timeout):
                raise TimeoutError(rid)
            return self.answers.pop(rid)

    def call(self, method, params, timeout=20):
        return self.wait(self.post(method, params), timeout)

    def close(self):
        self.call("shutdown", {})
        code = self.p.wait(5)
        for pipe in (self.p.stdin, self.p.stdout, self.p.stderr):
            pipe.close()
        return code
