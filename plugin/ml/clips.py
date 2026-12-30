"""Pieces of a song, so each line of a sheet can be played by itself. Only MP3 can be cut
without decoding it. Any other format is played whole."""

import os
import threading

from .tags import RATES, size7

BITRATES = {
    3: (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
    2: (8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}
MAX_FILE = 200 * 1024 * 1024
MAX_READ = 512 * 1024
MAX_STREAMS = 32
PREROLL = 4608  # samples


def head(data, at):
    """A Layer III frame's (bytes, samples, rate), or None when there's no frame here."""
    if at + 4 > len(data) or data[at] != 0xFF or data[at + 1] & 0xE6 != 0xE2:
        return None
    version, rate, speed = data[at + 1] >> 3 & 3, data[at + 2] >> 2 & 3, data[at + 2] >> 4
    if version == 1 or rate == 3 or speed in (0, 15):
        return None
    hertz, samples = RATES[version][rate], 1152 if version == 3 else 576
    kbps = BITRATES[3 if version == 3 else 2][speed - 1]
    return samples // 8 * kbps * 1000 // hertz + (data[at + 2] >> 1 & 1), samples, hertz


def frames(path):
    """Where each frame starts, with one more entry for the end, and a frame's milliseconds."""
    if os.path.splitext(path)[1].lower() != ".mp3" or os.path.getsize(path) > MAX_FILE:
        return None
    with open(path, "rb") as f:
        data = f.read()
    at = 0
    while data[at:at + 3] == b"ID3" and at + 10 <= len(data):
        at += 10 + size7(data[at + 6:at + 10]) + (10 if data[at + 5] & 0x10 else 0)
    # Three frames in a row tell the audio from bytes that only look like a frame.
    for start in range(at, min(at + 256 * 1024, len(data))):
        here = start
        for _ in range(3):
            got = head(data, here)
            if not got:
                break
            here += got[0]
        else:
            break
    else:
        return None
    first = head(data, start)
    if any(mark in data[start:start + 64] for mark in (b"Xing", b"Info", b"VBRI")):
        start += first[0]
    spots = []
    while True:
        got = head(data, start)
        if not got or start + got[0] > len(data):
            break
        spots.append(start)
        start += got[0]
    if not spots:
        return None
    return spots + [start], first[1] * 1000 / first[2], first[1], data[spots[0]:spots[0] + 4]


def crc16(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = crc >> 1 ^ (0xA001 if crc & 1 else 0)
    return crc


def lead(first, spots, a, b, samples):
    """An info frame that tells the player to drop the frames decoded only to warm up.

    A frame leans on the ones before it, so a piece cut at a line would start with a click. The
    piece starts a few frames early instead, and the player skips those to the sample."""
    warm = min(a, PREROLL // samples)
    new = first[1] >> 3 & 3 == 3
    mono = first[3] >> 6 == 3
    top = bytes([0xFF, first[1] | 1, (9 if new else 10) << 4 | first[2] & 0x0C, first[3]])
    size = head(top, 0)[0]
    begin, total = spots[a - warm], b - a + warm
    whole = spots[b] - begin + size
    toc = bytes(min(255, (spots[a - warm + total * n // 100] - begin + size) * 256 // whole) for n in range(100))
    frame = top + bytes((17 if mono else 32) if new else (9 if mono else 17))
    frame += b"Xing" + (15).to_bytes(4, "big") + total.to_bytes(4, "big") + whole.to_bytes(4, "big") + toc + bytes(4)
    # A decoder is 529 samples late, and players add those to the delay written here.
    delay = warm * samples - 529
    frame += b"LAME3.100" + bytes([0, 0]) + bytes(8) + bytes([0, 0]) + (delay << 12).to_bytes(3, "big") + bytes(4)
    frame += (whole & 0xFFFFFFFF).to_bytes(4, "big") + bytes(2)
    frame += crc16(frame).to_bytes(2, "big")
    return frame.ljust(size, b"\0"), begin


class Clips:
    def __init__(self):
        self.lock = threading.Lock()
        self.maps, self.streams, self.next = {}, {}, 0

    def map(self, path):
        info = os.stat(path)
        key = (os.path.normcase(path), info.st_mtime_ns, info.st_size)
        with self.lock:
            if key in self.maps:
                return self.maps[key]
        found = frames(path)
        with self.lock:
            self.maps[key] = found
            while len(self.maps) > 8:
                self.maps.pop(next(iter(self.maps)))
        return found

    def open(self, path, start=0, end=None):
        """A stream of the song from one millisecond to another, or of the whole file."""
        first, last, out, front = 0, os.path.getsize(path), {}, b""
        cut = self.map(path) if end is not None else None
        if cut:
            spots, each, samples, top = cut
            a = min(int(start / each), len(spots) - 2)
            b = min(max(int(end / each), a + 1), len(spots) - 1)
            first, last, out = spots[a], spots[b], {"ms": round((b - a) * each)}
            if a:
                front, first = lead(top, spots, a, b, samples)
        with self.lock:
            self.next += 1
            name = f"clip-{self.next}"
            self.streams[name] = (path, first, last, front)
            while len(self.streams) > MAX_STREAMS:
                self.streams.pop(next(iter(self.streams)))
        return {"stream": name, "length": len(front) + last - first, **out}

    def read(self, name, offset, size):
        with self.lock:
            path, first, last, front = self.streams[name]
        offset, size = max(0, offset), max(0, min(size, MAX_READ))
        begun = front[offset:offset + size]
        offset, size = max(0, offset - len(front)), size - len(begun)
        with open(path, "rb") as f:
            f.seek(first + offset)
            return begun + f.read(max(0, min(size, last - first - offset)))

    def close(self, name):
        with self.lock:
            self.streams.pop(name, None)
