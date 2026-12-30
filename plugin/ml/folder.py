"""Fills a folder of music with .lrc files. Saves only sheets that clearly match, and never
touches the music or a .lrc that already has timings."""

import concurrent.futures
import json
import os
import re
import shutil
import statistics
import threading
import time
from difflib import SequenceMatcher

from . import lrc, tags
from .match import Query, Sheet, bare, fold, lead, versions
from .words import say

WORKERS = 4


class Job:
    def __init__(self, finder, data_dir, options, locale, log=lambda text: None):
        self.finder, self.data_dir, self.options = finder, data_dir, options
        self.locale, self.log = locale, log
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.done = self.total = 0
        self.text = ""
        self.finished = False
        self.error = None
        self.report = None
        self.rows = []
        self.errors = {}
        self.started = time.strftime("%Y-%m-%d %H-%M-%S")

    def state(self):
        with self.lock:
            out = {"done": self.done, "total": self.total, "text": self.text}
            if self.error:
                out["error"] = self.error
            elif self.finished:
                out.update(finished=True, message=self.summary())
                if self.report:
                    out["reveal"] = self.report
            return out

    def count(self, *kinds):
        return sum(1 for row in self.rows if row["result"] in kinds)

    def summary(self):
        text = say(self.locale, "dry" if self.options.get("dry_run") else "saved", n=self.count("saved", "embedded"))
        text += " " + say(self.locale, "rest", had=self.count("had"), unsure=self.count("unsure"), none=self.count("none"))
        if self.count("failed"):
            text += " " + say(self.locale, "failed", n=self.count("failed"))
        return text

    def run(self):
        try:
            self.work()
            self.write_report()
            with self.lock:
                if self.stop.is_set():
                    self.error = say(self.locale, "stopped") + " " + self.summary()
                self.finished = True
        except Exception as e:
            self.log(f"scan failed: {type(e).__name__}: {e}")
            with self.lock:
                self.error = f"{type(e).__name__}: {e}"

    def songs(self):
        root = self.options["folder"]
        for folder, inside, files in os.walk(root):
            # Hidden folders hold sync tools' old copies, like Syncthing's .stversions.
            inside[:] = sorted(d for d in inside if not d.startswith((".", "$"))) if self.options.get("subfolders", True) else []
            for name in sorted(files):
                if os.path.splitext(name)[1].lower() in tags.EXTENSIONS and not name.startswith("."):
                    yield os.path.join(folder, name)

    def work(self):
        # The same name in two formats shares one .lrc, so only the first is looked up.
        sheets = {}
        for path in self.songs():
            sheets.setdefault(os.path.normcase(os.path.splitext(path)[0]), path)
        with self.lock:
            self.total = len(sheets)

        with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
            groups = {}
            for path, song in zip(sheets.values(), pool.map(self.look, sheets.values())):
                if song is None:
                    continue
                key = (fold(bare(song["title"])), tuple(sorted(versions(song["title"], song["album"]))), fold(lead(song["artist"])))
                same = groups.setdefault(key, [])
                # Copies of one recording ask once and share the answer.
                for group in same:
                    a, b = group[0][1]["duration"], song["duration"]
                    if a and b and abs(a - b) <= 1:
                        group.append((path, song))
                        break
                else:
                    same.append([(path, song)])
            list(pool.map(self.ask, [g for same in groups.values() for g in same]))

    def look(self, path):
        """The song's tags when it needs lyrics, or None once it's settled."""
        if self.stop.is_set():
            return None
        target = os.path.splitext(path)[0] + ".lrc"
        try:
            if os.path.exists(target):
                with open(target, encoding="utf-8-sig", errors="replace") as f:
                    held = f.read()
                if lrc.synced(held) or not self.options.get("replace_unsynced", True):
                    return self.settle(path, "had")
            song = tags.read(path)
            if self.options.get("embedded", True):
                for text in song["lyrics"]:
                    lines = lrc.tidy(lrc.parse(text), song["title"], song["artist"])
                    sung = lrc.sung(lines)
                    fits = not song["duration"] or (sung and sung[-1].ms / 1000 <= song["duration"] + 3)
                    if not (fits and lrc.synced(text) and len(sung) >= 4):
                        continue
                    if song["duration"] and sung[-1].ms / 1000 < song["duration"] * 0.5:
                        # It stops halfway. Kept for when the services have nothing better.
                        song["held"] = lines
                    else:
                        song["own"] = lines
                        break
            if not song["title"] or not song["artist"]:
                if song.get("own"):
                    self.save(path, lrc.write(song["own"]))
                    return self.settle(path, "embedded")
                return self.settle(path, "none", detail=say(self.locale, "no_tags"))
            return song
        except OSError as e:
            return self.settle(path, "failed", detail=str(e))

    def ask(self, group):
        if self.stop.is_set():
            return
        path, song = group[0]
        with self.lock:
            self.text = f"{song['artist']} - {song['title']}"
        plain = max((t for _, s in group for t in s["lyrics"]), key=len, default="")
        plain = re.sub(r"\[[^\]]*\]", " ", plain)
        query = Query(song["title"], song["artist"], song["album"], song["duration"], plain)
        found, errors = self.finder.find(query, seconds=25)
        with self.lock:
            for name, reason in errors.items():
                self.errors.setdefault(name, {}).setdefault(reason, 0)
                self.errors[name][reason] += 1
        for path, song in group:
            if self.stop.is_set():
                return
            best = found[0] if found else None
            own = song.get("own")
            if own and best and best.sure and not any(agree(own, x.lines) for x in found):
                # Lyrics inside a song can be wrong too. A clear match says otherwise: the user decides.
                inside = Sheet(say(self.locale, "own"), song["title"], song["artist"], song["album"], song["duration"], own)
                inside.why = "timing"
                self.settle(path, "unsure", inside, choices=[*found[:5], inside])
                continue
            if own or (song.get("held") and not (best and best.sure)):
                try:
                    self.save(path, lrc.write(own or song["held"]))
                    self.settle(path, "embedded")
                except OSError as e:
                    self.settle(path, "failed", detail=str(e))
                continue
            if best is None:
                # Nothing found while a service was down isn't the last word.
                detail = "; ".join(f"{k}: {v}" for k, v in errors.items())
                self.settle(path, "none", detail=detail)
            elif not best.sure:
                self.settle(path, "unsure", best, choices=found[:6])
            else:
                try:
                    self.save(path, self.finder.text(best))
                    self.settle(path, "saved", best)
                except OSError as e:
                    self.settle(path, "failed", detail=str(e))

    def save(self, path, text):
        if not self.options.get("dry_run"):
            write_lrc(path, text, self.options["folder"], self.data_dir, self.started)

    def settle(self, path, result, sheet=None, detail="", choices=()):
        row = {"file": os.path.relpath(path, self.options["folder"]), "result": result, "detail": detail}
        if sheet:
            row.update(source=sheet.source, title=sheet.title, artist=sheet.artist, album=sheet.album,
                       seconds=sheet.duration, doubts=sheet.why)
        if choices:
            row["choices"] = [choice(self.finder, c) for c in choices]
        with self.lock:
            self.rows.append(row)
            self.done += 1

    def write_report(self):
        folder = os.path.join(self.data_dir, "reports")
        os.makedirs(folder, exist_ok=True)
        self.rows.sort(key=lambda row: row["file"].lower())
        out = {"when": self.started, "options": self.options, "errors": self.errors, "songs": self.rows}
        path = os.path.join(folder, self.started + ".json")
        for name in (path, os.path.join(folder, "last.json")):
            with open(name, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=1)
        with open(path[:-5] + ".html", "w", encoding="utf-8") as f:
            f.write(page(out, self.locale, self.summary()))
        self.report = path[:-5] + ".html"


