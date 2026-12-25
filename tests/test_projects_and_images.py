"""Projects survive restarts (journal, staged builds, resume) and FRIDAY draws pictures."""
import base64
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class JournalTest(unittest.TestCase):
    def setUp(self):
        from memory import continuity
        self.c = continuity
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(continuity, "data_dir", return_value=Path(self.tmp.name))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_start_update_recover(self):
        pid = self.c.project_start("build", "site", "/x/site", "bana site yap")
        self.c.project_update(pid, stage=2, stages={"plan": {"stages": [{"title": "a"}, {"title": "b"}, {"title": "c"}]}})
        self.assertEqual(self.c.projects(unfinished_only=True)[0]["status"], "çalışıyor")
        self.c.recover_jobs()                               # FRIDAY restarted mid-job
        p = self.c.project(pid)
        self.assertEqual(p["status"], "yarıda kaldı")
        self.assertEqual(p["stage"], 2)
        self.assertIn("aşama 2/3", self.c.prompt_context())
        self.c.project_update(pid, status="bitti")
        self.assertEqual(self.c.projects(unfinished_only=True), [])
        self.assertNotIn("UNFINISHED", self.c.prompt_context())


    def test_old_pending_project_survives_many_completed_jobs(self):
        pid = self.c.project_start("build", "Eski iş", "/site", "devam")
        with self.c.connect() as db:
            db.executemany("INSERT INTO projects(title,status) VALUES(?,?)", [("yeni", "bitti")] * 210)
        self.assertEqual(self.c.projects(unfinished_only=True, limit=1)[0]["id"], pid)
        self.assertEqual(self.c.project(pid)["title"], "Eski iş")


class ImageStudioTest(unittest.TestCase):
    def test_falls_back_to_next_model_and_remembers_last(self):
        from core import image_studio
        png = base64.b64encode(b"\x89PNG fake").decode()
        calls = []

        def fake_call(model, key, parts, aspect):
            calls.append((model, parts))
            if model == image_studio.MODELS[0]:
                return None, "", "404 model not found"
            return base64.b64decode(png), "image/png", "işte"
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(image_studio, "out_dir", return_value=Path(d)), \
             mock.patch.object(image_studio, "_STATE", Path(d) / "state.json"), \
             mock.patch.object(image_studio, "_key", return_value="k"), \
             mock.patch.object(image_studio, "_call", side_effect=fake_call):
            path, info = image_studio.make("a red fox")
            self.assertTrue(path.is_file())
            self.assertEqual([c[0] for c in calls], list(image_studio.MODELS[:2]))
            self.assertEqual(image_studio.last_image(), path)
            calls.clear()
            path2, _ = image_studio.make("make it blue", edit_from=image_studio.last_image())
            self.assertIn("inlineData", calls[0][1][0])          # the old picture goes with the edit
            self.assertIn("make it blue", calls[0][1][1]["text"])
            self.assertNotEqual(path, path2)

    def test_refusal_is_not_retried(self):
        from core import image_studio
        calls = []
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(image_studio, "_STATE", Path(d) / "state.json"), \
             mock.patch.object(image_studio, "_key", return_value="k"), \
             mock.patch.object(image_studio, "_call", side_effect=lambda *a: calls.append(1) or (None, "", "blocked: SAFETY")):
            path, msg = image_studio.make("x")
        self.assertIsNone(path)
        self.assertEqual(len(calls), 1)
        self.assertIn("güvenlik", msg)

    def test_no_gemini_quota_uses_free_painter_and_rests_gemini(self):
        from core import image_studio
        gem, free = [], []
        no_quota = "429 You exceeded your current quota ... free_tier_requests, limit: 0"

        def fake_free(en, aspect, seed):
            free.append((en, aspect, seed))
            return b"\xff\xd8 fake jpeg" * 200, "image/jpeg", ""
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(image_studio, "out_dir", return_value=Path(d)), \
             mock.patch.object(image_studio, "_STATE", Path(d) / "state.json"), \
             mock.patch.object(image_studio, "_key", return_value="k"), \
             mock.patch.object(image_studio, "describe", side_effect=lambda p, base="": f"EN[{base}|{p}]"), \
             mock.patch.object(image_studio, "_call", side_effect=lambda *a: gem.append(a[0]) or (None, "", no_quota)), \
             mock.patch.object(image_studio, "_free_call", side_effect=fake_free):
            path, _ = image_studio.make("kırmızı bir tilki", aspect="16:9")
            self.assertTrue(path.is_file())
            self.assertEqual(gem, list(image_studio.MODELS))
            self.assertTrue(image_studio.gemini_resting())
            self.assertEqual(free[0][:2], ("EN[|kırmızı bir tilki]", "16:9"))
            # resting: Gemini is not asked again; the edit keeps the seed and builds on the old description
            gem.clear()
            path2, _ = image_studio.make("mavi yap", edit_from=path)
            self.assertEqual(gem, [])
            self.assertEqual(free[1][0], "EN[EN[|kırmızı bir tilki]|mavi yap]")
            self.assertEqual(free[1][2], free[0][2])
            self.assertNotEqual(path, path2)

    def test_free_painter_failure_is_explained(self):
        from core import image_studio
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(image_studio, "_STATE", Path(d) / "state.json"), \
             mock.patch.object(image_studio, "_key", return_value=""), \
             mock.patch.object(image_studio, "_free_call", return_value=(None, "", "503 busy")):
            path, msg = image_studio.make("a cat")
        self.assertIsNone(path)
        self.assertIn("503", msg)

    def test_size_follows_aspect(self):
        from core import image_studio
        self.assertEqual(image_studio._size("1:1"), (1024, 1024))
        self.assertEqual(image_studio._size("16:9"), (1024, 576))
        self.assertEqual(image_studio._size("9:16"), (576, 1024))
        self.assertEqual(image_studio._size("nonsense"), (1024, 1024))

    def test_plugin_edit_without_picture(self):
        from plugins import generate_image
        with mock.patch("core.image_studio.last_image", return_value=None):
            self.assertIn("resim yok", generate_image.run({"prompt": "mavi yap", "mode": "edit"}))


if __name__ == "__main__":
    unittest.main()
