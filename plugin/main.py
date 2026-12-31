"""Multi Lyrics: a rox plugin that finds synced lyrics in several services.

rox starts this file and speaks newline-delimited JSON-RPC 2.0 with it over stdin and stdout.
stderr lands in rox's log. Only the standard library is used."""

import base64
import concurrent.futures
import json
import os
import re
import sys
import threading
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ml import clips, folder, lrc, match, pick, playing, settings, tags  # noqa: E402
from ml.match import Query, fold  # noqa: E402
from ml.sources import NAMES, Finder, musixmatch_page, musixmatch_words  # noqa: E402
from ml.words import say  # noqa: E402

VERSION = "1.11.0"
MAX_LYRICS = 256 * 1024
MAX_LINE = 900 * 1024
PAGE = 300
PLACES = ("first", "second", "third", "fourth")
KINDS = ("unsure", "none", "failed", "had")


LINE = re.compile(r"\d+:\d\d  ")


class Failure(Exception):
    def __init__(self, message, code=-32000):
        super().__init__(message)
        self.code = code


state = {"finder": None, "config": {}, "data_dir": "", "locale": "", "features": [], "jobs": {}, "next": 0, "settings": {}, "found": {}, "heard": "", "panel_asked": False}
cuts = clips.Clips()
out_lock, jobs_lock = threading.Lock(), threading.Lock()
# One guards the lyrics held for a song, the other a choice being saved.
found_lock, save_lock = threading.Lock(), threading.Lock()


