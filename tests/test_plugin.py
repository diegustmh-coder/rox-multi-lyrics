import base64, json, os, shutil, subprocess, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "plugin"), HERE]
import main
from ml import clips, folder, lrc, match, pick, settings, sources, tags
from ml.match import Query, Sheet
from rpc import Plugin

SONG = ["How great the chasm", "How high the mountain", "In desperation I turned", "And spoke your name", "Then through the darkness", "The work is finished"]


def sheet(source="A", title="Living Hope", artist="Phil Wickham", seconds=327, album="", at=10, step=50, texts=SONG, words=False):
    lines = [lrc.Line(int((at + i * step) * 1000), t, ((int((at + i * step) * 1000), t),) if words else None) for i, t in enumerate(texts)]
    return Sheet(source, title, artist, album, seconds, lines)


Q = Query("Living Hope", "Phil Wickham", "Living Hope", 327.0)


class Lrc(unittest.TestCase):
    def test_compressed_offset_and_words(self):
        lines = lrc.parse("[offset:500]\n[00:10.00][01:00.5] Hola\n[00:20.00]<00:20.00>Uno <00:21.00>dos\n[00:00.00-1] 作曲 : X")
        self.assertEqual([(l.ms, l.text) for l in lines], [(9500, "Hola"), (19500, "Uno dos"), (60000, "Hola")])
        self.assertEqual(lrc.write(lines[1:2]), "[00:19.50] Uno dos\n")
        self.assertEqual(lrc.write(lines[1:2], words=True), "[00:19.50]<00:19.50>Uno <00:20.50>dos\n")

    def test_tidy(self):
        lines = lrc.parse("[00:00.00]Living Hope (Live) - Phil Wickham\n[00:01.00]作词 : A\n[00:02.00]Written by：B\n[00:03.00]---Verse 1---\n[00:04.00]How great\n[00:05.00]Lord - Phil Wickham\n")
        self.assertEqual([l.text for l in lrc.tidy(lines, "Living Hope", "Phil Wickham")], ["How great", "Lord - Phil Wickham"])

    def test_junk_is_not_synced(self):
        self.assertFalse(lrc.synced("[00:00.00-1] 作曲 : Isaac Watts"))
        self.assertFalse(lrc.synced("[00:00.00]a\n[00:00.00]b\n[00:00.00]c"))

    def test_krc(self):
        line = lrc.parse_krc("[1000,500]<0,200,0>How <200,300,0>great")[0]
        self.assertEqual((line.ms, line.text, line.words), (1000, "How great", ((1000, "How "), (1200, "great"))))


