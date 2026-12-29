"""What is said later is done to the same Blender project: no second file, no second window, and nothing the user did by hand is lost."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from plugins import _arch_campus as campus, _arch_templates as ready, _blender_brain as brain, _blender_live as live, _blender_same as same, architect, blender_studio as studio
from tests.test_blender_live import HARNESS, ROOT

BLENDER = shutil.which("blender")
HAND = """import bpy
s = bpy.context.scene
sofa = next(o for o in s.objects if o.name.startswith("Kanepe Salon"))
sofa.location.x += 0.5
for o in [o for o in s.objects if o.name.startswith("TV ünitesi Salon")]:
    bpy.data.objects.remove(o, do_unlink=True)
bpy.data.objects.new("Benim heykelim", None)
s.collection.objects.link(bpy.data.objects["Benim heykelim"])
"""


class Words(unittest.TestCase):
    def test_what_is_picked_and_what_is_the_building(self):
        for text, want in (("bunu kırmızı yap", True), ("seçtiğimi sil", True), ("şunun rengini değiştir", True), ("salonu büyüt", False), ("bu binaya pergola ekle", False)):
            self.assertEqual(studio._means_selected(text), want, text)


    def test_a_later_wish_is_not_a_new_project(self):
        for text, want in (("bu binaya pergola ekle", True), ("çatısını değiştir, onu kırma yap", True), ("aynı projede bir havuz yap", True), ("yeni bir ev yap", False), ("3 katlı villa yap", False),
                           ("bu binanın yanına değil, sıfırdan yap", False), ("ahşap masa modelle", False)):
            self.assertEqual(studio._of_this_one(text), want, text)


@unittest.skipUnless(BLENDER, "Blender binary required")
class SameProject(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "Blender"
        self.root.mkdir()
        self.stop = Path(self.tmp.name) / "stop"
        self.proc = None
        for p in (patch.object(studio, "ROOT", self.root), patch.object(studio, "ensure_live"), patch.object(brain, "look", return_value={}), patch.object(live, "token", return_value="t"),
                  patch.object(live, "LAST", Path(self.tmp.name) / "last.json"), patch.object(architect, "ROOT", Path(self.tmp.name) / "Mimari"),
                  patch.dict(os.environ, {"FRIDAY_BLENDER_EXE": BLENDER}), patch("plugins._blender_knowledge.ensure")):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.close)
        self.source = self.root / "proje-a" / "scene.blend"
        self.source.parent.mkdir()
        self.plan = ready.fallback_plan("iki katlı 4+1 modern villa 16x11")
        studio.building_project(BLENDER, self.source.parent, "villa", plan=self.plan)
        (self.root / "latest.txt").write_text("proje-a", encoding="utf8")

    def close(self):
        if self.proc is not None:
            self.stop.write_text("x")
            try:
                self.proc.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.communicate()

    def window(self):
        harness = Path(self.tmp.name) / "harness.py"
        harness.write_text(HARNESS.replace('.replace("__FRIDAY_DIR__", root)', f'.replace("__FRIDAY_DIR__", root).replace("__FRIDAY_WORK__", {str(self.root)!r})'), encoding="utf8")
        self.proc = subprocess.Popen([BLENDER, "-b", "--factory-startup", "--python", str(harness), "--", str(ROOT), "t", str(self.stop)], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        for _ in range(240):
            if live.available():
                break
            time.sleep(0.5)
        live.open_file(str(self.source))

    def names(self, path):
        with tempfile.TemporaryDirectory() as tmp:
            return set(studio.invoke(BLENDER, path, Path(tmp), "inspect")["names"])

    def by_hand(self):
        work = self.root / "el"
        work.mkdir()
        studio.run_script(BLENDER, self.source, work, HAND)
        shutil.copyfile(work / "scene.blend", self.source)
        shutil.rmtree(work)

    def test_a_change_goes_into_the_same_file(self):
        self.by_hand()
        folders = {p.name for p in self.root.iterdir()}
        out = studio.process("edit", "pergola ekle", None, binary=BLENDER)
        self.assertIn("Aynı projenin üstünde", out)
        self.assertEqual({p.name for p in self.root.iterdir()}, folders)                       # no new project beside it
        self.assertEqual((self.root / "latest.txt").read_text(encoding="utf8"), "proje-a")
        names = self.names(self.source)
        self.assertIn("Benim heykelim", names)
        self.assertTrue(any(n.startswith("Pergola") for n in names))
        self.assertFalse(any(n.startswith("TV ünitesi Salon") for n in names))                   # thrown out by the user: it does not come back
        self.assertFalse([n for n in names if "FRIDAY eski" in n])
        self.assertIn("pergola", json.loads((self.source.parent / "plan.json").read_text(encoding="utf8")))
        from core import undo
        undo.undo_last()
        self.assertFalse(any(n.startswith("Pergola") for n in self.names(self.source)))
        self.assertIn("Benim heykelim", self.names(self.source))
        self.assertNotIn("pergola", json.loads((self.source.parent / "plan.json").read_text(encoding="utf8")))

    def test_a_scene_from_before_the_marks(self):
        work = self.root / "eski"
        work.mkdir()
        studio.run_script(BLENDER, self.source, work, HAND + "\ndel s['friday_built']\nfor o in s.objects:\n    for k in ('friday_sig', 'friday_name'):\n        if k in o: del o[k]\n")
        shutil.copyfile(work / "scene.blend", self.source)
        shutil.rmtree(work)
        studio.process("edit", "pergola ekle", None, binary=BLENDER)
        names = self.names(self.source)
        self.assertIn("Benim heykelim", names)
        self.assertTrue(any(n.startswith("Pergola") for n in names))
        self.assertFalse(any(n.startswith("TV ünitesi Salon") for n in names))

    def test_in_the_open_window(self):
        self.window()
        live.run(HAND, "elle")
        def only_hidden(cmd, *a, **k):
            self.assertTrue({"-b", "--background"} & set(map(str, cmd)), "a second Blender window")
            return POPEN(cmd, *a, **k)
        with patch.object(subprocess, "Popen", side_effect=only_hidden):
            out = studio.process("edit", "pergola ekle", None, binary=BLENDER, result="open")
        self.assertIn("Açık Blender penceresinde", out)
        st = live.state()
        self.assertTrue(same.same(st["file"], self.source))
        names = {o["name"] for o in st["objects"]} | self.names(self.source)
        self.assertIn("Benim heykelim", names)
        self.assertTrue(any(n.startswith("Pergola") for n in names))
        self.assertFalse(any(n.startswith("TV ünitesi Salon") for n in names))

    def test_the_architect_s_change_goes_to_the_same_scene(self):
        folder, plan, _files = architect.new_project("", self.plan)
        architect.build_in_blender(plan, None, folder)
        scene = architect.blender_scene(folder)
        n = len(list(self.root.iterdir()))
        with patch.object(architect, "_background", lambda _p, _t, work: work()):
            out = architect.run({"action": "edit", "request": "pergola ekle", "project": folder.name})
        self.assertIn("aynı sahnede güncellendi", out)
        self.assertEqual(architect.blender_scene(folder), scene)
        self.assertEqual(len(list(self.root.iterdir())), n)
        self.assertTrue(any(x.startswith("Pergola") for x in self.names(scene)))
        studio.process("edit", "bacayı ekle", str(scene), binary=BLENDER)                       # and the other way round
        self.assertIn("chimney", json.loads((folder / "plan.json").read_text(encoding="utf-8")))


@unittest.skipUnless(BLENDER, "Blender binary required")
class Site(SameProject):
    """Several blocks: one more goes into the same scene, and a block moved by hand stays where it was put."""
    test_a_change_goes_into_the_same_file = test_a_scene_from_before_the_marks = test_in_the_open_window = test_the_architect_s_change_goes_to_the_same_scene = None

    def setUp(self):
        with patch.object(ready, "fallback_plan", lambda _t: campus.arrange({**WAS(_t), "furniture": False}, {"n": 2})):
            super().setUp()

    def test_one_more_block(self):
        ask = """import bpy, json