def send(frame):
    line = (json.dumps(frame, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8", "replace")
    with out_lock:
        sys.stdout.buffer.write(line)
        sys.stdout.buffer.flush()


def log(text):
    sys.stderr.write(text.replace("\n", " ")[:2000] + "\n")
    sys.stderr.flush()


def tr(key, **values):
    return say(state["locale"], key, **values)


def hello(params):
    state["config"] = params.get("config") or {}
    state["data_dir"] = params.get("data_dir") or ""
    state["locale"] = params.get("locale") or ""
    state["features"] = params.get("features") or []
    state["settings"] = settings.load(state["data_dir"])
    use_settings()
    return {"name": "Multi Lyrics", "version": VERSION, "api": 1}


def use_settings():
    config = state["config"]
    state["finder"] = Finder({
        **state["settings"], "words": "last" if config.get("word_by_word") is True else "lines",
    }, log)
    log("sources: " + ", ".join(s.name for s in state["finder"].sources))


def keep(**changes):
    state["settings"] = settings.save(state["data_dir"], state["settings"], changes)


def lyrics(params):
    title, artist = str(params.get("title") or "").strip(), str(params.get("artist") or "").strip()
    # One line of a sheet isn't a song anybody could look up.
    if not title or not artist or LINE.match(title):
        return {"candidates": []}
    query = Query(title, artist, str(params.get("album") or ""), params.get("duration_secs"))
    found, errors = state["finder"].find(query)
    if not found and errors and len(errors) == len(state["finder"].sources):
        raise Failure("; ".join(f"{name}: {reason}" for name, reason in errors.items()))

    out, size = [], 0
    for place, sheet in enumerate(found[:12]):
        text = state["finder"].text(sheet)
        weight = len(text.encode("utf-8"))
        size += weight
        if weight > MAX_LYRICS or size > MAX_LINE // 2:
            continue
        item = {
            "artist": sheet.artist[:1000], "title": sheet.title[:1000],
            "album": sheet.album[:1000], "text": text, "synced": True,
            # rox saves by itself from 0.9 up. Its own score counts for 60 %, so 0.5 here keeps
            # a doubtful sheet under that bar however well its tags match.
            # The user's first choice gets the most, so it stays ahead of other clear matches.
            "confidence": (1.0 if place == 0 else 0.75) if sheet.sure else 0.5,
        }
        if sheet.duration:
            item["duration_secs"] = float(sheet.duration)
        out.append(item)
    return {"candidates": out}


def last_report():
    try:
        with open(os.path.join(state["data_dir"], "reports", "last.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# The panel. A node's id says what it is: "dir:<path>", "song:<path>", "kind:<result>", and
# "sheet:<path>|<n>|<text's hash>" for one of the lyrics found for a song. A track's key is
# "clip:<start>|<end>|<sheet>", a line of a sheet to play, "whole:<sheet>", or "file:<mark>|<path>",
# the song by itself. The mark changes with the .lrc, so rox never shows an old copy of it. A sheet
# whose <n> is "mine" is the .lrc beside the song.


def node(id, title, subtitle="", kind="playlist", flags=()):
    out = {"id": id, "title": (title or "-")[:1000], "subtitle": subtitle[:1000]}
    if "node-kind" in state["features"]:
        out["kind"] = kind
    if "flags" in state["features"]:
        out["flags"] = list(flags)
    return {"node": out}


def section(key):
    return [{"section": {"title": tr(key)}}] if "sections" in state["features"] else []


def answer_page(entries, notice="", cursor=None, link=None):
    page = {"entries": entries, "cursor": cursor}
    if notice and "notice" in state["features"]:
        page["notice"] = {"text": notice[:1000], **({"link": link} if link else {})}
    return page


def home_of(path):
    """The searched folder a path is in. Nothing outside those is read or written."""
    report = last_report()
    path = os.path.normpath(path)
    for root in state["settings"]["folders"] + ([report["options"]["folder"]] if report else []):
        try:
            if os.path.normcase(os.path.commonpath([root, path])) == os.path.normcase(os.path.normpath(root)):
                return root
        except ValueError:
            pass
    raise Failure(tr("outside"))


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02}" if seconds else ""


def saved_text(path):
    """The .lrc beside the song, or "" when there is none."""
    try:
        with open(os.path.splitext(path)[0] + ".lrc", encoding="utf-8-sig", errors="replace") as f:
            return f.read(MAX_LYRICS)
    except OSError:
        return ""


def has_lyrics(path):
    text = saved_text(path)
    return tr("has_synced" if lrc.synced(text) else "has_plain" if text.strip() else "has_none")


def results():
    """The last search's songs, put right with the .lrc files there are now. However a song got
    its lyrics, it counts as one that has them."""
    report = last_report()
    if not report:
        return "", []
    root, rows = report["options"]["folder"], []
    for row in report["songs"]:
        path, result = os.path.join(root, row["file"]), row["result"]
        if not os.path.isfile(path):
            continue
        if result in ("unsure", "none", "failed"):
            if lrc.synced(saved_text(path)):
                row = {**row, "result": "had"}
        elif report["options"].get("dry_run") or saved_text(path).strip():
            row = {**row, "result": "had"}
        else:
            row = {**row, "result": "none"}
        rows.append(row)
    return root, rows


def song_node(path, under="", report=None):
    row, flags = (report or {}).get(os.path.normcase(path)), ["lookup"]
    about = tr("kind_unsure") if row and row["result"] == "unsure" else has_lyrics(path)
    return node("song:" + path, os.path.splitext(os.path.basename(path))[0], " · ".join(x for x in (under, about) if x), flags=flags)


def musixmatch(path):
    song = tags.read(path)
    name = os.path.splitext(os.path.basename(path))[0]
    return {"url": musixmatch_page(song["title"] or name, song["artist"]), "label": tr("musixmatch")}


def one_song(items):
    if len(items) != 1 or not items[0].startswith(("song:", "file:")):
        raise Failure(tr("one_song"))
    path = file_of(items[0][5:]) if items[0].startswith("file:") else items[0][5:]
    home_of(path)
    return path


def search_choices(path):
    """What the search dialog offers: the artist and the title as the plain search has them, then other ways to write them."""
    song = tags.read(path)
    name = os.path.splitext(os.path.basename(path))[0]
    title, artist = song["title"] or name, song["artist"]
    short, inside = match.bare(title), match.BRACKET.sub("", title).strip()
    pieces = [p.strip() for p in re.split(r"\s*/\s*|\s+-\s+", short)]
    people = [p.strip() for p in match.SPLIT.split(artist)]

    def each(texts):
        return list(dict.fromkeys(" ".join(x.split())[:200] for x in texts if x.strip()))[:30]

    return {"artist": each([match.lead(artist), artist, *people]) + ["-"], "title": each([short, inside, *pieces, title, name])}


def report_rows():
    root, rows = results()
    return {os.path.normcase(os.path.join(root, r["file"])): r for r in rows}


def is_song(name):
    return os.path.splitext(name)[1].lower() in tags.EXTENSIONS and not name.startswith(".")


def browse(params):
    kind, _, rest = (params.get("node") or "").partition(":")
    start = int(params.get("cursor") or 0)
    if kind == "dir":
        home_of(rest)
        with os.scandir(rest) as found:
            inside = sorted(found, key=lambda e: e.name.lower())
        folders = [e.path for e in inside if e.is_dir() and not e.name.startswith((".", "$"))]
        songs = [e.path for e in inside if e.is_file() and is_song(e.name)]
        rows, both = report_rows(), [("d", p) for p in folders] + [("s", p) for p in songs]
        entries = [node("dir:" + p, os.path.basename(p), kind="folder", flags=["folder"]) if k == "d" else song_node(p, report=rows)
                   for k, p in both[start:start + PAGE]]
        more = start + PAGE
        return answer_page(entries, tr("dir_help"), str(more) if more < len(both) else None)
    if kind == "kind":
        root, rows = results()
        rows = [r for r in rows if r["result"] == rest]
        entries = []
        for row in rows[start:start + PAGE]:
            why = ", ".join(tr("why_" + w) for w in (row.get("doubts") or "").split(",") if w)
            match = f"{row['source']}: {row['artist']} - {row['title']}" if row.get("source") else row["detail"]
            path = os.path.join(root, row["file"])
            if rest == "none":
                entries.append(whole_song(path))
                continue
            if rest == "had":
                match, why = has_lyrics(path), ""
            entries.append(node("song:" + path, os.path.splitext(row["file"])[0], " · ".join(x for x in (match, why) if x),
                                flags=["unsure", "lookup"] if rest == "unsure" else ["lookup"]))
        more = start + PAGE
        said = {"unsure": tr("unsure_help"), "none": tr("none_help"), "had": tr("had_help") + panel_hint()}.get(rest, "")
        return answer_page(entries, said, str(more) if more < len(rows) else None)
    if kind == "now":
        return now_page()
    if kind == "song":
        return song_page(rest)
    if kind == "sheet":
        return sheet_page(rest)
    if kind:
        return answer_page([])
    return roots()


def panel_hint():
    """rox asks for a playing song's lyrics only with a switch of its own on. Until it has asked
    once, say where that is."""
    return "" if state["panel_asked"] else " " + tr("panel_off")


def song_page(rest, about=""):
    """The song, the lyrics it has, and every other sheet the services find, to compare or swap."""
    home_of(rest)
    text, entries = saved_text(rest), [whole_song(rest)]
    held = lrc.synced(text)
    if held:
        entries.append(node(sheet_id(rest, "mine", {"text": text}), tr("mine"), opening(text)))
    try:
        found = choices(rest)
    except Failure:
        # Without the services, the lyrics it has are still worth showing.
        if not held:
            raise
        found = []
    for n, c in enumerate(found):
        if held and c["text"].strip() == text.strip():
            continue
        why = ", ".join(tr("why_" + w) for w in c["doubts"].split(",") if w) or tr("fits")
        entries.append(node(sheet_id(rest, n, c), f"{c['source']}: {c['artist']} - {c['title']}",
                            " · ".join(x for x in (clock(c["seconds"]), why, opening(c["text"])) if x), flags=["sheet"]))
    said = tr("mine_help") + panel_hint() if held else tr("song_help" if found else "song_none")
    return answer_page(entries, about + said, link=musixmatch(rest))


def now_page():
    """The lyrics for the song that's playing."""
    try:
        song = playing.now()
    except (OSError, ValueError, RuntimeError, playing.subprocess.TimeoutExpired) as e:
        log(f"what's playing: {type(e).__name__}: {e}")
        raise Failure(tr("now_failed")) from None
    if not song:
        return answer_page([], tr("now_nothing"))
    # A line of a sheet is playing, so the song is the one that line was cut from.
    path = state["heard"] if LINE.match(song["title"]) and state["heard"] else song_file(song)
    if path:
        held = tags.read(path)
        return song_page(path, f"{held['artist']} - {held['title']}. ")
    name = " - ".join(x for x in (song["artist"], song["title"]) if x)
    return answer_page([], tr("now_outside", song=name), link={"url": musixmatch_page(song["title"], song["artist"]), "label": tr("musixmatch")})


def song_file(song):
    """The file in the searched folders with this title and artist."""
    title, artist, late = fold(song["title"]), fold(song["artist"]), time.monotonic() + 8
    files = [os.path.join(at, name) for root in state["settings"]["folders"] for at, _, names in os.walk(root) for name in names if is_song(name)]
    # Most files are named after their song, so those are read first.
    for path in sorted(dict.fromkeys(files), key=lambda p: title not in fold(os.path.basename(p))):
        held = tags.read(path)
        if fold(held["title"]) == title and fold(held["artist"]) == artist:
            return path
        if time.monotonic() > late:
            break
    return ""


def sheet_page(rest):
    """The sheet's lines, each a piece of the song. rox plays them one after another without a gap,
    so the song goes on and the line being sung is the one rox marks."""
    path, sheet = sheet_of(rest)
    lines = [x for x in lrc.parse(sheet["text"]) if x.text.strip()][:400]
    song = tags.read(path)
    if not lines or not cuts.map(path):
        entries = [track("whole:" + rest, song["title"] or tr("listen"), song, song["duration"] or 0)]
        entries += [node(f"line:{n}", x.text, clock(x.ms / 1000) or "0:00") for n, x in enumerate(lines)]
        return answer_page(entries, tr("whole_help"))
    end = int((song["duration"] or lines[-1].ms / 1000 + 10) * 1000)
    stops = [(0, tr("intro"))] if lines[0].ms >= 1000 else []
    for x in lines:
        # Two voices at once share a moment, so they share a row.
        if stops and x.ms - stops[-1][0] < 300:
            stops[-1] = (stops[-1][0], stops[-1][1] + " / " + x.text)
        else:
            stops.append((x.ms, x.text))
    ends = [start for start, _ in stops[1:]] + [max(end, stops[-1][0] + 1000)]
    return answer_page([
        track(f"clip:{start}|{stop}|{rest}", f"{clock(start / 1000) or '0:00'}  {text}", song, (stop - start) / 1000)
        for (start, text), stop in zip(stops, ends)
    ], tr("sheet_help"))


def whole_song(path):
    song, text = tags.read(path), saved_text(path)
    title = song["title"] or os.path.splitext(os.path.basename(path))[0]
    return track(f"file:{zlib.crc32(text.encode()):08x}|{path}", title, song, song["duration"] or 0, "lookup")


def file_of(rest):
    """The path in a "file:" key. Before 1.8 those had no mark."""
    mark, _, path = rest.partition("|")
    return path if path and re.fullmatch(r"[0-9a-f]{8}", mark) else rest


def own_lyrics(params):
    """What rox's Lyrics panel shows for a song played from here: rox can't see the .lrc beside it."""
    state["panel_asked"] = True
    kind, _, rest = str(params.get("key") or "").partition(":")
    if kind == "whole":
        text = sheet_of(rest)[1]["text"]
    elif kind == "file":
        path = file_of(rest)
        home_of(path)
        text = saved_text(path)
    else:
        return None
    if not text.strip() or len(text.encode("utf-8")) > MAX_LYRICS:
        return None
    return {"text": text, "synced": lrc.synced(text)}


def track(key, title, song, seconds, flag="sheet"):
    out = {"key": key, "title": title[:1000], "artist": (song["artist"] or "")[:1000], "duration_ms": int(seconds * 1000)}
    if "flags" in state["features"]:
        out["flags"] = [flag]
    return {"track": out}


def open_stream(params):
    kind, _, rest = str(params.get("key") or "").partition(":")
    start, end = 0, None
    if kind == "clip":
        start, end, rest = rest.split("|", 2)
    elif kind not in ("whole", "file"):
        raise Failure(tr("moved"))
    path = file_of(rest) if kind == "file" else rest.rsplit("|", 2)[0]
    home_of(path)
    if not is_song(path):
        raise Failure(tr("outside"))
    state["heard"] = path
    got = cuts.open(path, int(start), None if end is None else int(end))
    out = {"stream": got["stream"], "hint": os.path.splitext(path)[1][1:].lower(), "length": got["length"], "seekable": True, "live": False}
    if "ms" in got and "open-duration" in state["features"]:
        out["duration_ms"] = got["ms"]
    if kind == "whole" and "chapters" in state["features"]:
        lines = [x for x in lrc.parse(sheet_of(rest)[1]["text"]) if x.text.strip()]
        out["chapters"] = [{"start_ms": x.ms, "title": x.text[:500]} for x in lines[:500]]
    return out


def read_stream(params):
    try:
        data = cuts.read(params.get("stream"), int(params.get("offset") or 0), int(params.get("len") or 0))
    except KeyError:
        raise Failure(tr("gone_stream")) from None
    return {"data": base64.b64encode(data).decode("ascii")}


def roots():
    rows, entries = results()[1], []
    counts = [(k, sum(1 for r in rows if r["result"] == k)) for k in KINDS]
    if any(n for _, n in counts):
        entries += section("last_section")
        entries += [node("kind:" + k, tr("kind_" + k), str(n)) for k, n in counts if n]
    if os.name == "nt" and state["settings"]["folders"]:
        entries.insert(0, node("now:", tr("now"), tr("now_about")))
    if state["settings"]["folders"]:
        entries += section("folders_section")
        entries += [node("dir:" + p, os.path.basename(p) or p, p, "folder", ["folder", "kept"]) for p in state["settings"]["folders"]]
    order = " > ".join(s.name for s in state["finder"].sources) or "-"
    return answer_page(entries, tr("home") + " " + tr("order_now", order=order))


def search(params):
    asked = str(params.get("query") or "").strip()
    words, link = fold(asked).split(), {"url": musixmatch_page(asked[:200], ""), "label": tr("musixmatch")}
    folders = state["settings"]["folders"]
    if not folders:
        return answer_page([], tr("search_first"), link=link if words else None)
    if not words:
        return answer_page([])
    entries, seen, rows, late = [], set(), report_rows(), time.monotonic() + 8
    for root in folders:
        for at, inside, files in os.walk(root):
            inside[:] = sorted(d for d in inside if not d.startswith((".", "$")))
            for name in sorted(files):
                path = os.path.join(at, name)
                if is_song(name) and path not in seen and all(w in fold(name) for w in words):
                    seen.add(path)
                    entries.append(song_node(path, os.path.relpath(at, os.path.dirname(root)), rows))
            if len(entries) >= PAGE or time.monotonic() > late:
                return answer_page(entries[:PAGE], tr("search_cut"))
    return answer_page(entries, tr("search_help") if entries else tr("search_none"), link=link)


def opening(text):
    return " / ".join([x.text.strip() for x in lrc.parse(text) if x.text.strip()][:2])


def sheet_id(path, n, choice):
    return f"sheet:{path}|{n}|{zlib.crc32(choice['text'].encode()):08x}"


def choices(path):
    """The lyrics to pick from: the ones the last search left in doubt, or a new lookup."""
    home_of(path)
    key = os.path.normcase(path)
    row = report_rows().get(key)
    if row and row["result"] == "unsure" and row.get("choices"):
        return row["choices"]
    with found_lock:
        held = state["found"].get(key)
    if held and time.monotonic() - held[0] < 600:
        return held[1]
    song = tags.read(path)
    if not song["title"] or not song["artist"]:
        raise Failure(tr("no_tags"))
    sheets, errors = state["finder"].find(Query(song["title"], song["artist"], song["album"], song["duration"]))
    if not sheets and errors and len(errors) == len(state["finder"].sources):
        raise Failure("; ".join(f"{name}: {reason}" for name, reason in errors.items()))
    found = [folder.choice(state["finder"], sheet) for sheet in sheets[:12]]
    if found:
        with found_lock:
            state["found"][key] = (time.monotonic(), found)
            while len(state["found"]) > 50:
                state["found"].pop(next(iter(state["found"])))
    return found


def sheet_of(rest):
    path, n, mark = rest.rsplit("|", 2)
    if n == "mine":
        home_of(path)
        held = {"text": saved_text(path)}
        if sheet_id(path, n, held) == "sheet:" + rest:
            return path, held
        raise Failure(tr("moved"))
    found = choices(path)
    # A list looked up again may have another order, so the text has to be the one shown.
    if int(n) < len(found) and sheet_id(path, n, found[int(n)]) == "sheet:" + rest:
        return path, found[int(n)]
    raise Failure(tr("moved"))


def settle(path, **changes):
    """Notes in the last report what the user decided."""
    report = last_report()
    for row in (report or {}).get("songs", []):
        if os.path.normcase(os.path.join(report["options"]["folder"], row["file"])) == os.path.normcase(path):
            row.update(changes)
            row.pop("choices", None)
            settings.write(os.path.join(state["data_dir"], "reports", "last.json"), report)


def action(params):
    name, items, given = params.get("action"), params.get("items") or [], params.get("params") or {}
    if name == "test":
        said = [f"{row['name']}: {row['error'] or tr('works' if row['ok'] else 'off')}" for row in test_sources()]
        return {"message": " · ".join(said)}

    if name == "order":
        order = [i for i in dict.fromkeys(given.get(p) for p in PLACES) if i in NAMES]
        if not order:
            raise Failure(tr("order_empty"))
        keep(order=order, off=[i for i in NAMES if i not in order])
        use_settings()
        state["found"].clear()
        return {"message": tr("order_now", order=" > ".join(NAMES[i] for i in order))}

    if name == "scan":
        if len(items) > 1:
            raise Failure(tr("one_folder"))
        path = items[0].partition(":")[2] if items else ""
        if path:
            home_of(path)
        return {"job": start_scan(dict(given), path)}

    if name == "musixmatch":
        path = one_song(items)
        song = tags.read(path)
        name = " - ".join(x for x in (song["artist"], song["title"]) if x) or os.path.basename(path)
        # An action's link is a bare address. Only a notice's has a label.
        return {"message": tr("look_there", song=name), "link": musixmatch(path)["url"]}

    if name == "musixmatch_edit":
        choices = search_choices(one_song(items))
        # Without a list to pick from, a field can come back empty.
        artist, title = (str(given.get(k) or "").strip() or choices[k][0] for k in ("artist", "title"))
        words = str(given.get("words") or "").strip() or f"{'' if artist == '-' else artist} {title}"
        words = " ".join(words.split())[:200]
        return {"message": tr("look_there", song=words), "link": musixmatch_words(words)}

    if name == "forget":
        gone = [i[4:] for i in items if i.startswith("dir:")]
        keep(folders=[f for f in state["settings"]["folders"] if f not in gone])
        return {"message": tr("forgotten")}

    if name == "save":
        # A sheet can be saved from its own row or from any of its lines.
        kinds = {"sheet": 0, "whole": 0, "clip": 2}
        picked = {i.partition(":")[2].split("|", kinds[i.partition(":")[0]])[-1] for i in items if i.partition(":")[0] in kinds}
        if len(picked) != 1:
            raise Failure(tr("one_sheet"))
        with save_lock:
            path, sheet = sheet_of(picked.pop())
            if "source" not in sheet:
                return {"message": tr("saved_already")}
            folder.write_lrc(path, sheet["text"], home_of(path), state["data_dir"], time.strftime("%Y-%m-%d %H-%M-%S"))
            settle(path, result="saved", source=sheet["source"], artist=sheet["artist"], title=sheet["title"], doubts="", detail="")
        return {"message": tr("saved_one", song=os.path.splitext(os.path.basename(path))[0]), "flags": {item: [] for item in items}}

    if name == "reject":
        with save_lock:
            for item in items:
                if item.startswith("song:"):
                    settle(item[5:], result="none", detail="")
        return {"message": tr("rejected"), "flags": {item: ["lookup"] for item in items}}
    raise Failure("unknown action")


def options(params):
    """The dialogs' lists. rox picks the first option, so each starts with what's there now."""
    if params.get("action") == "musixmatch_edit" and params.get("field") in ("artist", "title"):
        found = search_choices(one_song(params.get("items") or []))[params["field"]]
        return {"options": [{"value": x, "label": tr("no_artist") if x == "-" else x} for x in found]}
    if params.get("action") != "order" or params.get("field") not in PLACES:
        raise Failure("unknown field")
    kept = state["settings"]
    now = [i for i in kept["order"] if i not in kept["off"]]
    at = PLACES.index(params["field"])
    first = now[at] if at < len(now) else "none"
    rest = [i for i in kept["order"] + ["none"] if i != first]
    return {"options": [{"value": i, "label": NAMES.get(i) or tr("nobody")} for i in [first] + rest]}


def test_sources():
    query, finder = Query("Living Hope", "Phil Wickham", "Living Hope", 327.0), state["finder"]
    sheets, errors = finder.ask(finder.sources, query, 12.5)
    return [
        {"id": s.id, "name": s.name, "ok": any(x.source == s.name and x.lines for x in sheets), "error": errors.get(s.name, "")}
        for s in finder.sources
    ]


def start_scan(wanted, path=""):
    """Searches a folder, asking for one with the system's dialog when none is given."""
    def begin(root):
        if not os.path.isdir(root):
            raise Failure(tr("bad_folder", folder=root))
        keep(folders=[root] + [f for f in state["settings"]["folders"] if f != root] if not path else state["settings"]["folders"])
        return folder.Job(state["finder"], state["data_dir"], {**wanted, "folder": root}, state["locale"], log)

    with jobs_lock:
        if any(not (j.finished or j.error) for j in state["jobs"].values()):
            raise Failure(tr("busy"))
        state["jobs"].clear()
        state["next"] += 1
        name = f"scan-{state['next']}"
        last = next(iter(state["settings"]["folders"]), "")
        job = begin(path) if path else pick.Picked(begin, last, state["locale"], log)
        state["jobs"][name] = job
    threading.Thread(target=job.run, daemon=True).start()
    return name


def job_state(params):
    with jobs_lock:
        job = state["jobs"].get(params.get("job"))
        if job is None:
            raise Failure(tr("gone"))
        return job.state()


def cancel(params):
    with jobs_lock:
        job = state["jobs"].get(params.get("job"))
    if job:
        job.stop.set()
    return None


METHODS = {
    "hello": hello,
    "provider.lyrics": lyrics,
    "source.lyrics": own_lyrics,
    "source.browse": browse,
    "source.search": search,
    "source.options": options,
    "source.action": action,
    "source.job": job_state,
    "source.cancel": cancel,
    "source.cover": lambda params: None,
    "source.open": open_stream,
    "source.read": read_stream,
    "source.close": lambda params: cuts.close(params.get("stream")),
}


def answer(rid, method, params):
    try:
        handler = METHODS.get(method)
        if handler is None:
            raise Failure(f"method not found: {method}", -32601)
        frame = {"jsonrpc": "2.0", "id": rid, "result": handler(params)}
    except Failure as e:
        frame = {"jsonrpc": "2.0", "id": rid, "error": {"code": e.code, "message": str(e)}}
    except Exception as e:
        log(f"{method}: {type(e).__name__}: {e}")
        frame = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32000, "message": f"{type(e).__name__}: {e}"}}
    send(frame)


def main():
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    # Job polls and audio get their own threads, so slow lookups never hold them up.
    quick = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    for raw in sys.stdin.buffer:
        if not raw.strip():
            continue
        try:
            frame = json.loads(raw)
        except ValueError:
            log("a line that isn't JSON")
            continue
        rid, method, params = frame.get("id"), frame.get("method"), frame.get("params") or {}
        if method is None:
            continue
        if method == "shutdown":
            send({"jsonrpc": "2.0", "id": rid, "result": None})
            break
        if method == "hello":
            answer(rid, method, params)
            continue
        (quick if method in ("source.job", "source.cancel", "source.options", "source.read", "source.close") else pool).submit(answer, rid, method, params)
    for job in list(state["jobs"].values()):
        job.stop.set()
    sys.stdout.flush()
    # Lookups still waiting on a service mustn't hold rox up.
    os._exit(0)


if __name__ == "__main__":
    main()