class Match(unittest.TestCase):
    def sure(self, query=Q, **k):
        got = match.order(query, [sheet(**k)])
        return got[0].sure if got else None

    def test_right_song(self):
        self.assertTrue(self.sure())
        self.assertTrue(self.sure(title="Living Hope (Remastered)"))

    def test_wrong_ones(self):
        self.assertIsNone(self.sure(title="NOKIA", artist="Drake"))
        self.assertFalse(self.sure(artist="Mezzo Piano、Phil Wickham"))
        self.assertFalse(self.sure(seconds=322))
        self.assertFalse(self.sure(title="Living Hope (Live)", seconds=329))
        self.assertFalse(self.sure(seconds=None))
        self.assertIsNone(self.sure(at=100))  # ends after the song does

    def test_backing_track_is_not_the_recording(self):
        q = Query("Living Hope [Original Key With Background Vocals]", "Phil Wickham", "", 327.0)
        self.assertFalse(self.sure(q, seconds=329))

    def test_songs_with_like_names(self):
        self.assertFalse(self.sure(Query("Amazing Grace", "Chris Tomlin", "", 327), title="Amazing Grace (My Chains Are Gone)", artist="Chris Tomlin"))

    def test_held_text_vetoes(self):
        self.assertFalse(self.sure(Query("Living Hope", "Phil Wickham", "", 327, plain="totally other words sung here by nobody")))

    def test_artists(self):
        self.assertEqual(match.same_artist("Casting Crowns/ Matthew West", "Casting Crowns"), 1)
        self.assertEqual(match.same_artist("Shane & Shane", "Shane and Shane"), 1)
        self.assertLess(match.same_artist("Phil Wickham", "Dan Musselman、Phil Wickham"), 1)

    def test_timing_outvoted(self):
        got = match.order(Q, [sheet("A"), sheet("B", at=11), sheet("C", at=40)])
        self.assertEqual([(s.source, s.sure) for s in got][2], ("C", False))

    def test_same_name_and_length_but_other_words(self):
        # NetEase really files another song under Leeland's I Wonder, with the same length.
        wrong = ["goodie goodies", "money honey", "beauty booty", "look around you", "party tonight", "dance some more"]
        got = match.order(Q, [sheet("A", texts=wrong), sheet("B")])
        self.assertEqual([s.sure for s in got], [False, False])
        got = match.order(Q, [sheet("A", texts=wrong), sheet("B"), sheet("C", at=11)])
        self.assertEqual({s.source: s.sure for s in got}, {"A": False, "B": True, "C": True})
        got = match.order(Query("Living Hope", "Phil Wickham", "", 327.0, plain=" ".join(SONG)), [sheet("A", texts=wrong), sheet("B")])
        self.assertEqual({s.source: s.sure for s in got}, {"A": False, "B": True})

    def test_nearest_length_wins(self):
        got = match.order(Q, [sheet("A", seconds=328.3, at=16), sheet("B", seconds=328.4, at=16.2), sheet("C", seconds=327.1), sheet("D", seconds=327.1, at=10.1)])
        self.assertIn(got[0].source, "CD")

    def test_priority(self):
        names = ["NetEase", "LRCLIB"]
        near, far = sheet("LRCLIB", seconds=327), sheet("NetEase", seconds=328.5, at=10.5)
        self.assertEqual(match.order(Q, [near, far], priority=names)[0].source, "NetEase")
        self.assertEqual(match.order(Q, [near, far], priority=names[::-1])[0].source, "LRCLIB")
        # First in line doesn't help one that isn't clearly the same recording.
        self.assertEqual(match.order(Q, [near, sheet("NetEase", seconds=335)], priority=names)[0].source, "LRCLIB")

    def test_finder_follows_the_settings(self):
        ids = lambda **k: [s.id for s in sources.Finder(settings.clean(k)).sources]
        self.assertEqual(ids(order=["musixmatch"]), ["lrclib", "netease", "qq", "kugou"])
        self.assertEqual(ids(order=["kugou", "lrclib"], off=["qq"]), ["kugou", "lrclib", "netease"])

    def test_word_preference(self):
        pair = lambda: [sheet("A"), sheet("B", at=11, words=True)]
        self.assertFalse(match.order(Q, pair(), "last")[0].has_words)
        self.assertTrue(match.order(Q, pair(), "first")[0].has_words)
        f = sources.Finder({})
        self.assertNotIn("<", f.text(pair()[1]))
        self.assertIn("<", sources.Finder({"words": "last"}).text(pair()[1]))


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Folder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp()
        cls.data = tempfile.mkdtemp()
        os.makedirs(os.path.join(cls.root, "sub"))
        os.makedirs(os.path.join(cls.root, ".stversions"))
        jobs = []
        def make(name, title="Living Hope", artist="Phil Wickham", extra=(), codec=()):
            jobs.append(subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "327",
                "-metadata", "title=" + title, "-metadata", "artist=" + artist, "-metadata", "album=Álbum", *extra, *codec, os.path.join(cls.root, name)]))
        make("a.mp3", codec=("-b:a", "32k"))
        make("copy.flac")
        make("b.m4a", codec=("-b:a", "32k"))
        make("o.opus", codec=("-c:a", "libopus", "-b:a", "16k"))
        make("v.ogg", codec=("-c:a", "libvorbis"))
        make("sub/junk.mp3", codec=("-b:a", "32k"))
        make("sub/has.mp3", codec=("-b:a", "32k"))
        make("sub/emb.mp3", extra=("-metadata", "lyrics-eng=" + lrc.write(sheet().lines)), codec=("-b:a", "32k"))
        make("sub/other.mp3", title="Unknown Song", codec=("-b:a", "32k"))
        make(".stversions/old.mp3", codec=("-b:a", "32k"))
        assert all(j.wait() == 0 for j in jobs)
        cls.put("sub/junk.lrc", "[00:00.00-1] 作曲 : X")
        cls.good = "[00:01.00]a\n[00:02.00]b\n[00:03.00]c\n"
        cls.put("sub/has.lrc", cls.good)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root)
        shutil.rmtree(cls.data)

    @classmethod
    def put(cls, name, text):
        with open(os.path.join(cls.root, name), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, name):
        with open(os.path.join(self.root, name), encoding="utf-8") as f:
            return f.read()

    def lrcs(self):
        return sorted(os.path.relpath(os.path.join(d, f), self.root).replace("\\", "/") for d, _, fs in os.walk(self.root) for f in fs if not f.endswith((".mp3", ".flac", ".m4a", ".opus", ".ogg")))

    def job(self, **options):
        finder = sources.Finder({})
        calls = []
        def ask(srcs, query, seconds):
            calls.append(query.title)
            return ([sheet()] if query.title == "Living Hope" else [sheet(seconds=320, title=query.title)]), {}
        finder.ask = ask
        job = folder.Job(finder, self.data, {"folder": self.root, **options}, "es")
        job.run()
        self.assertIsNone(job.error)
        return job, calls

    def test_formats(self):
        for name in ("a.mp3", "copy.flac", "b.m4a", "o.opus", "v.ogg"):
            t = tags.read(os.path.join(self.root, name))
            self.assertEqual((t["title"], t["artist"], t["album"]), ("Living Hope", "Phil Wickham", "Álbum"), name)
            self.assertAlmostEqual(t["duration"], 327, delta=0.3, msg=name)

    def test_scan(self):
        before = self.lrcs()
        self.job(dry_run=True)
        self.assertEqual(self.lrcs(), before)
        job, calls = self.job(subfolders=False, dry_run=True)
        self.assertEqual(job.total, 5)

        job, calls = self.job()
        self.assertEqual(self.lrcs(), ["a.lrc", "b.lrc", "copy.lrc", "o.lrc", "sub/emb.lrc", "sub/has.lrc", "sub/junk.lrc", "v.lrc"])
        self.assertEqual(sorted(calls), ["Living Hope", "Unknown Song"])  # copies ask once
        self.assertEqual(self.read("sub/has.lrc"), self.good)
        self.assertTrue(lrc.synced(self.read("sub/junk.lrc")))
        self.assertTrue(os.path.exists(os.path.join(self.data, "backup", job.started, "sub", "junk.lrc")))
        self.assertEqual({r["file"]: r["result"] for r in job.rows}[os.path.join("sub", "other.mp3")], "unsure")
        self.assertEqual(job.done, job.total)
        self.assertTrue(os.path.exists(job.report))

    def test_lines_play_from_their_moment(self):
        main.hello({"data_dir": self.data, "locale": "es", "config": {}, "features": ["notice", "flags", "chapters", "open-duration"]})
        main.keep(folders=[self.root])
        main.state["found"].clear()
        main.state["finder"].find = lambda q, *a, **k: ([sheet()], {})
        def lines(name):
            top = main.browse({"node": "song:" + os.path.join(self.root, name)})["entries"][1]["node"]["id"]
            return main.browse({"node": top})["entries"]
        rows = [e["track"] for e in lines("a.mp3")]
        self.assertEqual(len(rows), len(SONG) + 1)
        self.assertIn("0:10", rows[1]["title"])
        with open(os.path.join(self.root, "a.mp3"), "rb") as f:
            held, whole = f.read(), b""
        for row in rows:
            got = main.open_stream({"key": row["key"]})
            self.assertAlmostEqual(got["duration_ms"], row["duration_ms"], delta=60)
            part = base64.b64decode(main.read_stream({"stream": got["stream"], "offset": 0, "len": 524288})["data"])
            while len(part) < got["length"]:
                part += main.cuts.read(got["stream"], len(part), 1 << 30)
            if b"Xing" in part[:64]:
                size, tag = clips.head(part, 0)[0], part.index(b"Xing") + 154
                self.assertEqual(clips.crc16(part[:tag]).to_bytes(2, "big"), part[tag:tag + 2])
                self.assertIn(part[size:], held)
                part = part[size:]
                _, samples, hertz = clips.head(part, 0)
                spots = [0]
                while spots[-1] < len(part):
                    spots.append(spots[-1] + clips.head(part, spots[-1])[0])
                over = spots[len(spots) - 1 - round(got["duration_ms"] * hertz / samples / 1000)]  # the warm-up
                self.assertTrue(over and whole.endswith(part[:over]))
                part = part[over:]
            else:
                self.assertEqual(whole, b"")
            self.assertNotIn("chapters", got)
            whole += part
            self.assertEqual(main.cuts.read(got["stream"], got["length"], 10), b"")
            main.cuts.close(got["stream"])
        self.assertTrue(whole and whole in held)  # one line follows another with nothing lost
        with self.assertRaises(main.Failure):
            main.read_stream({"stream": got["stream"], "offset": 0, "len": 10})
        with self.assertRaises(main.Failure):
            main.open_stream({"key": "whole:" + os.path.join(tempfile.mkdtemp(), "x.mp3") + "|0|00000000"})
        rest = lines("copy.flac")
        self.assertEqual(len(main.open_stream({"key": rest[0]["track"]["key"]})["chapters"]), len(SONG))
        main.action({"action": "save", "items": [rows[1]["key"], rows[2]["key"]]})
        self.assertTrue(lrc.synced(self.read("a.lrc")))
        os.remove(os.path.join(self.root, "a.lrc"))

    def test_lyrics_inside_the_song_are_checked(self):
        self.assertTrue(folder.agree(sheet(at=11).lines, sheet().lines))
        for wrong in (sheet(at=30), sheet(texts=[t[::-1] for t in SONG])):
            self.assertFalse(folder.agree(wrong.lines, sheet().lines))
            job = folder.Job(sources.Finder({}), self.data, {"folder": self.root}, "es")
            path = os.path.join(self.root, "sub", "wrong.mp3")
            for sure, result in ((True, "unsure"), (False, "embedded")):
                found = sheet()
                found.sure = sure
                job.finder.find = lambda q, **k: ([found], {})
                job.ask([(path, {"title": "Living Hope", "artist": "Phil Wickham", "album": "", "duration": 327.0, "lyrics": [], "own": wrong.lines})])
                self.assertEqual(job.rows[-1]["result"], result)
                self.assertEqual(os.path.exists(path[:-4] + ".lrc"), not sure)
            self.assertEqual([c["source"] for c in job.rows[0]["choices"]], ["A", "Dentro de la canción"])
            os.remove(path[:-4] + ".lrc")


