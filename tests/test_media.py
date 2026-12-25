"""Sound and film: the moment asked is the moment cut, the size asked is the size made, and nothing is called done that is not there."""
import shutil
import subprocess
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from actions import file_processor as fp
from core import jobs, media

HAVE = shutil.which("ffmpeg") and shutil.which("ffprobe")


class Moments(unittest.TestCase):
    def test_as_people_say_them(self):
        for said, want in (("1:20", 80), ("90", 90), (90, 90), ("1:02:03.5", 3723.5), ("1 dakika 20 saniye", 80), ("1,5 dakika", 90), ("bir buçuk dakika", 90), ("2dk", 120), ("45 sn", 45), ("-10", 90), ("son 10 saniye", 90),
                           ("son 1 dakika", 40), ("yirmi saniye", 20), ("30. saniyeden", 30), ("1 saat 2 dakika", 3720), ("", None), (None, None), (0, 0)):
            self.assertEqual(media.moment(said, 100), want, said)
        for said in ("abc", "dakika", "1:2:3:4", "yarın", "5 elma"):
            with self.assertRaises(media.MediaError, msg=said):
                media.moment(said, 100)


@unittest.skipUnless(HAVE, "ffmpeg")
class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = tempfile.TemporaryDirectory()
        cls.d = Path(cls.box.name)
        make = lambda name, *how: subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *how, str(cls.d / name)], check=True, stdin=subprocess.DEVNULL, timeout=120)      # noqa: E731
        make("gezi.mkv", "-f", "lavfi", "-i", "testsrc2=s=321x241:r=25:d=6", "-f", "lavfi", "-i", "sine=d=6", "-c:v", "mpeg4", "-q:v", "2", "-c:a", "pcm_s16le")
        make("duz.mp4", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=3", "-pix_fmt", "yuv420p")
        make("dik.mp4", "-display_rotation", "90", "-i", str(cls.d / "duz.mp4"), "-c", "copy")
        make("ses.mp3", "-f", "lavfi", "-i", "sine=d=5")
        make("kapak.jpg", "-f", "lavfi", "-i", "color=red:s=64x64:d=0.1", "-frames:v", "1")
        make("sarki.mp3", "-i", str(cls.d / "ses.mp3"), "-i", str(cls.d / "kapak.jpg"), "-map", "0", "-map", "1", "-c", "copy", "-disposition:v", "attached_pic")
        make("sessiz.wav", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "2")

    @classmethod
    def tearDownClass(cls):
        cls.box.cleanup()

    def setUp(self):
        out = tempfile.TemporaryDirectory()
        self.addCleanup(out.cleanup)
        self.out = Path(out.name)

    def test_what_is_in_it(self):
        self.assertEqual(media.probe(self.d / "dik.mp4")[1:4], (True, 240, 320))     # filmed upright
        song = media.probe(self.d / "sarki.mp3")
        self.assertEqual((song.film, song.sound), (False, True))                        # its cover is not a film
        for body in (b"", b"merhaba", bytes(4000)):
            (self.out / "x.mp4").write_bytes(body)
            with self.assertRaises(media.MediaError):
                media.probe(self.out / "x.mp4")

    def test_a_piece(self):
        out, m, _r = media.trim(self.d / "gezi.mkv", self.out / "a.mkv", "1,5 saniye", "0:04")
        self.assertAlmostEqual(m.seconds, 2.5, delta=0.15)
        self.assertEqual((m.wide, m.high, m.codec, m.sound), (320, 240, "h264", True))
        self.assertAlmostEqual(media.trim(self.d / "ses.mp3", self.out / "b.mp3", "-2")[1].seconds, 2, delta=0.1)
        for start, end, word in ((60, None, "sonrası yok"), (4, 2, "önce")):
            with self.assertRaises(media.MediaError) as said:
                media.trim(self.d / "gezi.mkv", self.out / "c.mkv", start, end)
            self.assertIn(word, str(said.exception))
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["a.mkv", "b.mp3"])

    def test_a_long_piece_is_copied_and_says_so(self):
        with mock.patch.object(media, "EXACT", 1):
            _o, m, remark = media.trim(self.d / "duz.mp4", self.out / "a.mp4", 0, 2)
        self.assertIn("yeniden kodlanmadan", remark)
        self.assertAlmostEqual(m.seconds, 2, delta=0.3)

    def test_smaller(self):
        out, m = media.shrink(self.d / "gezi.mkv", self.out / "a.mp4", megabytes=0.3)
        self.assertLessEqual(out.stat().st_size, 0.3 * 1024 * 1024)
        self.assertAlmostEqual(m.seconds, 6, delta=0.2)
        with self.assertRaises(media.MediaError):
            media.shrink(self.d / "gezi.mkv", self.out / "b.mp4", megabytes=0.02)
        with self.assertRaises(media.NoSmaller):
            media.shrink(out, self.out / "c.mp4", crf=18)
        self.assertEqual([p.name for p in self.out.iterdir()], ["a.mp4"])

    def test_other_formats(self):
        for name, ending, film in (("gezi.mkv", ".mp4", True), ("duz.mp4", ".gif", True), ("gezi.mkv", ".mp3", False), ("sarki.mp3", ".m4a", False), ("ses.mp3", ".ogg", False), ("ses.mp3", ".wav", False)):
            self.assertEqual(media.convert(self.d / name, self.out / f"x{ending}")[1].film, film, ending)
        for name, ending in (("duz.mp4", ".mp3"), ("ses.mp3", ".mp4"), ("ses.mp3", ".xyz")):
            with self.assertRaises(media.MediaError):
                media.convert(self.d / name, self.out / f"y{ending}")

    def test_a_picture_of_a_moment(self):
        from PIL import Image
        self.assertEqual(media.frame(self.d / "dik.mp4", self.out / "a.jpg", 1), 1)
        with Image.open(self.out / "a.jpg") as im:
            self.assertEqual(im.size, (240, 320))
        self.assertGreater(media.frame(self.d / "duz.mp4", self.out / "b.jpg", 3), 1.9)                    # the very end has a picture too
        with self.assertRaises(media.MediaError):
            media.frame(self.d / "duz.mp4", self.out / "c.jpg", 30)

    def test_stopping(self):
        made = []

        def work():
            try:
                media._run(["-re"], self.d / "gezi.mkv", [], self.out / "a.avi", 60)
            except media.MediaError as exc:
                made.append(str(exc))
        t = threading.Thread(target=work)
        t.start()
        end = time.monotonic() + 10
        while not jobs.cancel("gezi.mkv") and time.monotonic() < end:
            time.sleep(0.05)
        t.join(10)
        self.assertEqual((made, list(self.out.iterdir())), (["durduruldu"], []))

    def test_one_that_hangs_is_given_up(self):
        with mock.patch.object(media, "STILL", -1), self.assertRaises(media.MediaError) as said:
            media._run(["-re"], self.d / "gezi.mkv", [], self.out / "a.avi", 60)
        self.assertIn("takıldı", str(said.exception))
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_file_still_held_is_waited_for(self):
        """Windows holds a file for a moment after its program ended; that is no reason to fail."""
        real, tries = Path.replace, []

        def held(self, to):
            tries.append(1)
            if len(tries) < 3:
                raise PermissionError(13, "in use")
            return real(self, to)
        with mock.patch.object(Path, "replace", held):
            media.convert(self.d / "ses.mp3", self.out / "a.wav")
        self.assertEqual((len(tries), [p.name for p in self.out.iterdir()]), (3, ["a.wav"]))

    def test_speech_in_pieces(self):
        with mock.patch.object(media, "PIECE", 2):
            got = media.speech(self.d / "gezi.mkv", self.out)
        self.assertEqual([a for a, _p in got], [0, 2, 4])
        self.assertAlmostEqual(media.probe(got[1][1]).seconds, 2, delta=0.15)
        self.assertEqual(media.speech(self.d / "sessiz.wav", self.out), [])

    def test_the_transcript_names_what_is_missing(self):
        src = self.out / "toplanti.mp3"
        shutil.copy(self.d / "ses.mp3", src)
        said = iter(["Merhaba.", RuntimeError("503"), "Görüşürüz."])

        def model(*_a, **_k):
            v = next(said)
            if isinstance(v, Exception):
                raise v
            return types.SimpleNamespace(text=v)
        with mock.patch.object(media, "PIECE", 1.6), mock.patch("core.gemini.call", model):
            out = fp.file_processor({"file_path": str(src), "action": "transcribe"})
        self.assertIn("NOT complete: the parts beginning at 0:02", out)
        text = (self.out / "toplanti_transcript.txt").read_text(encoding="utf-8")
        self.assertEqual(text, "[0:00]\nMerhaba.\n\n[0:02]\n(bu bölüm yazıya dökülemedi)\n\n[0:03]\nGörüşürüz.")
        with mock.patch("core.gemini.call", side_effect=RuntimeError("503")):
            self.assertIn("failed", fp.file_processor({"file_path": str(src), "action": "transcribe"}))
        with mock.patch("core.gemini.call", side_effect=AssertionError("asked about silence")):
            self.assertIn("no speech", fp.file_processor({"file_path": str(self.d / "sessiz.wav"), "action": "transcribe"}))
        self.assertEqual(len(list(self.out.glob("*.txt"))), 1)