s = bpy.context.scene
at = {o["friday_block"]: [round(v, 2) for v in o.matrix_world.translation] for o in s.objects if o.get("friday_block")}
kids = {k: sum(o.parent is not None and o.parent.get("friday_block") == k for o in s.objects) for k in at}
shared = len({o.data for o in s.objects if o.type == "MESH" and " Blok · Döşeme 1" in o.name})
print("FRIDAY_SEEN=" + json.dumps([at, kids, shared]))
raise RuntimeError("SEEN " + json.dumps([at, kids, shared]))
"""

        def look():
            with tempfile.TemporaryDirectory(dir=self.root) as tmp, self.assertRaises(ValueError) as seen:
                studio.run_script(BLENDER, self.source, Path(tmp), ask)
            return json.JSONDecoder().raw_decode(str(seen.exception).split("SEEN ", 1)[1])[0]
        at, kids, shared = look()
        self.assertEqual((set(at), kids["A"], shared), ({"A", "B"}, kids["B"], 1))
        work = self.root / "el"
        work.mkdir()
        studio.run_script(BLENDER, self.source, work, "import bpy\nbpy.data.objects['A Blok'].location = (-90, 7, 0)\n")
        shutil.copyfile(work / "scene.blend", self.source)
        shutil.rmtree(work)
        studio.process("edit", "bir blok daha ekle", None, binary=BLENDER)
        at, kids, _shared = look()
        self.assertEqual(set(at), {"A", "B", "C"})
        self.assertEqual(at["A"][:2], [-90, 7])
        self.assertEqual(len(set(kids.values())), 1)


POPEN, WAS = subprocess.Popen, ready.fallback_plan

if __name__ == "__main__":
    unittest.main()