def agree(one, other):
    """Whether two sheets hold the same words at the same moments."""
    a, b = lrc.sung(one), lrc.sung(other)
    x, y = [fold(line.text) for line in a], [fold(line.text) for line in b]
    if SequenceMatcher(None, " ".join(x).split(), " ".join(y).split(), False).ratio() < 0.6:
        return False
    gaps = [abs(a[m.a + k].ms - b[m.b + k].ms) for m in SequenceMatcher(None, x, y, False).get_matching_blocks() for k in range(m.size)]
    return bool(gaps) and statistics.median(gaps) <= 2500


def choice(finder, sheet):
    return {"source": sheet.source, "title": sheet.title, "artist": sheet.artist, "album": sheet.album,
            "seconds": sheet.duration, "doubts": sheet.why, "text": finder.text(sheet)}


def write_lrc(path, text, root, data_dir, when):
    """Saves the sheet beside the song, after backing up the one that's there."""
    target = os.path.splitext(path)[0] + ".lrc"
    if os.path.exists(target):
        backup = os.path.join(data_dir, "backup", when, os.path.relpath(target, root))
        os.makedirs(os.path.dirname(backup), exist_ok=True)
        shutil.copy2(target, backup)
    part = target + ".part"
    try:
        with open(part, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(part, target)
    finally:
        if os.path.exists(part):
            os.remove(part)


def page(report, locale, summary):
    from html import escape

    rows = []
    for kind in ("unsure", "none", "failed", "saved", "embedded", "had"):
        picked = [r for r in report["songs"] if r["result"] == kind]
        if not picked:
            continue
        rows.append(f"<h2>{escape(say(locale, 'kind_' + kind))} ({len(picked)})</h2><table>")
        for r in picked:
            match = f"{r['source']}: {r['artist']} - {r['title']}" if r.get("source") else r["detail"]
            why = ", ".join(say(locale, "why_" + w) for w in (r.get("doubts") or "").split(",") if w)
            rows.append(f"<tr><td>{escape(r['file'])}</td><td>{escape(match)}</td><td>{escape(why)}</td></tr>")
        rows.append("</table>")
    return (
        "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Multi Lyrics</title>"
        "<style>body{font:15px system-ui;max-width:1100px;margin:2rem auto;padding:0 1rem;color-scheme:light dark}"
        "table{border-collapse:collapse;width:100%}td{border-top:1px solid #8884;padding:.35rem .6rem .35rem 0;vertical-align:top}</style>"
        f"<h1>Multi Lyrics</h1><p>{escape(report['options']['folder'])}<br>{escape(summary)}</p>" + "".join(rows)
    )
