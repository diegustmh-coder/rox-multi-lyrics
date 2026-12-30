"""Decides whether a sheet belongs to a recording. Wrong lyrics are worse than none, so
anything short of a clear match is only offered, never saved."""

import re
import unicodedata
from dataclasses import dataclass, field
from statistics import median
from typing import Optional

from . import lrc

VERSIONS = {
    "live": r"\blive\b|en vivo|ao vivo|现场|現場",
    "acoustic": r"\bacoustic\b|\bunplugged\b|house sessions?|songs? from home",
    "remix": r"\bre-?mix\b|\bmix\b",
    "instrumental": r"\binstrumental\b|\bkaraoke\b|performance tra(?:ck|x)|accompaniment|original key|background vocals|backing track|伴奏",
    "demo": r"\bdemo\b",
    "medley": r"\bmedley\b",
    "speed": r"\bsped up\b|\bslowed\b|\bnightcore\b",
}
VERSIONS = {name: re.compile(rx, re.I) for name, rx in VERSIONS.items()}
# Brackets that name an edition, not the song.
EDITION = re.compile(
    r"live|en vivo|acoustic|unplugged|remix|\bmix\b|version|remaster|feat\.?|\bft\.?|\bwith\b|studio|bonus|"
    r"original key|instrumental|karaoke|demo|medley|release|sessions?|songs? from|radio|edit|deluxe|single|"
    r"performance|explicit|mono|stereo|现场|伴奏",
    re.I,
)
BRACKET = re.compile(r"\s*[\(\[（【]([^)\]）】]*)[\)\]）】]")
SPLIT = re.compile(r"\s*(?:/|,|;|、|&|\bfeat\.?|\bft\.?|\bwith\b|\bx\b|\band\b)\s*", re.I)
JOINED = re.compile(r"\s*(?:/|,|;|、|\bfeat\.?|\bft\.?)\s*", re.I)


@dataclass
class Query:
    title: str
    artist: str
    album: str = ""
    duration: Optional[float] = None
    plain: str = ""  # lyrics the file already holds, to check a sheet against


@dataclass
class Sheet:
    source: str
    title: str
    artist: str
    album: str = ""
    duration: Optional[float] = None
    lines: list = field(default_factory=list)
    sure: bool = False
    why: str = ""
    rank: float = 0.0

    @property
    def has_words(self):
        return any(line.words for line in self.lines)


def fold(text):
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"['’`´]", "", text)
    return " ".join("".join(ch if ch.isalnum() else " " for ch in text).split())


def bare(title):
    """The title without the brackets that only name an edition."""
    title = BRACKET.sub(lambda m: "" if EDITION.search(m.group(1)) else m.group(0), title or "")
    title = re.sub(r"\s*#\w+.*$", "", title)
    title = re.sub(r"\s+-\s+[^-]*$", lambda m: "" if EDITION.search(m.group(0)) else m.group(0), title)
    return title.strip(" -") or (title or "").strip()


def versions(title, album=""):
    """What the title says it is. "Live" is taken from the album too, since it's often only there."""
    marks = "".join(m.group(0) for m in BRACKET.finditer(title or "")) + " " + "".join(
        re.findall(r"\s-\s.*$", title or "")
    )
    found = {name for name, rx in VERSIONS.items() if rx.search(marks)}
    if VERSIONS["live"].search("".join(m.group(0) for m in BRACKET.finditer(album or ""))):
        found.add("live")
    return found


def lead(artist):
    parts = [p for p in JOINED.split(artist or "") if p.strip()]
    return parts[0].strip() if parts else ""


def names(artist):
    return {fold(p) for p in SPLIT.split(artist or "") if fold(p)}


def alike(a, b):
    a, b = fold(a), fold(b)
    if not a or not b:
        return 0.0
    if a == b or a.replace(" ", "") == b.replace(" ", ""):
        return 1.0
    aw, bw = set(a.split()), set(b.split())
    return len(aw & bw) / len(aw | bw)


def same_artist(want, got):
    """1 for the same lead artist, 0.5 when they only share a name further down: a cover by
    someone else often credits the writer there."""
    a, b = lead(want), lead(got)
    if alike(a, b) == 1.0 or fold(a) == fold(got) or fold(want) == fold(got):
        return 1.0
    ours, theirs = names(want), names(got)
    if fold(b) in ours or (names(a) and names(a) == names(b)):
        return 1.0
    return 0.5 if ours & theirs else alike(a, b) * 0.5