class Without(unittest.TestCase):
    def test_no_ffmpeg_is_said_and_nothing_is_left(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(media.shutil, "which", return_value=None):
            src = Path(t) / "v.mp4"
            src.write_bytes(b"\0\0\0\x18ftypmp42" + bytes(200))
            for action in ("trim", "convert", "compress", "extract_audio", "extract_frame", "transcribe"):
                said = fp.file_processor({"file_path": str(src), "action": action})
                self.assertIn("failed", said, action)
                self.assertIn("ffmpeg", said, action)
            voice = Path(t) / "not.ogg"
            voice.write_bytes(b"OggS" + bytes(range(256)))
            with mock.patch("core.gemini.call", return_value=types.SimpleNamespace(text="Yarın geliyorum.")):
                self.assertIn("Yarın geliyorum", fp.file_processor({"file_path": str(voice), "action": "transcribe"}))
            self.assertEqual(sorted(p.name for p in Path(t).iterdir()), ["not.ogg", "not_transcript.txt", "v.mp4"])

    def test_a_failed_ffmpeg_is_not_a_result(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "v.mp4"
            src.write_bytes(b"\0\0\0\x18ftypmp42" + bytes(200))
            for action in ("trim", "convert", "compress", "extract_audio", "extract_frame", "transcribe"):
                self.assertIn("failed", fp.file_processor({"file_path": str(src), "action": action}), action)
            self.assertEqual([p.name for p in Path(t).iterdir()], ["v.mp4"])


if __name__ == "__main__":
    unittest.main()
