"""The lyrics services. All but LRCLIB are private APIs that can change without notice, so each
one fails on its own and never takes the others down."""

import base64
import concurrent.futures
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

from . import lrc
from .match import Query, Sheet, alike, bare, lead, order, same_artist

AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) rox-multi-lyrics/1.0"
ENGINES = ("lrclib", "netease", "qq", "kugou")
NAMES = {"lrclib": "LRCLIB", "netease": "NetEase", "qq": "QQ Music", "kugou": "Kugou"}
KRC_KEY = bytes([64, 71, 97, 119, 94, 50, 116, 71, 81, 54, 49, 45, 206, 210, 110, 105])


class SourceError(Exception):
    pass


class Source:
    name = ""
    # Seconds between two requests, and how many run at once: these are free services.
    every = 0.15
    parallel = 6

    def __init__(self):
        self.slots = threading.Semaphore(self.parallel)
        self.lock = threading.Lock()
        self.next = 0.0
        self.quiet_until = 0.0

    def get(self, url, params=None, headers=None, data=None, deadline=None):
        if time.monotonic() < self.quiet_until:
            raise SourceError("resting after too many requests")
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        with self.slots:
            with self.lock:
                now = time.monotonic()
                wait = max(0.0, self.next - now)
                self.next = max(now, self.next) + self.every
            left = (deadline - now - wait) if deadline else 10
            if left < 0.5:
                raise SourceError("out of time")
            time.sleep(wait)
            request = urllib.request.Request(url, data=data, headers={"User-Agent": AGENT, **(headers or {})})
            try:
                with urllib.request.urlopen(request, timeout=min(10, left)) as answer:
                    return json.loads(answer.read(4 * 1024 * 1024).decode("utf-8", "replace"))
            except urllib.error.HTTPError as e:
                if e.code in (429, 503):
                    self.quiet_until = time.monotonic() + 60
                raise SourceError(f"HTTP {e.code}") from None
            except (OSError, ValueError) as e:
                raise SourceError(str(getattr(e, "reason", e)) or type(e).__name__) from None

    def search(self, query, deadline):
        raise NotImplementedError

    def close_enough(self, query, title, artist, seconds):
        """Whether a search result is worth a second request for its lyrics."""
        if max(alike(query.title, title), alike(bare(query.title), bare(title))) < 0.5:
            return False
        if same_artist(query.artist, artist) < 0.5:
            return False
        return not (query.duration and seconds and abs(query.duration - seconds) > 15)

    def nearest(self, query, hits, limit):
        """hits: (title, artist, seconds, ...). The closest in artist and length first."""
        hits = [h for h in hits if self.close_enough(query, *h[:3])]
        hits.sort(key=lambda h: (-same_artist(query.artist, h[1]), abs((query.duration or 0) - (h[2] or 0))))
        return hits[:limit]


def musixmatch_page(title, artist):
    """Musixmatch's own search page, for the user to open. The plugin never asks Musixmatch."""
    return musixmatch_words(f"{lead(artist)} {bare(title)}")


def musixmatch_words(words):
    return "https://www.musixmatch.com/search?" + urllib.parse.urlencode({"query": " ".join(words.split())[:200]})


def text_query(query):
    return f"{lead(query.artist)} {bare(query.title)}".strip()


class Lrclib(Source):
    id = "lrclib"
    name = "LRCLIB"
    every = 0.35
    parallel = 3

    def search(self, query, deadline):
        found = self.get(
            "https://lrclib.net/api/search",
            {"track_name": bare(query.title), "artist_name": lead(query.artist)},
            deadline=deadline,
        )
        return [
            Sheet(self.name, x.get("trackName") or "", x.get("artistName") or "", x.get("albumName") or "",
                  x.get("duration"), lrc.parse(x["syncedLyrics"]))
            for x in found
            if x.get("syncedLyrics")
        ]


class NetEase(Source):
    id = "netease"
    name = "NetEase"

    def search(self, query, deadline):
        found = self.get(
            "https://music.163.com/api/search/get", {"s": text_query(query), "type": 1, "limit": 15}, deadline=deadline
        )
        if found.get("code") not in (200, None):
            raise SourceError(f"code {found.get('code')}")
        hits = [
            (s["name"], ", ".join(a["name"] for a in s["artists"]), s["duration"] / 1000, s["album"]["name"], s["id"])
            for s in (found.get("result") or {}).get("songs") or []
        ]
        return each(self.nearest(query, hits, 3), lambda h: self.sheet(h, deadline))

    def sheet(self, hit, deadline):
        title, artist, seconds, album, song = hit
        got = self.get("https://music.163.com/api/song/lyric", {"id": song, "lv": 1, "kv": 1, "tv": -1}, deadline=deadline)
        return Sheet(self.name, title, artist, album, seconds, lrc.parse((got.get("lrc") or {}).get("lyric")))


