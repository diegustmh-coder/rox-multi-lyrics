"""Title, artist, album, length and lyrics of a music file, with the standard library alone.
Reads MP3, FLAC, M4A, Ogg Vorbis and Opus. Never writes."""

import os
import re
import struct

EXTENSIONS = {".mp3", ".flac", ".m4a", ".mp4", ".aac", ".ogg", ".oga", ".opus", ".wav", ".wma", ".ape", ".wv", ".aiff", ".aif"}
RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}
KBPS_V1 = {
    3: (0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448),
    2: (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384),
    1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
}
KBPS_V2 = {
    3: (0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256),
    2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
    1: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}
LYRICS = ("lyrics", "unsyncedlyrics", "syncedlyrics", "unsynced lyrics")


def read(path):
    """{title, artist, album, duration, lyrics: [text]}. What isn't known is empty or None."""
    out = {"title": "", "artist": "", "album": "", "duration": None, "lyrics": []}
    try:
        with open(path, "rb") as f:
            head = f.read(12)
            f.seek(0)
            if head[:4] == b"fLaC":
                flac(f, out)
            elif head[:4] == b"OggS":
                ogg(f, out)
            elif head[4:8] == b"ftyp":
                mp4(f, os.path.getsize(path), out)
            elif head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
                mp3(f, os.path.getsize(path), out)
    except (OSError, struct.error, IndexError, ValueError):
        pass
    if not out["title"] or not out["artist"]:
        artist, title = from_name(path)
        out["title"] = out["title"] or title
        out["artist"] = out["artist"] or artist
    return out


