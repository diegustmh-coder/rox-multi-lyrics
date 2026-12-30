"""What the plugin remembers in its data folder: the order of the services and the folders the
user searched. The word-by-word switch lives in rox's own settings."""

import json
import os
import threading

from .sources import ENGINES

DEFAULTS = {"order": list(ENGINES), "off": [], "folders": []}
MAX_FOLDERS = 20
lock = threading.Lock()


def clean(raw):
    out = {k: raw[k] if isinstance(raw.get(k), list) else list(v) for k, v in DEFAULTS.items()}
    order = [i for i in dict.fromkeys(x for x in out["order"] if isinstance(x, str)) if i in ENGINES]
    out["order"] = order + [i for i in ENGINES if i not in order]
    out["off"] = [i for i in out["off"] if i in ENGINES]
    out["folders"] = list(dict.fromkeys(x for x in out["folders"] if isinstance(x, str) and os.path.isabs(x)))[:MAX_FOLDERS]
    return out


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            got = json.load(f)
        return got if isinstance(got, dict) else None
    except (OSError, ValueError):
        return None


def write(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)
    os.replace(path + ".part", path)


def load(data_dir):
    return clean(read(os.path.join(data_dir, "settings.json")) or {})


def save(data_dir, current, changes):
    with lock:
        new = clean({**current, **changes})
        write(os.path.join(data_dir, "settings.json"), new)
        return new
