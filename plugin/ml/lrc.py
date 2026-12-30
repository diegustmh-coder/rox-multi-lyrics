"""Reading, cleaning and writing LRC. A sheet is a list of Line, in time order."""

import re
from typing import NamedTuple, Optional

STAMP = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
WORD = re.compile(r"<(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?>")
OFFSET = re.compile(r"^\[offset:\s*([+-]?\d+)\s*\]", re.I | re.M)
KRC_LINE = re.compile(r"^\[(\d+),(\d+)\](.*)$")
KRC_WORD = re.compile(r"<(\d+),(\d+),\d+>([^<]*)")

# Credits the Chinese services put among the lyrics, and section marks.
CREDIT = re.compile(
    r"^\s*(?:(?:作词|作詞|作曲|编曲|編曲|制作人|製作人|制作|混音|母带|监制|录音|和声|吉他|贝斯|鼓|键盘|出品|发行|词|詞|曲|翻译|歌词)[^:：]{0,12}\s*[:：]"
    r"|(?:lyrics|written|composed|produced|arranged|lyricist|composer|producer)(?:\s+by)?\s*[:：])",
    re.I,
)
SECTION = re.compile(
    r"^\s*(?:-{2,}.*-{2,}|[\[(]?\s*(?:verse|chorus|bridge|pre-?chorus|intro|outro|refrain|tag|interlude|instrumental)\s*\d*\s*[\])]?\s*:?)\s*$", re.I
)
PLACEHOLDER = re.compile(r"纯音乐|純音樂|没有填词|暂无歌词|QQ音乐享有|酷狗音乐")
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


class Line(NamedTuple):
    ms: int
    text: str
    words: Optional[tuple] = None  # ((ms, text), ...)


def millis(m, s, frac):
    return (int(m) * 60 + int(s)) * 1000 + (int(frac.ljust(3, "0")[:3]) if frac else 0)


def parse(text):
    """LRC, enhanced LRC and compressed LRC ([t1][t2] line) into lines."""
    text = (text or "").replace("\ufeff", "")
    shift = OFFSET.search(text)
    shift = int(shift.group(1)) if shift else 0
    out = []
    for raw in text.splitlines():
        raw = raw.strip()
        stamps, at = [], 0
        while True:
            found = STAMP.match(raw, at)
            if not found:
                break
            stamps.append(millis(*found.groups()))
            at = found.end()
            while at < len(raw) and raw[at] == " ":
                at += 1
        if not stamps:
            continue
        body, words = raw[at:], None
        marks = list(WORD.finditer(body))
        if marks:
            words = []
            for i, mark in enumerate(marks):
                end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
                words.append((max(0, millis(*mark.groups()) - shift), body[mark.end():end]))
            body = body[: marks[0].start()] + "".join(w for _, w in words)
        body = " ".join(body.split())
        for ms in stamps:
            # Word times are absolute, so they only fit a line sung once.
            keep = tuple(words) if words and len(stamps) == 1 else None
            out.append(Line(max(0, ms - shift), body, keep))
    out.sort(key=lambda line: line.ms)
    return out


def parse_krc(text):
    out = []
    for raw in text.splitlines():
        found = KRC_LINE.match(raw.strip())
        if not found:
            continue
        start = int(found.group(1))
        words = tuple((start + int(o), w) for o, _, w in KRC_WORD.findall(found.group(3)))
        body = " ".join("".join(w for _, w in words).split())
        out.append(Line(start, body, words or None))
    out.sort(key=lambda line: line.ms)
    return out


def tidy(lines, title="", artist=""):
    """Drops credits, section marks, a leading "title - artist" line and repeated blanks."""
    from .match import fold

    names = [fold(n) for n in (title, artist) if fold(n)]
    out, sung = [], False
    for line in lines:
        text = line.text
        if text and (CREDIT.match(text) or SECTION.match(text) or PLACEHOLDER.search(text)):
            continue
        if text and not sung:
            head = fold(text)
            # "Living Hope (Live) - Phil Wickham" on the first line is a heading.
            if " - " in text and any(n in head for n in names):
                continue
            sung = True
        if not text and (not out or not out[-1].text):
            continue
        out.append(line)
    return out


def stamp(ms):
    cs = (ms + 5) // 10
    return f"{cs // 6000:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def write(lines, words=False):
    rows = []
    for line in lines:
        if words and line.words:
            body = "".join(f"<{stamp(ms)}>{text}" for ms, text in line.words).rstrip()
        else:
            body = line.text
        rows.append(f"[{stamp(line.ms)}] {body}".rstrip() if not (words and line.words) else f"[{stamp(line.ms)}]{body}")
    return "\n".join(rows) + "\n"


def sung(lines):
    return [line for line in lines if line.text]


def synced(text):
    """Whether a file's text really follows a song: several lines at different times."""
    lines = sung(parse(text))
    return len(lines) >= 3 and len({line.ms for line in lines}) >= 3
