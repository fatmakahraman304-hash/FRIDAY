"""Arena Stüdyosu: the tool's routing and what reaches the HUD, with Arena faked.

The real page is not touched here (no network in tests); core/arena_driver.py's
page-reading scripts were checked against arena.ai by hand in Dec 2026.
"""
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from actions import arena_studio as tool


class FakePlayer:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        if name.startswith(("show_", "write_log")):
            return lambda *a, **k: self.calls.append((name, a))
        raise AttributeError(name)


class FakeDriver:
    def __init__(self, result, files_dir):
        self.result = result
        self.dir = Path(files_dir)
        self.busy = threading.Lock()
        self.last = {}
        self.voted = None

    def call(self, coro, timeout):
        import asyncio
        return asyncio.new_event_loop().run_until_complete(coro)

    async def run(self, kind, prompt, say, files=None):
        self.files = files
        return dict(self.result, kind=kind, prompt=prompt)

    async def follow_up(self, prompt, say, kind, files=None):
        self.files = files
        return dict(self.result, kind=kind, prompt=prompt)

    async def download(self, url, dest):
        from PIL import Image
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.suffix == ".png":
            Image.new("RGB", (64, 48), (200, 10, 10)).save(dest)
        else:
            dest.write_bytes(b"\0" * 2048)
        return dest

    async def screenshot_preview(self, dest):
        return None

    async def vote(self, which):
        self.voted = which
        return True


def _wait(pred, t=5.0):
    end = time.time() + t
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


class ArenaStudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch("core.arena_driver.OUT_DIR", Path(self.tmp.name))
        p.start()
        self.addCleanup(p.stop)

    def _use(self, result):
        drv = FakeDriver(result, self.tmp.name)
        p = patch.object(tool, "_driver", return_value=drv)
        p.start()
        self.addCleanup(p.stop)
        return drv

    def test_declared_as_an_action(self):
        self.assertEqual(tool.TOOL["name"], "arena_studio")
        self.assertIs(tool.TOOL["handler"], tool.arena_studio)

    def test_image_job_shows_a_and_b_side_by_side_and_speaks_after(self):
        self._use({"url": "https://arena.ai/c/x", "answers": {
            "A": {"imgs": ["https://s/a"], "vids": [], "text": ""},
            "B": {"imgs": ["https://s/b"], "vids": [], "text": ""}}})
        player, spoken = FakePlayer(), []
        reply = tool.arena_studio({"action": "create", "kind": "image", "prompt": "red cube"},
                                  player=player, speak=spoken.append)
        self.assertIn("Arena'ya verdim", reply)
        self.assertTrue(_wait(lambda: spoken))
        shown = [a for n, a in player.calls if n == "show_image"]
        self.assertEqual(len(shown), 1)
        self.assertTrue(shown[0][0].endswith("-AB.png"))
        self.assertIn("A solda", spoken[0])
        cards = [a[0] for n, a in player.calls if n == "show_hud"]
        self.assertEqual([c["state"] for c in cards], ["running", "ok"])

    def test_web_job_opens_the_live_preview(self):
        self._use({"url": "u", "answers": {}, "previews": {"A": "https://a.arena.site/",
                                                            "B": "https://b.arena.site/"}})
        player, spoken = FakePlayer(), []
        tool.arena_studio({"action": "create", "kind": "site", "prompt": "timer"},
                          player=player, speak=spoken.append)
        self.assertTrue(_wait(lambda: spoken))
        self.assertIn(("show_web", ("https://a.arena.site/", "ARENA · A")), player.calls)
        self.assertEqual(tool.arena_studio({"action": "show", "which": "b"}, player=player), "B sitesi ekranda.")

    def test_vote_and_no_audio(self):
        drv = self._use({"answers": {}})
        self.assertIn("Oyunu", tool.arena_studio({"action": "vote", "which": "a"}))
        self.assertEqual(drv.voted, "a")
        self.assertIn("ses", tool.arena_studio({"action": "create", "kind": "audio", "prompt": "x"}))

    def test_failure_is_reported_not_raised(self):
        drv = self._use({"answers": {}})

        async def boom(*a):
            from core.arena_driver import ArenaError
            raise ArenaError("Arena isteği başlatmadı.")
        drv.run = boom
        spoken = []
        tool.arena_studio({"action": "create", "kind": "image", "prompt": "x"}, speak=spoken.append)
        self.assertTrue(_wait(lambda: spoken))
        self.assertIn("başlatmadı", spoken[0])


class ArenaEditTests(ArenaStudioTests):
    def test_edit_uploads_the_users_picture_and_sends_it_back_to_the_phone(self):
        from PIL import Image
        drv = self._use({"url": "u", "answers": {
            "A": {"imgs": ["https://s/a"], "vids": [], "text": ""},
            "B": {"imgs": ["https://s/b"], "vids": [], "text": ""}}})
        uploads = Path(self.tmp.name) / "FRIDAY Uploads"
        uploads.mkdir()
        photo = uploads / "salon.jpg"
        Image.new("RGB", (40, 30), (10, 200, 10)).save(photo)
        sent = []
        with patch.object(tool, "_uploads_dirs", return_value=[uploads]), \
             patch.object(tool, "_send", side_effect=lambda path, dev, title: sent.append((path, dev)) or "gönderildi"):
            spoken = []
            reply = tool.arena_studio({"action": "edit", "prompt": "make the walls white"},
                                      player=FakePlayer(), speak=spoken.append)
            self.assertIn("yükledim", reply)
            self.assertTrue(_wait(lambda: spoken))
            self.assertTrue(_wait(lambda: sent))       # the phone copy may go out just after FRIDAY speaks
        self.assertEqual(drv.files, [str(photo)])
        self.assertEqual(sent[0][1], "telefon")
        self.assertTrue(sent[0][0].endswith("-AB.png"))

    def test_edit_without_a_picture_asks(self):
        self._use({"answers": {}})
        with patch.object(tool, "_uploads_dirs", return_value=[]):
            self.assertIn("Hangi resmi", tool.arena_studio({"action": "edit", "prompt": "x"}))

    def test_dropped_file_is_used_and_not_sent_anywhere(self):
        from PIL import Image
        drv = self._use({"url": "u", "answers": {"A": {"imgs": ["https://s/a"], "vids": [], "text": ""}}})
        f = Path(self.tmp.name) / "plan.png"
        Image.new("RGB", (20, 20)).save(f)
        player = FakePlayer()
        player.current_file = str(f)
        spoken = []
        with patch.object(tool, "_send") as send:
            tool.arena_studio({"action": "edit", "prompt": "add trees"}, player=player, speak=spoken.append)
            self.assertTrue(_wait(lambda: spoken))
        send.assert_not_called()
        self.assertEqual(drv.files, [str(f)])


if __name__ == "__main__":
    unittest.main()
