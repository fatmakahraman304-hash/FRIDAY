"""FRIDAY's in-app self-audit and the realistic 3D model engine."""
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from core import holo_model, intent, system_audit as sa


class Audit(unittest.TestCase):
    def test_every_wish_has_a_check_and_valid_rows(self):
        titles = [t for t, _f in sa.WISHES]
        for words in ("150+ uygulama", "Her cihazda", "yalnız biri konuşur", "iPhone", "kod yazma",
                      "HY320", "Holo Masa", "Hugging Face", "Blender", "tasarımcı", "Görev mi"):
            self.assertTrue(any(words in t for t in titles), words)
        items = sa.plan(components=False, jobs=False)       # the real jobs are core/function_tests (own tests)
        # the row that runs this whole suite in a copy has its own tests (test_self_tests.py); started from here it would
        # outlive this test by a quarter of an hour
        with mock.patch.dict(os.environ, {"FRIDAY_SELF_TEST": "1"}):
            rows = sa.run(components=False, timeout=60, items=items)
        self.assertEqual(len(rows), len(items))
        for r in rows:
            self.assertIn(r["status"], (sa.OK, sa.WARN, sa.FAIL, sa.SKIP), r)
            self.assertIn(r["group"], sa.GROUPS)
            self.assertTrue(r["detail"])
        self.assertIn("SİSTEM DENETİMİ", sa.report(rows))

    def test_logic_checks_pass_on_this_code(self):
        for fn in (sa.wish_one_voice, sa.wish_intent, sa.wish_designer, sa.wish_phone, sa.code_compile, sa.code_tools):
            status, detail, _fix = fn()
            self.assertEqual(status, sa.OK, f"{fn.__name__}: {detail}")

    def test_a_question_never_starts_an_action(self):
        for said in ("Blender yüklü mü?", "projeksiyon bağlı mı?", "merdiveni nereye koydun?",
                     "bu kaç para?", "neden çalışmıyor?", "ne yapabiliyorsun?"):
            self.assertTrue(intent.guard("install_package", {}, said), said)
        for said in ("bir oda daha ekler misin?", "balkonu sil", "Blenderda iki katlı bir ev yap"):
            self.assertEqual(intent.guard("blender_studio", {"action": "build"}, said), "", said)

    def test_summary_scores(self):
        rows = [{"status": s} for s in ("ok", "ok", "warn", "fail", "skip")]
        s = sa.summary(rows)
        self.assertEqual((s["ok"], s["warn"], s["fail"], s["skip"]), (2, 1, 1, 1))
        self.assertEqual(s["score"], round(100 * 2.5 / 4))

    def test_audit_page_shows_rows(self):
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gui.audit_page import AuditPage
        page = AuditPage()
        self.assertFalse(page.running() or page.rows)       # opened, and nothing has begun by itself
        self.assertEqual(page.run_btn.text(), "Başlat")
        rows = [{"group": sa.G_WISH, "title": "A", "status": "fail", "detail": "bozuk", "fix": "düzelt", "seconds": .1},
                {"group": sa.G_CODE, "title": "B", "status": "ok", "detail": "iyi", "fix": "", "seconds": .1}]
        page._started = 0
        page._on_row(rows[0])
        page._on_done(rows)
        self.assertEqual(page.score, 50)
        self.assertIn("1 sorun", page.lead.text())
        self.assertIn("düzelt", str(page.rows[(sa.G_WISH, "A")]))
        self.assertEqual(page.run_btn.text(), "Yeniden başlat")
        page.deleteLater(); app.processEvents()


def _glb(v, f):
    v = np.asarray(v, np.float32); f = np.asarray(f, np.uint32)
    blob = v.tobytes() + f.tobytes()
    doc = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": len(blob)}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": v.nbytes},
                           {"buffer": 0, "byteOffset": v.nbytes, "byteLength": f.nbytes}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(v), "type": "VEC3"},
                         {"bufferView": 1, "componentType": 5125, "count": f.size, "type": "SCALAR"}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}]}
    j = json.dumps(doc).encode(); j += b" " * ((4 - len(j) % 4) % 4)
    return (b"glTF" + struct.pack("<II", 2, 28 + len(j) + len(blob)) + struct.pack("<II", len(j), 0x4E4F534A) + j
            + struct.pack("<II", len(blob), 0x004E4942) + blob)


class HoloModel(unittest.TestCase):
    def test_glb_round_trip_and_simplify_for_holo_desk(self):
        n = 160
        th, ph = np.meshgrid(np.linspace(0, np.pi, n), np.linspace(0, 2 * np.pi, n))
        v = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1).reshape(-1, 3)
        f = [[i * n + j, i * n + j + 1, i * n + j + n] for i in range(n - 1) for j in range(n - 1)]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "m.glb"; path.write_bytes(_glb(v, f))
            V, F = holo_model.load_glb(path)
            self.assertEqual(V.shape, (n * n, 3)); self.assertEqual(F.shape, (len(f), 3))
            sv, sf = holo_model.simplify(V, F)
            self.assertLessEqual(len(sf), holo_model.PREVIEW_FACES)
            from core.holo_desk import obj_text, parse_obj
            parse_obj(obj_text(sv, sf))          # the Holo Masa accepts the preview

    def test_token_found_under_an_older_name(self):
        tok = "hf_" + "a" * 34
        with mock.patch("memory.config_manager.get_plugin_setting", return_value=""), \
             mock.patch.object(holo_model, "_config", return_value={"plugin_config": {"x": {"huggingface_token": tok}}}):
            self.assertEqual(holo_model.token(), tok)

    def test_no_token_is_a_clear_failure(self):
        with mock.patch.object(holo_model, "token", return_value=""):
            with self.assertRaisesRegex(RuntimeError, "Hugging Face anahtarı"):
                holo_model.generate("x.png", log=lambda m: None)
            self.assertEqual(holo_model.check()[0], "fail")

    def test_spaces_are_tried_in_order_and_reasons_reported(self):
        calls = []
        def boom(space, tok):
            calls.append(space); raise RuntimeError("kuyruk dolu")
        with mock.patch.object(holo_model, "token", return_value="hf_x"), mock.patch.object(holo_model, "ask_owner", return_value=(True, "x")), \
             mock.patch.object(holo_model, "spaces", return_value=["a/one", "b/two"]), \
             mock.patch.object(holo_model, "_client", side_effect=boom):
            with self.assertRaisesRegex(RuntimeError, "a/one: kuyruk dolu.*b/two: kuyruk dolu"):
                holo_model.generate("x.png", log=lambda m: None)
        self.assertEqual(calls, ["a/one", "b/two"])


if __name__ == "__main__":
    unittest.main()
