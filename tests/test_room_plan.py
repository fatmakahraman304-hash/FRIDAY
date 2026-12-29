"""The plan of a room the phone was shown (core/room_plan.py), its background work (core/phone_jobs.py) and the phone as a camera (core/phone_camera.py)."""
import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from core import phone_camera, phone_jobs, room_plan as rp

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


class Plan(unittest.TestCase):
    def test_what_cannot_be_a_room_is_left_out(self):
        good = [[0, 0], [4, 0], [4, 3], [0, 3]]
        plan = rp.clean({"rooms": [{"name": "A", "outline": good, "height": 99}, {"outline": [[0, 0], [1, 1], [1, 0], [0, 1]]}, {"outline": [[0, 0], [float("nan"), 1], [2, 2]]}, {"outline": "x"}, {}],
                         "openings": [{"kind": "door", "a": [1, .1], "b": [1.9, -.1]}, {"kind": "window", "a": [9, 9], "b": [10, 9]}, {"a": 1}], "furniture": [{"name": "M", "rect": [1, 1, 2, 2]}, {"name": "dış", "rect": [8, 8, 9, 9]}, {"rect": [1]}]})
        self.assertEqual((len(plan["rooms"]), plan["rooms"][0]["height"], len(plan["openings"]), len(plan["furniture"])), (1, 0, 1, 1))
        self.assertEqual((plan["openings"][0]["a"], plan["openings"][0]["b"]), ((1.0, 0.0), (1.9, 0.0)))          # onto the wall
        with self.assertRaises(rp.NoPlan):
            rp.clean({"rooms": []})

    def test_measured_walls_are_made_square_only_when_they_nearly_are(self):
        plan = rp.from_corners({"corners": [[0, 0], [4.01, .02], [3.99, 3], [0, 2.98]], "name": "Oda"})
        self.assertEqual(plan["rooms"][0]["outline"], [(0.0, 0.0), (4.0, 0.0), (4.0, 2.98), (0.0, 2.98)])
        self.assertEqual(plan["rooms"][0]["height"], 0)                                                            # not measured: not written
        askew = rp.from_corners({"corners": [[0, 0], [4, 0], [5.5, 3], [0, 3]]})
        self.assertAlmostEqual(abs(rp.area2(askew["rooms"][0]["outline"])) / 2, 14.25, delta=0.05)

    def test_an_estimate_says_it_is_one(self):
        room = {"rooms": [{"name": "Salon", "outline": [[0, 0], [4, 0], [4, 3], [0, 3]]}]}
        words = lambda plan: " ".join(d[1] for k, _l, d in rp.drawing(plan).items if k == "text")                                                                     # noqa: E731
        self.assertIn("TAHMİN", words(rp.clean(room)))
        self.assertIn("TELEFONLA ALINDI", words(rp.clean({**room, "measured": True})))
        self.assertIn("tahmin", rp.told(rp.clean(room)))

    def test_the_wall_between_two_rooms_is_drawn_once_and_the_door_goes_through(self):
        plan = rp.clean({"rooms": [{"name": "A", "outline": [[0, 0], [4, 0], [4, 3], [0, 3]]}, {"name": "B", "outline": [[4.1, 0], [7, 0], [7, 3], [4.1, 3]]}], "openings": [{"kind": "door", "a": [4, 1], "b": [4, 1.9]}]})
        upright = [d for k, layer, d in rp.drawing(plan).items if k == "line" and layer == "duvar" and abs(d[0][0] - d[1][0]) < 1e-6 and 3.9 < d[0][0] < 4.2]
        self.assertEqual({round(d[0][0], 2) for d in upright}, {4.0, 4.1})
        self.assertAlmostEqual(sum(abs(d[0][1] - d[1][1]) for d in upright), 2 * (3 - 0.9), delta=0.02)

    def test_the_files_open(self):
        with tempfile.TemporaryDirectory() as d:
            plan = rp.clean({"rooms": [{"name": "Salon", "outline": [[0, 0], [4, 0], [4, 3], [0, 3]]}], "proposal": [{"name": "Masa", "rect": [1, 1, 2, 2]}]})
            out = rp.write(plan, Path(d))
            self.assertEqual(rp.write(plan, Path(d))["png"].name, "mevcut-durum-v2.png")                            # the first one stays
            self.assertTrue(out["pdf"].read_bytes().startswith(b"%PDF"))
            from core import dxf_read
            self.assertIn("SALON", dxf_read.report(dxf_read.load(out["dxf"]), long=True))
            self.assertTrue(out["proposal"].is_file())

    def test_no_model_is_said(self):
        with mock.patch("core.gemini.as_json", return_value=None), self.assertRaisesRegex(rp.NoPlan, "model"):
            rp.from_photos([b"x"])


