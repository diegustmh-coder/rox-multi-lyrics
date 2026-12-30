"""Packs plugin/ into dist/multi-lyrics.roxp. The same files always give the same package."""
import json, os, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, DIST = os.path.join(ROOT, "plugin"), os.path.join(ROOT, "dist")
os.makedirs(DIST, exist_ok=True)
with open(os.path.join(SRC, "plugin.json"), encoding="utf-8") as f:
    manifest = json.load(f)
target = os.path.join(DIST, manifest["id"] + ".roxp")
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
    for folder, inside, files in os.walk(SRC):
        inside[:] = sorted(d for d in inside if d != "__pycache__")
        for name in sorted(files):
            path = os.path.join(folder, name)
            info = zipfile.ZipInfo(os.path.relpath(path, SRC).replace(os.sep, "/"), (2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(path, "rb") as f:
                z.writestr(info, f.read().replace(b"\r\n", b"\n"))
print(target, manifest["version"])