def from_name(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    stem = re.sub(r"^\d{1,3}\s*[-.]\s*", "", stem)
    artist, dash, title = stem.partition(" - ")
    return (artist.strip(), title.strip()) if dash else ("", stem.strip())


def put(out, key, value):
    value = value.replace("\0", "/").strip("/ \r\n") if key != "lyrics" else value.strip("\0")
    if key == "lyrics":
        if value.strip():
            out["lyrics"].append(value)
    elif value and not out[key]:
        out[key] = value


# MP3


def size7(b):
    return b[0] << 21 | b[1] << 14 | b[2] << 7 | b[3]


def text(kind, data):
    if kind == 1:
        return data.decode("utf-16", "replace")
    return data.decode({0: "latin-1", 2: "utf-16-be"}.get(kind, "utf-8"), "replace")


def after_text(kind, data):
    """Splits a frame's first string off."""
    if kind in (1, 2):
        at = 0
        while at + 1 < len(data) and data[at:at + 2] != b"\0\0":
            at += 2
        return data[at + 2:]
    return data[data.find(b"\0") + 1:]


def mp3(f, total, out):
    start = 0
    head = f.read(10)
    if head[:3] == b"ID3":
        major, flags, length = head[3], head[5], size7(head[6:10])
        start = 10 + length + (10 if flags & 0x10 else 0)
        id3(f.read(length), major, flags, out)
    f.seek(start)
    data = f.read(64 * 1024)
    for at in range(len(data) - 4):
        if data[at] == 0xFF and data[at + 1] & 0xE0 == 0xE0:
            seconds = frames(data, at, total - start - at)
            if seconds:
                out["duration"] = seconds
                return


def frames(data, at, length):
    b1, b2, b3 = data[at + 1], data[at + 2], data[at + 3]
    version, layer, rate, kbps = b1 >> 3 & 3, b1 >> 1 & 3, b2 >> 2 & 3, b2 >> 4
    if version == 1 or layer == 0 or rate == 3 or kbps in (0, 15):
        return None
    hz = RATES[version][rate]
    kbps = (KBPS_V1 if version == 3 else KBPS_V2)[layer][kbps]
    samples = 384 if layer == 3 else 1152 if layer == 2 or version == 3 else 576
    size = (12 * kbps * 1000 // hz + (b2 >> 1 & 1)) * 4 if layer == 3 else samples // 8 * kbps * 1000 // hz + (b2 >> 1 & 1)
    # A real frame is followed by another one.
    after = at + size
    if after + 1 < len(data) and not (data[after] == 0xFF and data[after + 1] & 0xE0 == 0xE0):
        return None
    mono = b3 >> 6 == 3
    side = at + 4 + ((17 if mono else 32) if version == 3 else (9 if mono else 17))
    if data[side:side + 4] in (b"Xing", b"Info") and data[side + 7] & 1:
        return struct.unpack(">I", data[side + 8:side + 12])[0] * samples / hz
    if data[at + 36:at + 40] == b"VBRI":
        return struct.unpack(">I", data[at + 50:at + 54])[0] * samples / hz
    return length * 8 / (kbps * 1000)


def id3(data, major, flags, out):
    if flags & 0x80 and major < 4:
        data = data.replace(b"\xff\x00", b"\xff")
    at = 0
    if flags & 0x40 and major >= 3:
        at = size7(data) if major == 4 else struct.unpack(">I", data[:4])[0] + 4
    short = major == 2
    wanted = {"TIT2": "title", "TT2": "title", "TPE1": "artist", "TP1": "artist", "TALB": "album", "TAL": "album"}
    while at + (6 if short else 10) <= len(data) and data[at]:
        if short:
            name, length, marks = data[at:at + 3], int.from_bytes(data[at + 3:at + 6], "big"), 0
            at += 6
        else:
            name = data[at:at + 4]
            length = size7(data[at + 4:at + 8]) if major == 4 else struct.unpack(">I", data[at + 4:at + 8])[0]
            marks = data[at + 9]
            at += 10
        frame, name = data[at:at + length], name.decode("latin-1")
        at += length
        if major == 4 and marks & 1:
            frame = frame[4:]
        if major == 4 and (marks & 2 or flags & 0x80):
            frame = frame.replace(b"\xff\x00", b"\xff")
        if not frame:
            continue
        kind, rest = frame[0], frame[1:]
        if name in wanted:
            put(out, wanted[name], text(kind, rest))
        elif name in ("USLT", "ULT"):
            put(out, "lyrics", text(kind, after_text(kind, rest[3:])))
        elif name in ("TXXX", "TXX"):
            value = after_text(kind, rest)
            label = text(kind, rest[: len(rest) - len(value)]).strip("\0").lower()
            if label in LYRICS:
                put(out, "lyrics", text(kind, value))
        elif name in ("SYLT", "SLT") and len(rest) > 5 and rest[3] == 2:
            sylt(kind, after_text(kind, rest[5:]), out)


def sylt(kind, data, out):
    from .lrc import stamp

    rows, wide = [], kind in (1, 2)
    while len(data) > 4:
        rest = after_text(kind, data)
        said = data[: len(data) - len(rest) - (2 if wide else 1)]
        if len(rest) < 4 or len(rest) >= len(data):
            break
        rows.append((struct.unpack(">I", rest[:4])[0], " ".join(text(kind, said).split())))
        data = rest[4:]
    if rows:
        put(out, "lyrics", "\n".join(f"[{stamp(ms)}]{said}" for ms, said in rows))


# FLAC, Ogg


def comments(data, out):
    at = 4 + struct.unpack("<I", data[:4])[0]
    count = struct.unpack("<I", data[at:at + 4])[0]
    at += 4
    artists = []
    for _ in range(count):
        length = struct.unpack("<I", data[at:at + 4])[0]
        key, _, value = data[at + 4:at + 4 + length].decode("utf-8", "replace").partition("=")
        at += 4 + length
        key = key.lower()
        if key == "artist":
            artists.append(value)
        elif key in ("title", "album"):
            put(out, key, value)
        elif key in LYRICS:
            put(out, "lyrics", value)
    put(out, "artist", "/".join(artists))


def flac(f, out):
    f.seek(4)
    last = False
    while not last:
        head = f.read(4)
        if len(head) < 4:
            return
        last, kind, length = head[0] & 0x80, head[0] & 0x7F, int.from_bytes(head[1:], "big")
        if kind == 0:
            data = f.read(length)
            bits = int.from_bytes(data[10:18], "big")
            hz, samples = bits >> 44, bits & (1 << 36) - 1
            out["duration"] = samples / hz if hz and samples else None
        elif kind == 4:
            comments(f.read(length), out)
        else:
            f.seek(length, 1)


def ogg(f, out):
    packets, packet = [], b""
    while len(packets) < 2:
        head = f.read(27)
        if len(head) < 27 or head[:4] != b"OggS":
            return
        lacing = f.read(head[26])
        for size in lacing:
            packet += f.read(size)
            if size < 255:
                packets.append(packet)
                packet = b""
        if len(packet) > 32 * 1024 * 1024:
            return
    opus = packets[0][:8] == b"OpusHead"
    hz = 48000 if opus else struct.unpack("<I", packets[0][12:16])[0]
    skip = struct.unpack("<H", packets[0][10:12])[0] if opus else 0
    f.seek(0, 2)
    f.seek(max(0, f.tell() - 128 * 1024))
    tail = f.read()
    at = tail.rfind(b"OggS")
    if at >= 0 and hz:
        samples = struct.unpack("<q", tail[at + 6:at + 14])[0]
        out["duration"] = max(0, samples - skip) / hz or None
    comments(packets[1][8 if opus else 7:], out)


# M4A


def atoms(f, start, end):
    at = start
    while at + 8 <= end:
        f.seek(at)
        size, name = struct.unpack(">I4s", f.read(8))
        head = 8
        if size == 1:
            size, head = struct.unpack(">Q", f.read(8))[0], 16
        elif size == 0:
            size = end - at
        if size < head:
            return
        yield name, at + head, min(at + size, end)
        at += size


def mp4(f, total, out):
    wanted = {b"\xa9nam": "title", b"\xa9ART": "artist", b"\xa9alb": "album", b"\xa9lyr": "lyrics"}
    for name, start, end in atoms(f, 0, total):
        if name != b"moov":
            continue
        for name, start, end in atoms(f, start, end):
            if name == b"mvhd":
                f.seek(start)
                data = f.read(32)
                scale, length = struct.unpack(">IQ", data[20:32]) if data[0] == 1 else struct.unpack(">II", data[12:20])
                out["duration"] = length / scale if scale else None
            elif name == b"udta":
                for name, start, end in atoms(f, start, end):
                    if name != b"meta":
                        continue
                    for name, start, end in atoms(f, start + 4, end):
                        if name != b"ilst":
                            continue
                        for name, start, end in atoms(f, start, end):
                            if name not in wanted:
                                continue
                            for part, at, stop in atoms(f, start, end):
                                if part == b"data":
                                    f.seek(at + 8)
                                    put(out, wanted[name], f.read(stop - at - 8).decode("utf-8", "replace"))