@unittest.skipUnless(NODE, "node yok")
class Measure(unittest.TestCase):
    def js(self, *asks):
        r = subprocess.run([NODE, str(ROOT / "tests/js/measure_cli.js")], input=json.dumps(asks).encode(), capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))
        return json.loads(r.stdout)

    def test_pointing(self):
        down45 = {"position": {"x": 1, "y": 1.5, "z": 0}, "orientation": {"x": -0.3826834, "y": 0, "z": 0, "w": 0.9238795}}
        level = {"position": {"x": 0, "y": 1.5, "z": 0}, "orientation": {"x": 0, "y": 0, "z": 0, "w": 1}}
        up45 = {"position": {"x": 0, "y": 1.5, "z": 0}, "orientation": {"x": 0.3826834, "y": 0, "z": 0, "w": 0.9238795}}
        hit, none, high, plan = self.js(["floor", down45, 0], ["floor", level, 0], ["height", up45, {"x": 0, "y": 0, "z": -1.2}], ["plan", {"x": 2, "y": 0, "z": -3}])
        self.assertAlmostEqual(hit["x"], 1, 3)
        self.assertAlmostEqual(hit["z"], -1.5, 3)
        self.assertIsNone(none)
        self.assertAlmostEqual(high, 2.7, 3)
        self.assertEqual(plan, [2, 3])


