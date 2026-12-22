"""What only a real Windows computer showed: a slow page change between accounts, and a render that dies with the
graphics driver."""
import asyncio
import os
import stat
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from core import gemini_web as g


class AccountSwitch(unittest.TestCase):
    """Chrome still shows the last account for a moment after it was told to open the next one."""

    def opened(self, account, urls):
        web = g.GeminiWeb.__new__(g.GeminiWeb)
        web.home = "https://gemini.test"
        seen = iter(urls)
        last = [None]

        async def state():
            last[0] = next(seen, last[0])
            return {"editor": True, "url": last[0]} if last[0] else {}

        async def go(_url):
            pass

        async def nap(_s):
            pass
        with mock.patch.object(web, "state", state), mock.patch.object(web, "_goto", go), mock.patch.object(g.asyncio, "sleep", nap):
            with ThreadPoolExecutor(1) as own:               # a browser test before this one may have left a loop in this thread
                return own.submit(lambda: asyncio.run(web._open(account))).result()

    def test_the_old_page_is_not_taken_for_a_missing_account(self):
        old, new = "https://gemini.test/u/0/app", "https://gemini.test/u/1/app"
        self.assertEqual(self.opened(1, [old, old, new])["url"], new)

    def test_going_back_to_the_first_account_waits_too(self):
        self.assertEqual(self.opened(0, ["https://gemini.test/u/1/app", "https://gemini.test/app"])["url"], "https://gemini.test/app")

    def test_a_page_that_did_not_come_is_asked_for_again(self):
        new = "https://gemini.test/u/1/app"
        self.assertEqual(self.opened(1, [""] * 30 + [new])["url"], new)
        with self.assertRaisesRegex(g.Unavailable, "sayfası açılmadı"):
            self.opened(1, [""])

    def test_an_account_that_is_not_signed_in_is_still_said(self):
        with self.assertRaises(g.Unavailable):
            self.opened(3, ["https://gemini.test/u/0/app"])


@unittest.skipIf(os.name == "nt", "the stand-in program is a shell script")
class RenderDriver(unittest.TestCase):
    def program(self, tmp, body):
        p = Path(tmp) / "blender"
        p.write_text(f"#!{sys.executable}\nimport json, os, sys\nfrom pathlib import Path\njob = Path(sys.argv[-1])\n"
                     f"req = json.loads((job / 'request.json').read_text())\n{body}\n(job / 'report.json').write_text('{{}}')\n", encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
        return str(p)

    def test_when_the_graphics_card_fails_the_processor_draws(self):
        from plugins import blender_studio as bs
        with tempfile.TemporaryDirectory() as tmp:
            exe = self.program(tmp, "if not req.get('cpu'):\n    os.abort()\n(job / 'render.png').write_bytes(b'x')")
            job = Path(tmp) / "is"
            job.mkdir()
            self.assertTrue(bs.invoke(exe, None, job, "render").get("cpu"))
            self.assertTrue((job / "render.png").is_file())

    def test_the_picture_still_comes_to_the_screen(self):
        from plugins import blender_studio as bs
        with tempfile.TemporaryDirectory() as tmp:
            scene, shown = Path(tmp) / "a.blend", []
            scene.write_bytes(b"BLENDER")

            def draw(_b, _s, folder, _m):
                (Path(folder) / "render.png").write_bytes(b"x")
                return {"cpu": True}
            player = mock.Mock(show_image=lambda p, *_a: shown.append(p))
            with mock.patch.object(bs, "ROOT", Path(tmp)), mock.patch.object(bs, "project_path", return_value=scene), \
                    mock.patch.object(bs, "ensure_live"), mock.patch("plugins._blender_knowledge.ensure"), \
                    mock.patch.object(bs, "invoke", draw):
                text = bs.process("render", "", None, binary="x", player=player)
        self.assertIn("işlemciyle", text)
        self.assertEqual(len(shown), 1)

    def test_a_mistake_in_the_scene_is_not_tried_twice(self):
        from plugins import blender_studio as bs
        with tempfile.TemporaryDirectory() as tmp:
            exe = self.program(tmp, "(Path(__file__).parent / 'kac').open('a').write('x')\nprint('ValueError: Sahnede etkin kamera yok')\nsys.exit(2)")
            job = Path(tmp) / "is"
            job.mkdir()
            with self.assertRaisesRegex(ValueError, "kamera yok"):
                bs.invoke(exe, None, job, "render")
            self.assertEqual((Path(tmp) / "kac").read_text(), "x")


if __name__ == "__main__":
    unittest.main()
