"""Asks the real services, the way rox does: python tests/live.py ["Artist" "Title" seconds]"""
import sys, time
from rpc import Plugin
sys.stdout.reconfigure(encoding="utf-8")
songs = [(sys.argv[1], sys.argv[2], float(sys.argv[3]))] if len(sys.argv) > 3 else [
    ("Phil Wickham", "Living Hope", 327.0), ("Laura Story", "Blessings", 298.0), ("Lauren Daigle", "Rescue", 216.0),
    ("Ben Fuller", "If I Got Jesus", 231.0), ("Casting Crowns", "Glorious Day (Living He Loved Me)", 281.0), ("Zzqx Nobody", "No Such Song Qqz", 200.0)]
p = Plugin()
ids = []
start = time.time()
for artist, title, seconds in songs:
    t = time.time()
    a = p.call("provider.lyrics", {"artist": artist, "title": title, "album": "", "duration_secs": seconds})
    print(f"== {artist} - {title}: {time.time() - t:.1f}s", a.get("error") or "")
    for c in (a.get("result") or {}).get("candidates", []):
        print("  ", c["confidence"], c["artist"], "|", c["title"], "|", c.get("duration_secs"), "|", c["text"].splitlines()[0])
t = time.time()
print(p.call("source.action", {"action": "test", "items": [], "params": {}})["result"]["message"], f"({time.time() - t:.1f}s)")
print("log:", "".join(p.err))
print("exit", p.close())