class Jobs(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.top = Path(self.d.name)
        self.told = []
        for target, value in (("core.phone_jobs._path", lambda: self.top / "isler.json"), ("core.phone_jobs._jobs", None), ("core.phone_line.push", lambda w: self.told.append(w) or True)):
            p = mock.patch(target, value)
            p.start()
            self.addCleanup(p.stop)

    def wait(self, job):
        for _ in range(200):
            if phone_jobs.get(job["id"])["state"] in ("done", "failed") and self.told:
                return phone_jobs.get(job["id"])
            time.sleep(0.02)
        self.fail("bitmedi")

    def test_what_is_missing_is_said_before_it_begins(self):
        for kind, text, word in (("room", "", "göster"), ("design", "modern", "fotoğraf"), ("site", " ", "yaz"), ("uçak", "x", "bilmiyorum")):
            with self.assertRaisesRegex(phone_jobs.CannotDo, word):
                phone_jobs.start(kind, text)
        self.assertEqual(phone_jobs.listing(), [])

    def test_a_failure_reaches_the_phone_with_its_reason(self):
        with mock.patch("core.image_studio.make", return_value=(None, "Gemini hesaplarının sınırı dolu")):
            job = self.wait(phone_jobs.start("image", "ev"))
        self.assertEqual((job["state"], self.told[0]["job"]["note"]), ("failed", "Gemini hesaplarının sınırı dolu"))

    def test_nobody_on_the_line_gets_it_by_mail(self):
        with mock.patch("core.image_studio.make", return_value=(None, "olmadı")), mock.patch("core.phone_line.push", lambda w: self.told.append(w) and False), \
                mock.patch("core.sync_hub._queue_to") as mail, mock.patch("core.sync_hub.push_to") as bell:
            self.wait(phone_jobs.start("image", "ev", to="tel"))
            time.sleep(0.2)
        self.assertEqual((mail.call_args[0][0], mail.call_args[0][1]["kind"], bell.call_args[0][0]), ("tel", "job", "tel"))

    def test_a_site_is_made_in_kod_ajani_and_changed_there(self):
        from types import SimpleNamespace

        from actions import dev_agent
        from plugins import web_studio
        asked, last = [], {}

        def begin(folder, wish):
            asked.append((folder, wish))
            made = "yok" not in wish
            if made:
                (folder / "index.html").write_text("<p>kafe</p>", encoding="utf-8")
            last.update(session=f"s{len(asked)}", status="bitti" if made else "başarısız")
            ended = threading.Event()
            ended.set()
            return SimpleNamespace(id=last["session"], _ask=None, items=[{"kind": "assistant", "text": "Hazır." if made else "Model cevap vermedi."}]), ended
        shown = []
        with mock.patch("core.web_studio.ROOT", self.top / "siteler"), mock.patch.object(dev_agent, "_begin", begin), mock.patch.object(dev_agent, "busy", return_value=""), \
                mock.patch.object(dev_agent, "snapshot", lambda: dict(last)), mock.patch("core.sync_hub._show", lambda *a: shown.append(a)):
            first = self.wait(phone_jobs.start("site", "kafe sitesi"))
            self.told.clear()
            second = self.wait(phone_jobs.start("site", "başlık yeşil olsun", after=first["id"]))
            self.told.clear()
            third = self.wait(phone_jobs.start("site", "yok"))
            phone_jobs.show_here(second["id"])
            opened = []
            web_studio._open(SimpleNamespace(code_chat=lambda *a: opened.append(a)), Path(shown[0][1]))
        self.assertEqual((first["state"], first["note"], phone_jobs.public(first)["live"]), ("done", "Hazır.", True))
        self.assertEqual((asked[1], second["dir"]), ((asked[0][0], "başlık yeşil olsun"), first["dir"]))      # the same project goes on
        self.assertEqual((third["state"], third["note"]), ("failed", "Model cevap vermedi."))
        self.assertEqual((shown[0][0], opened[0][0], opened[0][1]["page"]), ("web", "open", "design"))

    def test_what_a_restart_cut_off_is_not_running(self):
        (self.top / "isler.json").write_text(json.dumps([{"id": "a", "kind": "game", "text": "x", "state": "running", "at": 1.0}]), encoding="utf-8")
        phone_jobs._jobs = None
        self.assertEqual(phone_jobs.listing()[0]["state"], "failed")

    def test_the_phone_never_sees_a_path(self):
        self.assertNotIn("C:/", json.dumps(phone_jobs.public({"id": "a", "kind": "room", "text": "", "state": "done", "at": 1.0, "dir": "C:/x", "files": ["C:/x/a.pdf"], "pics": ["C:/x/a.png"]})))


class Camera(unittest.TestCase):
    def test_only_while_the_phone_shows_something(self):
        import cv2
        import numpy as np
        self.addCleanup(phone_camera.stop)
        jpeg = cv2.imencode(".jpg", np.zeros((40, 60, 3), np.uint8))[1].tobytes()
        phone_camera.stop()
        phone_camera.feed(jpeg)
        self.assertFalse(phone_camera.latest())                                     # nobody asked for it
        phone_camera.start()
        phone_camera.feed(b"not a picture")
        self.assertFalse(phone_camera.latest())
        phone_camera.feed(jpeg)
        from actions.screen_processor import open_camera
        cam = open_camera()
        ok, frame = cam.read()
        self.assertTrue(ok and frame.shape == (40, 60, 3))
        phone_camera.stop()
        self.assertEqual((cam.isOpened(), cam.read()[0]), (False, False))


if __name__ == "__main__":
    unittest.main()