class Settings(unittest.TestCase):
    def test_cleans(self):
        d = tempfile.mkdtemp()
        got = settings.save(d, settings.load(d), {"order": ["qq", "bad", "qq", 3], "off": "x", "evil": 1, "folders": ["rel", d, d]})
        self.assertEqual((got["order"][0], len(got["order"]), got["off"], got["folders"]), ("qq", 4, [], [d]))
        self.assertNotIn("evil", got)
        self.assertEqual(settings.load(d), got)


class Panel(unittest.TestCase):
    """What rox's panel asks for, with the services answered by a stand-in."""

    def setUp(self):
        self.root, self.data = tempfile.mkdtemp(), tempfile.mkdtemp()
        os.mkdir(os.path.join(self.root, "sub"))
        self.song = os.path.join(self.root, "sub", "Phil Wickham - Living Hope.mp3")
        open(self.song, "wb").close()
        main.hello({"data_dir": self.data, "locale": "es", "config": {},
                    "features": ["notice", "flags", "sections", "node-kind"]})
        main.state["found"].clear()
        main.state["jobs"].clear()
        found = [sheet("LRCLIB"), sheet("NetEase", at=12)]
        for x in found:
            x.why = "length"
        main.state["finder"].find = lambda q, *a, **k: (found, {})

    def nodes(self, id):
        return [e["node"] for e in main.browse({"node": id, "cursor": None})["entries"] if "node" in e]

    def test_order_dialog(self):
        ask = lambda f: [o["value"] for o in main.options({"action": "order", "field": f})["options"]]
        self.assertEqual([ask(p)[0] for p in main.PLACES], ["lrclib", "netease", "qq", "kugou"])
        main.action({"action": "order", "params": {"first": "qq", "second": "qq", "third": "none", "fourth": "kugou"}})
        self.assertEqual([ask(p)[0] for p in main.PLACES], ["qq", "kugou", "none", "none"])
        self.assertEqual([len(set(ask(p))) for p in main.PLACES], [5] * 4)
        self.assertEqual([x.id for x in main.state["finder"].sources], ["qq", "kugou"])
        with self.assertRaises(main.Failure):
            main.action({"action": "order", "params": {p: "none" for p in main.PLACES}})

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_the_song_playing_now(self):
        main.keep(folders=[self.root])
        main.state["finder"].find = lambda q, *a, **k: ([sheet()], {})
        self.assertEqual(main.browse({})["entries"][0]["node"]["id"], "now:")
        held = main.tags.read(self.song)
        def page(song):
            with mock.patch.object(main.playing, "now", return_value=song):
                return main.browse({"node": "now:"})
        mine = page({"title": held["title"].upper(), "artist": held["artist"]})
        self.assertIn(self.song, mine["entries"][1]["node"]["id"])
        self.assertIn(held["title"], mine["notice"]["text"])
        other = page({"title": "Otra", "artist": held["artist"]})
        self.assertEqual(other["entries"], [])
        self.assertIn("Otra", other["notice"]["link"]["url"])
        self.assertEqual(page(None)["entries"], [])
        main.state["heard"] = self.song
        self.assertIn(self.song, page({"title": "1:22  a line", "artist": "x"})["entries"][1]["node"]["id"])
        with mock.patch.object(main.playing, "now", side_effect=RuntimeError("no")), self.assertRaises(main.Failure):
            main.browse({"node": "now:"})

    def test_musixmatch_is_only_a_link(self):
        main.keep(folders=[self.root])
        listed = self.nodes("dir:" + os.path.dirname(self.song))[0]
        self.assertEqual(listed["flags"], ["lookup"])
        said = main.action({"action": "musixmatch", "items": [listed["id"]]})
        self.assertRegex(said["link"], r"^https://www\.musixmatch\.com/search\?query=.*Living\+Hope")
        with self.assertRaises(main.Failure):
            main.action({"action": "musixmatch", "items": ["song:" + os.path.join(tempfile.mkdtemp(), "x.mp3")]})
        song = {"title": "Canción & más", "artist": "Marcos Witt", "album": "", "duration": 200.0, "lyrics": []}
        main.state["finder"].find = lambda q, *a, **k: ([], {})
        with mock.patch.object(main.tags, "read", return_value=song):
            notice = main.browse({"node": listed["id"]})["notice"]
        self.assertTrue(notice["link"]["url"].endswith("query=Marcos+Witt+Canci%C3%B3n+%26+m%C3%A1s"))
        with open(self.song[:-4] + ".lrc", "w", encoding="utf-8") as f:
            f.write("[00:01.00]uno\n[00:02.00]dos\n[00:03.00]tres\n[00:04.00]cuatro\n")
        self.assertEqual(self.nodes("dir:" + os.path.dirname(self.song))[0]["flags"], ["lookup"])
        link = main.search({"query": "nadie & nada"})["notice"]["link"]["url"]
        self.assertTrue(link.endswith("query=nadie+%26+nada"))

    def test_musixmatch_search_can_be_edited(self):
        main.keep(folders=[self.root])
        item = self.nodes("dir:" + os.path.dirname(self.song))[0]["id"]
        song = {"title": "Lord I Need You (feat. Matt Maher) [Songs from Home]", "artist": "Phil Wickham, Matt Maher", "album": "", "duration": 200.0, "lyrics": []}

        def values(field):
            return [o["value"] for o in main.options({"action": "musixmatch_edit", "field": field, "items": [item]})["options"]]

        def link(**given):
            return main.action({"action": "musixmatch_edit", "items": [item], "params": given})["link"]

        with mock.patch.object(main.tags, "read", return_value=song):
            self.assertEqual(values("artist"), ["Phil Wickham", "Phil Wickham, Matt Maher", "Matt Maher", "-"])
            self.assertEqual(values("title")[0], "Lord I Need You")
            self.assertIn(song["title"], values("title"))
            plain = main.action({"action": "musixmatch", "items": [item]})["link"]
            self.assertEqual(link(artist=values("artist")[0], title=values("title")[0], words=""), plain)
            self.assertEqual(link(), plain)
            self.assertTrue(link(artist="-", title="Lord I Need You").endswith("query=Lord+I+Need+You"))
            self.assertTrue(link(artist="Phil Wickham", title="x", words=" Matt  Maher ").endswith("query=Matt+Maher"))
        with self.assertRaises(main.Failure):
            main.options({"action": "musixmatch_edit", "field": "title", "items": [item, item]})

    def test_folder_to_saved_lyrics(self):
        main.keep(folders=[self.root])
        top = self.nodes(None)
        self.assertEqual((top[-1]["id"], top[-1]["flags"]), ("dir:" + self.root, ["folder", "kept"]))
        sub = self.nodes(top[-1]["id"])[0]
        song = self.nodes(sub["id"])[0]
        self.assertIn("sin letra", song["subtitle"])
        found = self.nodes(song["id"])
        self.assertEqual((len(found), found[1]["flags"]), (2, ["sheet"]))
        self.assertGreater(len(self.nodes(found[1]["id"])), 5)
        main.action({"action": "save", "items": [found[1]["id"]]})
        with open(self.song[:-4] + ".lrc", encoding="utf-8") as f:
            self.assertIn("[00:12.00]", f.read())
        self.assertIn("letra sincronizada", self.nodes(sub["id"])[0]["subtitle"])

    def test_stale_or_foreign_items_are_refused(self):
        main.keep(folders=[self.root])
        id = self.nodes("song:" + self.song)[0]["id"]
        for bad in (id[:-8] + "00000000", "sheet:" + os.path.join(tempfile.mkdtemp(), "x.mp3") + "|0|00000000"):
            with self.assertRaises(main.Failure):
                main.action({"action": "save", "items": [bad]})
        with self.assertRaises(main.Failure):
            main.browse({"node": "dir:" + os.path.join(self.root, "..")})

    def test_doubtful_from_the_last_search(self):
        row = {"file": os.path.relpath(self.song, self.root), "result": "unsure", "detail": "", "doubts": "length", "source": "A", "title": "T", "artist": "R",
               "choices": [{"source": "A", "title": "T", "artist": "R", "album": "", "seconds": 9, "doubts": "length", "text": "[00:01.00] uno\n"}]}
        settings.write(os.path.join(self.data, "reports", "last.json"), {"when": "w", "options": {"folder": self.root}, "songs": [row]})
        listed = self.nodes("kind:unsure")[0]
        self.assertEqual(listed["flags"], ["unsure", "lookup"])
        main.action({"action": "save", "items": [self.nodes(listed["id"])[0]["id"]]})
        self.assertEqual((self.nodes("kind:unsure"), len(self.nodes("kind:had"))), ([], 1))

    def test_a_song_without_lyrics_can_be_heard(self):
        row = {"file": os.path.relpath(self.song, self.root), "result": "none", "detail": ""}
        settings.write(os.path.join(self.data, "reports", "last.json"), {"when": "w", "options": {"folder": self.root}, "songs": [row]})
        got = main.browse({"node": "kind:none"})["entries"][0]["track"]
        self.assertEqual(got["flags"], ["lookup"])
        self.assertIn("musixmatch.com", main.action({"action": "musixmatch", "items": [got["key"]]})["link"])
        main.state["finder"].find = lambda q, *a, **k: ([], {})
        self.assertEqual(main.browse({"node": "song:" + self.song})["entries"][0]["track"]["key"], got["key"])
        heard = main.open_stream({"key": got["key"]})
        data = base64.b64decode(main.read_stream({"stream": heard["stream"], "offset": 0, "len": 100})["data"])
        with open(self.song, "rb") as f:
            self.assertEqual(data, f.read(100))
        for bad in (os.path.join(tempfile.mkdtemp(), "x.mp3"), self.song[:-4] + ".txt"):
            with self.assertRaises(main.Failure):
                main.open_stream({"key": "file:" + bad})

    def test_saved_lyrics_are_shown_and_handed_to_rox(self):
        main.keep(folders=[self.root])
        rows = [{"file": os.path.relpath(self.song, self.root), "result": "none", "detail": ""}]
        settings.write(os.path.join(self.data, "reports", "last.json"), {"when": "w", "options": {"folder": self.root}, "songs": rows})
        before = main.browse({"node": "kind:none"})["entries"][0]["track"]["key"]
        self.assertIsNone(main.own_lyrics({"key": before}))
        main.state["panel_asked"] = False
        text = "[00:01.00]uno\n[00:02.00]dos\n[00:03.00]tres\n[00:04.00]cuatro\n"
        with open(self.song[:-4] + ".lrc", "w", encoding="utf-8") as f:
            f.write(text)
        # A sheet the user put there by hand counts, without another search.
        self.assertEqual(self.nodes("kind:none"), [])
        listed = main.browse({"node": "kind:had"})
        self.assertIn("Proveedores", listed["notice"]["text"])
        self.assertEqual(listed["entries"][0]["node"]["subtitle"], "letra sincronizada")
        heard = main.browse({"node": listed["entries"][0]["node"]["id"]})["entries"][0]["track"]["key"]
        self.assertEqual(main.own_lyrics({"key": heard})["text"], text)
        self.assertNotIn("Proveedores", main.browse({"node": "kind:had"})["notice"]["text"])
        for how in ("saved", "embedded", "had"):
            rows[0]["result"] = how
            settings.write(os.path.join(self.data, "reports", "last.json"), {"when": "w", "options": {"folder": self.root}, "songs": rows})
            self.assertEqual([x["id"] for x in self.nodes(None) if x["id"].startswith("kind:")], ["kind:had"])
        def fail(*a, **k):
            return [], {x.name: "down" for x in main.state["finder"].sources}
        ask, main.state["finder"].find = main.state["finder"].find, fail
        main.state["found"].clear()
        page = main.browse({"node": "song:" + self.song})["entries"]
        key = page[0]["track"]["key"]
        self.assertNotEqual(key, before)
        for old in (key, before, "file:" + self.song):
            self.assertEqual(main.own_lyrics({"key": old}), {"text": text, "synced": True})
        self.assertIsNone(main.own_lyrics({"key": "clip:0|9|x|0|00000000"}))
        self.assertEqual(main.lyrics({"title": "1:22  a line", "artist": "x"}), {"candidates": []})
        self.assertEqual(len(page), 2)
        mine = page[1]["node"]
        self.assertEqual(mine["title"], "Tu letra guardada")
        self.assertGreaterEqual(len(main.browse({"node": mine["id"]})["entries"]), 4)
        self.assertIn("ya está guardada", main.action({"action": "save", "items": [mine["id"]]})["message"])
        main.state["finder"].find = ask
        others = self.nodes("song:" + self.song)
        self.assertEqual([x["flags"] for x in others], [[], ["sheet"], ["sheet"]])
        main.action({"action": "save", "items": [others[2]["id"]]})
        self.assertNotEqual(main.browse({"node": "song:" + self.song})["entries"][0]["track"]["key"], key)
        # The one just saved isn't listed twice.
        self.assertEqual(len(self.nodes("song:" + self.song)), 2)
        os.remove(self.song[:-4] + ".lrc")
        with self.assertRaises(main.Failure):
            main.browse({"node": mine["id"]})
        with self.assertRaises(main.Failure):
            main.own_lyrics({"key": "file:" + os.path.join(tempfile.mkdtemp(), "x.mp3")})

    def test_search(self):
        self.assertIn("carpeta", main.search({"query": "living"})["notice"]["text"])
        main.keep(folders=[self.root])
        self.assertEqual(len(main.search({"query": "hope living"})["entries"]), 1)
        self.assertEqual(main.search({"query": "nothing"})["entries"], [])

    def test_picked_folder(self):
        def run(answer):
            job = pick.Picked(lambda root: folder.Job(main.state["finder"], self.data, {"folder": root, "dry_run": True}, "es"),
                              "", "es", lambda t: None, ask=lambda *a: answer)
            self.assertIn("ventana", job.state()["text"])
            job.run()
            return job.state()
        self.assertIn("No se eligió", run("")["message"])
        self.assertTrue(run(self.root)["finished"])


class Rpc(unittest.TestCase):
    def test_talk(self):
        p = Plugin()
        self.assertEqual(p.hello["result"]["api"], 1)
        self.assertIn("notice", p.call("source.browse", {"node": None, "cursor": None})["result"])
        self.assertIn("fuera", p.call("source.action", {"action": "scan", "items": ["dir:C:\\\\x"], "params": {}})["error"]["message"])
        self.assertEqual(p.call("source.options", {"action": "order", "field": "first", "items": []})["result"]["options"][0]["value"], "lrclib")
        self.assertEqual(p.call("nope", {})["error"]["code"], -32601)
        self.assertEqual(p.call("provider.lyrics", {"artist": "", "title": ""})["result"], {"candidates": []})
        self.assertEqual(p.close(), 0)

    def test_ends_with_stdin(self):
        p = Plugin()
        p.p.stdin.close()
        self.assertEqual(p.p.wait(5), 0)


if __name__ == "__main__":
    unittest.main()