def words_of(text):
    return set(fold(text).split())


def text_alike(a, b):
    """Share of the shorter text's words the other one has."""
    a, b = words_of(a), words_of(b)
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def judge(query, sheet):
    """Fills in sure, why and rank. Returns False for a sheet not worth offering."""
    sung = lrc.sung(sheet.lines)
    if len(sung) < 4 or len({line.ms for line in sung}) < 4:
        return False

    title = max(alike(query.title, sheet.title), alike(bare(query.title), bare(sheet.title)))
    artist = same_artist(query.artist, sheet.artist)
    if title < 0.5 or artist < 0.25:
        return False

    delta = None
    if query.duration and sheet.duration:
        delta = abs(query.duration - sheet.duration)
        if delta > 15:
            return False
    last = sung[-1].ms / 1000
    if query.duration and last > query.duration + 3:
        return False

    text = " ".join(line.text for line in sung)
    if len(lrc.CJK.findall(text)) > len(text) * 0.3 and not lrc.CJK.search(query.title + query.artist):
        return False

    doubts = []
    if title < 0.99:
        doubts.append("title")
    if artist < 1.0:
        doubts.append("artist")
    if delta is None or delta > 3:
        doubts.append("length")
    # Services label editions loosely. The same length to about a second says it's the same take.
    if versions(query.title, query.album) != versions(sheet.title, sheet.album) and (delta is None or delta > 1.5):
        doubts.append("version")
    if query.plain and text_alike(query.plain, text) < 0.6:
        doubts.append("text")
    if query.duration and last < query.duration * 0.3:
        doubts.append("incomplete")

    sheet.sure = not doubts
    sheet.why = ",".join(doubts)
    # A second of length often means another edit, with every line shifted.
    sheet.rank = title + artist + (1 - min(delta if delta is not None else 3, 3) / 3)
    return True


def gap(a, b):
    """How far apart two sheets time the same lines, in ms, or None when they share few."""
    first = {}
    for line in lrc.sung(b.lines):
        first.setdefault(fold(line.text), line.ms)
    seen, gaps = set(), []
    for line in lrc.sung(a.lines):
        key = fold(line.text)
        if key in first and key not in seen:
            seen.add(key)
            gaps.append(abs(line.ms - first[key]))
    return median(gaps) if len(gaps) >= 4 else None


def order(query, sheets, words="lines", priority=()):
    """Judges, compares the services with each other and sorts, best first. Among sheets that
    clearly match, the service the user put first wins."""
    kept = []
    for sheet in sheets:
        sheet.lines = lrc.tidy(sheet.lines, sheet.title, sheet.artist)
        if judge(query, sheet):
            kept.append(sheet)

    texts = [" ".join(line.text for line in lrc.sung(s.lines)) for s in kept]
    trusted = [sheet.sure for sheet in kept]
    for i, sheet in enumerate(kept):
        others = [j for j in range(len(kept)) if j != i]
        same = [j for j in others if text_alike(texts[i], texts[j]) >= 0.6]
        # Services file wrong songs under a right name and length. When trusted sheets hold
        # different words and nobody backs this one, a person has to look.
        backed = any(kept[j].source != sheet.source for j in same)
        if sheet.sure and not backed and any(trusted[j] and j not in same for j in others) and not query.plain:
            sheet.sure, sheet.why = False, "text"
        timed = [g for j in same if trusted[j] and (g := gap(sheet, kept[j])) is not None]
        agree = sum(1 for g in timed if g <= 1000)
        sheet.rank += 0.25 * min(agree, 3)
        # Two or more trusted sheets agree the words come at another time.
        if sheet.sure and len(timed) >= 2 and agree == 0:
            sheet.sure, sheet.why = False, "timing"

    def key(sheet):
        wordy = sheet.has_words
        prefer = {"first": wordy, "last": not wordy}.get(words, False)
        place = priority.index(sheet.source) if sheet.source in priority else len(priority)
        return (sheet.sure, prefer, -place if sheet.sure else 0, sheet.rank)

    kept.sort(key=key, reverse=True)

    # Copies count as agreement above, and only the best of them is offered.
    out, seen = [], set()
    for sheet in kept:
        mark = (tuple((line.ms // 250, fold(line.text)) for line in lrc.sung(sheet.lines)), sheet.has_words)
        if mark not in seen:
            seen.add(mark)
            out.append(sheet)
    return out