class QQ(Source):
    id = "qq"
    name = "QQ Music"
    headers = {"Referer": "https://y.qq.com/"}

    def search(self, query, deadline):
        # The full search wants a login now. The search box's suggestions don't, but give no length.
        found = self.get(
            "https://c.y.qq.com/splcloud/fcgi-bin/smartbox_new.fcg",
            {"format": "json", "key": text_query(query)}, self.headers, deadline=deadline,
        )
        songs = (((found.get("data") or {}).get("song") or {}).get("itemlist")) or []
        hits = self.nearest(query, [(s["name"], s["singer"], None, s["mid"]) for s in songs], 3)
        return each(hits, lambda h: self.sheet(query, h, deadline))

    def sheet(self, query, hit, deadline):
        mid = hit[3]
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            text = pool.submit(
                self.get, "https://c.y.qq.com/lyric/fcgi-bin/fcg_query_lyric_new.fcg",
                {"songmid": mid, "format": "json", "nobase64": 1, "g_tk": 5381}, self.headers, deadline=deadline,
            )
            detail = self.get(
                "https://c.y.qq.com/v8/fcg-bin/fcg_play_single_song.fcg", {"songmid": mid, "format": "json"},
                self.headers, deadline=deadline,
            )
            got = text.result()
        song = (detail.get("data") or [None])[0]
        if not song:
            return None
        title, artist = song["name"], ", ".join(s["name"] for s in song["singer"])
        if not self.close_enough(query, title, artist, song.get("interval")):
            return None
        return Sheet(self.name, title, artist, (song.get("album") or {}).get("name") or "", song.get("interval"),
                     lrc.parse(got.get("lyric")))


class Kugou(Source):
    id = "kugou"
    name = "Kugou"

    def __init__(self, words=False):
        super().__init__()
        self.words = words

    def search(self, query, deadline):
        found = self.get(
            "https://mobileservice.kugou.com/api/v3/search/song",
            {"format": "json", "keyword": text_query(query), "page": 1, "pagesize": 20, "showtype": 1}, deadline=deadline,
        )
        hits = [
            (s["songname"], s["singername"], s["duration"], s.get("album_name") or "", s["hash"])
            for s in (found.get("data") or {}).get("info") or []
        ]
        return each(self.nearest(query, hits, 3), lambda h: self.sheet(h, deadline))

    def sheet(self, hit, deadline):
        title, artist, seconds, album, key = hit
        got = self.get(
            "https://krcs.kugou.com/search",
            {"ver": 1, "man": "yes", "client": "mobi", "keyword": "", "duration": int(seconds * 1000), "hash": key},
            deadline=deadline,
        )
        if not got.get("candidates"):
            return None
        best = got["candidates"][0]
        kind = "krc" if self.words else "lrc"
        file = self.get(
            "https://lyrics.kugou.com/download",
            {"ver": 1, "client": "pc", "id": best["id"], "accesskey": best["accesskey"], "fmt": kind, "charset": "utf8"},
            deadline=deadline,
        )
        raw = base64.b64decode(file.get("content") or "")
        if kind == "krc" and raw[:4] == b"krc1":
            raw = zlib.decompress(bytes(b ^ KRC_KEY[i % 16] for i, b in enumerate(raw[4:])))
            lines = lrc.parse_krc(raw.decode("utf-8", "replace"))
        else:
            lines = lrc.parse(raw.decode("utf-8", "replace"))
        return Sheet(self.name, title, artist, album, seconds, lines)


def each(hits, ask):
    """Asks for every hit at once, keeping what came when one of them fails. The source's own
    slots still hold how many requests run together."""
    if not hits:
        return []
    out, failed = [], None
    with concurrent.futures.ThreadPoolExecutor(len(hits)) as pool:
        for future in [pool.submit(ask, hit) for hit in hits]:
            try:
                sheet = future.result()
            except SourceError as e:
                failed = e
                continue
            if sheet is not None:
                out.append(sheet)
    if failed and not out:
        raise failed
    return out


class Finder:
    """Every switched-on service behind one search."""

    def __init__(self, settings, log=lambda text: None):
        self.words = settings.get("words", "lines")
        wordy = self.words != "lines"
        self.log = log
        makers = {"lrclib": Lrclib, "netease": NetEase, "qq": QQ, "kugou": lambda: Kugou(wordy)}
        # In the user's order, which decides between sheets that all clearly match.
        self.sources = [
            makers[i]() for i in settings.get("order", ENGINES) if i in makers and i not in settings.get("off", ())
        ]
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=20)

    def ask(self, sources, query, seconds):
        """Every source at once. Returns the sheets and what went wrong, by source name."""
        deadline = time.monotonic() + seconds
        waiting = {self.pool.submit(s.search, query, deadline): s for s in sources}
        done, late = concurrent.futures.wait(waiting, timeout=seconds)
        sheets, errors = [], {waiting[f].name: "too slow" for f in late}
        for future in late:
            future.cancel()
        for future in done:
            source = waiting[future]
            try:
                sheets += future.result()
            except SourceError as e:
                errors[source.name] = str(e)
            except Exception as e:  # an answer in a shape nobody expected
                errors[source.name] = f"unexpected answer ({type(e).__name__})"
        for name, reason in errors.items():
            self.log(f"{name}: {reason}")
        return sheets, errors

    def find(self, query, seconds=12.5):
        sheets, errors = self.ask(self.sources, query, seconds)
        return order(query, sheets, self.words, [s.name for s in self.sources]), errors

    def text(self, sheet):
        return lrc.write(sheet.lines, words=self.words != "lines")
