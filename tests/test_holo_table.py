"""The full Holo Masa: blueprints stay inside their limits, wishes find the right model, files are taken in safely, spoken orders are honest."""
import io
import json
import os
import struct
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import holo_blueprint, holo_engine as he, holo_glb, holo_ready
from core.holo_desk import BRINGS, STAGE
from plugins import holo_desk as command


def glb(doc, binary=b""):
    head = json.dumps(doc).encode()
    head += b" " * (-len(head) % 4)
    body = struct.pack("<II", len(head), holo_glb.JSON) + head + (struct.pack("<II", len(binary), holo_glb.BIN) + binary if binary else b"")
    return b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body


def triangle(**more):
    return {"asset": {"version": "2.0"}, "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}], "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
            "bufferViews": [{"buffer": 0, "byteLength": 36}], "buffers": [{"byteLength": 36}], **more}


class Blueprints(unittest.TestCase):
    def test_every_ready_model_is_whole(self):
        for key in holo_ready.READY:
            plan = holo_ready.plan(key)
            self.assertEqual(plan["dropped"], 0, key)
            self.assertGreaterEqual(len(plan["parts"]), 7, key)
            self.assertTrue(all(p["info"] for p in plan["parts"]), key)
            self.assertEqual(len({p["name"] for p in plan["parts"]}), len(plan["parts"]), key)

    def test_ready_models_only_by_their_own_name(self):
        self.assertEqual(holo_ready.match("Jet motoru"), "jet")
        self.assertEqual(holo_ready.match("GÜNEŞ SİSTEMİ"), "gunes")
        for other in ("motor", "motosiklet", "kol saati", "saat", "villa planı", ""):
            self.assertEqual(holo_ready.match(other), "", other)

    def test_what_a_model_writes_is_held_to_its_limits(self):
        plan = holo_blueprint.check({"title": "<b>Ev</b>", "size_m": True, "materials": {"x": {"color": "url(http://a)"}, "y": {"color": "#112233", "metal": 9}}, "parts": [
            {"name": "Duvar", "shapes": [{"type": "box", "size": [1, -2, 3], "mat": "y", "repeat": {"n": 99999, "step": [1, 0, 0]}}, {"type": "box", "size": [1, float("nan"), 1]}, {"type": "script", "code": "alert(1)"}, {"type": "sphere"}, "çöp"]},
            {"name": "Boş", "shapes": []}, 7, {"name": "Yay", "spin": {"axis": "q", "speed": 1e9}, "shapes": [{"type": "coil", "r": 1, "wire": .1, "h": 2, "turns": 1e9}]}]})
        wall, coil = plan["parts"]
        self.assertEqual((wall["shapes"][0]["size"], wall["shapes"][0]["repeat"]["n"], len(wall["shapes"])), ([1, 2, 3], holo_blueprint.MOST_COPIES, 1))
        self.assertEqual((coil["shapes"][0]["turns"], coil["spin"]["axis"], coil["spin"]["speed"]), (60, "y", 20))
        self.assertEqual((list(plan["materials"]), plan["materials"]["y"]["metal"], plan["size_m"], plan["dropped"]), (["y"], 1, 0, 4))
        self.assertNotIn("<", plan["title"])
        for bad in (None, [], {}, {"parts": []}, {"parts": [{"shapes": [{"type": "box"}]}]}):
            with self.assertRaises(ValueError):
                holo_blueprint.check(bad)

    def test_compose_asks_once_more_and_then_says_no(self):
        good = {"title": "Masa", "parts": [{"name": n, "shapes": [{"type": "box", "size": [1, 1, 1]}]} for n in "abc"]}
        with patch("core.gemini.as_json", side_effect=[None, good]) as ask:
            self.assertEqual(len(holo_blueprint.compose("masa", lambda *_: None)["parts"]), 3)
            self.assertEqual(ask.call_count, 2)
        with patch("core.gemini.as_json", return_value=None), self.assertRaises(ValueError):
            holo_blueprint.compose("masa", lambda *_: None)


class Changes(unittest.TestCase):
    def setUp(self):
        self.plan = holo_ready.plan("motor")

    def test_only_what_was_said_changes(self):
        new, names = holo_blueprint.patched(self.plan, {"paint": [{"part": "ÜST KAPAK", "mat": "gold"}], "remove": ["Bujiler"], "parts": [{"name": "Turbo", "shapes": [{"type": "sphere", "r": 1}]}, {"name": "Volan", "info": "Ağır."}]})
        self.assertEqual(sorted(names), ["Turbo", "Volan", "Üst kapak"])
        old, now = ({p["name"]: p for p in x["parts"]} for x in (self.plan, new))
        self.assertNotIn("Bujiler", now)
        self.assertEqual((now["Volan"]["shapes"], now["Volan"]["spin"], now["Volan"]["info"]), (old["Volan"]["shapes"], old["Volan"]["spin"], "Ağır."))
        for n in set(old) - {"Bujiler", "Volan", "Üst kapak"}:
            self.assertEqual(now[n], old[n])
        self.assertEqual(new["turn"], self.plan["turn"])

    def test_a_change_that_changed_nothing_is_not_told_as_done(self):
        for raw in (None, [], {}, {"parts": "x"}, {"paint": [{"part": "Yok", "mat": "gold"}]}, {"remove": ["Yok"]}):
            with self.assertRaises(ValueError):
                holo_blueprint.patched(self.plan, raw if raw != {"parts": "x"} else {"parts": ["x"]})
        with patch("core.gemini.as_json", return_value={}) as ask, self.assertRaises(ValueError):
            holo_blueprint.change(self.plan, "büyüt", log=lambda *_: None)
        self.assertEqual(ask.call_count, 2)

    def test_the_second_look_never_ruins_a_drawing(self):
        for raw in (None, {"parts": []}, {"remove": [p["name"] for p in self.plan["parts"][:12]]}, {"parts": [{"name": "Volan", "shapes": [{"type": "?"}]}], "remove": "x"}):
            with patch("core.gemini.as_json", return_value=raw):
                got = holo_blueprint.improve(self.plan, "motor", None)
                self.assertTrue(got is None or len(got["parts"]) >= len(self.plan["parts"]) * .8, raw)


class ByHand(unittest.TestCase):
    def test_cuts_are_held_to_their_limits(self):
        box = {"type": "box", "size": [1, 1, 1]}
        p = holo_blueprint.check({"parts": [{"name": "Duvar", "shapes": [box], "cut": [{**box, "repeat": {"n": 20, "step": [1, 0, 0]}}, {**box, "repeat": {"n": 9, "step": [1, 0, 0]}}, {"type": "coil", "r": 1, "wire": .1, "h": 1, "turns": 3}, "x"], "fix": {"scale": [0, 900, -2]}}]})
        self.assertEqual((len(p["parts"][0]["cut"]), p["dropped"], p["parts"][0]["fix"]["scale"]), (1, 3, [.05, 20, 2]))
        self.assertNotIn("cut", holo_blueprint.check({"parts": [{"shapes": [box], "cut": "x"}]})["parts"][0])

    def test_only_the_part_that_was_set_changes(self):
        plan = holo_ready.plan("villa")
        new = holo_blueprint.adjusted(plan, "Çatı", mat="wood", shift=[0, 1, 0])
        for a, b in zip(plan["parts"], new["parts"]):
            (self.assertNotEqual if a["name"] == "Çatı" else self.assertEqual)(a, b)
        again = holo_blueprint.adjusted(new, "Çatı", shift=[0, 1, 0])
        self.assertEqual(next(p for p in again["parts"] if p["name"] == "Çatı")["fix"]["shift"], [0, 2, 0])
        for wrong in ({"part": "Yok"}, {"part": "Çatı"}, {"part": "Çatı", "color": "red"}, {"part": "Çatı", "mat": "hava"}):
            with self.assertRaises(ValueError):
                holo_blueprint.adjusted(plan, **wrong)

    def test_a_colour_keeps_what_the_material_is(self):
        new = holo_blueprint.adjusted(holo_ready.plan("jet"), "Fan", color="#00FF00")
        mat = new["materials"]["renk Fan"]
        self.assertEqual((mat["base"], mat["color"]), ("titanium", "#00ff00"))
        self.assertEqual(holo_blueprint.adjusted(new, "Fan", color="#0000ff")["materials"]["renk Fan"]["base"], "titanium")

    def test_make_needs_words_or_a_picture(self):
        player = Mock()
        player.holo_desk_command.return_value = {"status": "started"}
        self.assertIn("[failed]", command.run({"mode": "make"}, player))
        self.assertIn("[started]", command.run({"mode": "make", "picture": True}, player))
        self.assertIn("[started]", command.run({"mode": "make", "path": "a.png"}, player))


def _box(at, size):
    """A closed box of twelve triangles, corners shared by nobody."""
    import numpy as np
    c = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]) * size + at
    q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return np.array([[c[a], c[b], c[d]] for (a, b, e, d) in q for (a, b, d) in ((a, b, e), (a, e, d))])


class RealParts(unittest.TestCase):
    """A model of one skin is divided by what a Space found, however that Space turned, scaled or rebuilt it."""
    def setUp(self):
        import numpy as np
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.np = Path(tmp.name), np
        self.parts = [_box((0, 0, 0), (4, 1, 2)), _box((0, 1.1, 0), (1, 1.2, 1)), _box((2.6, .2, .4), (1.2, .4, .4))]
        tris = np.concatenate(self.parts)
        pos, uv = tris.reshape(-1, 3).astype("<f4"), np.random.default_rng(1).random((len(tris) * 3, 2)).astype("<f4")
        self.uv = uv
        idx, pic = np.arange(len(pos), dtype="<u2"), b"\x89PNG-picture"
        blobs = [pos.tobytes(), uv.tobytes(), idx.tobytes(), pic]
        views, at = [], 0
        for b in blobs:
            views.append({"buffer": 0, "byteOffset": at, "byteLength": len(b)})
            at += len(b) + -len(b) % 4
        self.model = self.tmp / "tek.glb"
        self.model.write_bytes(glb({"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "scale": [2, 2, 2], "translation": [5, 0, 0]}], "materials": [{"name": "Boya", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
                                    "textures": [{"source": 0}], "images": [{"bufferView": 3, "mimeType": "image/png"}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}]}],
                                    "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3"}, {"bufferView": 1, "componentType": 5126, "count": len(uv), "type": "VEC2"}, {"bufferView": 2, "componentType": 5123, "count": len(idx), "type": "SCALAR"}],
                                    "bufferViews": views, "buffers": [{"byteLength": at}]}, b"".join(b + b"\0" * (-len(b) % 4) for b in blobs)))

    def answer(self, colours=True, turn=True, parts=None):
        """What a Space gives back: other triangles, another size, lying on its side, the parts only told by colour."""
        np, out = self.np, []
        for t in parts or self.parts:
            for _ in range(2):                                          # every triangle in four
                a, b, c = t[:, 0], t[:, 1], t[:, 2]
                ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
                t = np.concatenate([np.stack(x, 1) for x in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
            out.append(t * .17 @ np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]).T if turn else t)
        path = self.tmp / "cevap.glb"
        if colours:
            pos = np.concatenate(out).reshape(-1, 3).astype("<f4")
            col = np.concatenate([np.tile(np.array([[40 + 60 * i, 200 - 50 * i, 9, 255]], np.uint8), (t.size // 3, 1)) for i, t in enumerate(out)])
            path.write_bytes(glb({"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "COLOR_0": 1}}]}],
                                  "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3"}, {"bufferView": 1, "componentType": 5121, "normalized": True, "count": len(pos), "type": "VEC4"}],
                                  "bufferViews": [{"buffer": 0, "byteLength": pos.nbytes}, {"buffer": 0, "byteOffset": pos.nbytes, "byteLength": col.nbytes}], "buffers": [{"byteLength": pos.nbytes + col.nbytes}]}, pos.tobytes() + col.tobytes()))
        else:
            blob, doc = b"", {"asset": {"version": "2.0"}, "scenes": [{"nodes": list(range(len(out)))}], "nodes": [], "meshes": [], "accessors": [], "bufferViews": []}
            for i, t in enumerate(out):
                raw = t.reshape(-1, 3).astype("<f4").tobytes()
                doc["nodes"].append({"mesh": i})
                doc["meshes"].append({"primitives": [{"attributes": {"POSITION": i}}]})
                doc["accessors"].append({"bufferView": i, "componentType": 5126, "count": t.size // 3, "type": "VEC3"})
                doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw)})
                blob += raw
            path.write_bytes(glb({**doc, "buffers": [{"byteLength": len(blob)}]}, blob))
        return path

    def space(self, path, asked):
        """A Space as gradio_client shows it."""
        ends = {"/run_seg": ["glb_in", "map_mode", "img_in"], "/run_refine_segmentation": [], "/segment": ["mesh_path"], "/run_partcrafter": ["image_path", "num_parts"]}

        class Client:
            def view_api(self, **_k):
                return {"named_endpoints": {k: {"parameters": [{"parameter_name": n, "parameter_has_default": False} for n in v]} for k, v in ends.items()}}

            def predict(self, api_name, **args):
                asked.append((api_name, args))
                return {"path": str(path)}
        return Client()

    def find(self, path, allowed=False):
        from core import holo_model, holo_parts
        asked, spaces = [], []

        def client(space, _key):
            spaces.append(space)
            if space.startswith("fenghora") and path is None:
                raise RuntimeError("You have exceeded your GPU quota")
            return self.space(path or self.answer(), asked)
        fake = type("gradio_client", (), {"handle_file": staticmethod(lambda p: p)})
        with patch.dict("sys.modules", {"gradio_client": fake}), patch.object(holo_model, "token", lambda: "hf_x"), patch.object(holo_model, "ask_owner", lambda *_: (True, "x")), patch.object(holo_model, "_client", client), patch.object(holo_model, "tencent_allowed", lambda: allowed):
            try:
                return holo_parts.find(self.model, self.tmp / "out.glb", lambda *_: None, ask=True), spaces, asked
            except RuntimeError as exc:
                return str(exc), spaces, asked

    def test_the_users_own_surface_is_divided(self):
        for colours in (True, False):
            for turn in (True, False):
                (out, count, who), _spaces, _asked = self.find(self.answer(colours, turn))
                self.assertEqual((count, who), (3, "SegviGen"))
                from core import holo_parts
                doc, binary = holo_glb._chunks(out.read_bytes())
                pieces = holo_parts._pieces(doc, binary)
                self.assertEqual([len(p["faces"]) for p in pieces], [12, 12, 12])
                whole = sorted(tuple(p["points"][p["faces"]].mean((0, 1)).round(2)) for p in pieces)
                self.assertEqual(whole, sorted(tuple((t.mean((0, 1)) * 2 + (5, 0, 0)).round(2)) for t in self.parts))
                self.assertEqual((doc["materials"][0]["name"], len(doc["images"]), {p["prim"]["material"] for p in pieces}), ("Boya", 1, {0}))
                uv = self.np.concatenate([holo_parts._numbers(doc, binary, p["prim"]["attributes"]["TEXCOORD_0"]) for p in pieces])
                self.assertEqual({tuple(x) for x in uv.tolist()}, {tuple(x) for x in self.uv.tolist()})
                view = doc["bufferViews"][doc["images"][0]["bufferView"]]
                self.assertEqual(binary[view["byteOffset"]:view["byteOffset"] + view["byteLength"]], b"\x89PNG-picture")

    def test_it_is_divided_here_without_asking_anyone(self):
        from core import holo_model, holo_parts
        with patch.object(holo_model, "_client", side_effect=AssertionError("asked")), patch.object(holo_model, "token", side_effect=AssertionError("key")):
            out, count, who = holo_parts.find(self.model, self.tmp / "own.glb", lambda *_: None)
            self.assertEqual((count, who), (3, "FRIDAY"))
            self.assertEqual(holo_parts.find(self.model, self.tmp / "two.glb", lambda *_: None, 2)[1], 2)
        doc, binary = holo_glb._chunks(out.read_bytes())
        self.assertEqual([len(p["faces"]) for p in holo_parts._pieces(doc, binary)], [12, 12, 12])

    def test_another_thing_is_not_taken_for_ours(self):
        said, _s, _a = self.find(self.answer(parts=[_box((0, y, 0), (.2, 1, .2)) for y in (0, 9, 18)]))
        self.assertIn("benzemiyor", said)
        self.assertFalse((self.tmp / "out.glb").exists())

    def test_tencent_only_when_the_user_accepted(self):
        said, spaces, _a = self.find(None)
        self.assertEqual(spaces, ["fenghora/SegviGen"])
        self.assertIn("yarın yenilenir", said)
        got, spaces, _a = self.find(None, allowed=True)
        self.assertEqual((got[2], spaces), ("Hunyuan3D-Part", ["fenghora/SegviGen", "tencent/Hunyuan3D-Part"]))
        from core import holo_model
        with patch.object(holo_model, "tencent_allowed", lambda: False):
            self.assertFalse([s for s in holo_model.spaces() if s.startswith("tencent/")])

    def test_a_picture_becomes_a_model_in_parts(self):
        from core import holo_model, holo_parts
        asked, answer = [], self.answer()
        fake = type("gradio_client", (), {"handle_file": staticmethod(lambda p: p)})
        with patch.dict("sys.modules", {"gradio_client": fake}), patch.object(holo_model, "token", lambda: "hf_x"), patch.object(holo_model, "ask_owner", lambda *_: (True, "x")), patch.object(holo_model, "_client", lambda *_: self.space(answer, asked)):
            out, count, _who = holo_parts.craft("a.png", self.tmp / "p.glb", 99, lambda *_: None)
        self.assertEqual((count, asked[0][1]["num_parts"]), (3, 16))
        doc, _b = holo_glb._chunks(out.read_bytes())
        self.assertEqual({n["extras"]["part"] for n in doc["nodes"]}, {1, 2, 3})
        self.assertNotIn("COLOR_0", doc["meshes"][0]["primitives"][0]["attributes"])

    def test_a_changed_space_says_so(self):
        from core import holo_parts
        client = Mock()
        client.view_api.return_value = {"named_endpoints": {"/segment": {"parameters": [{"parameter_name": "yeni", "label": "Yeni"}]}}}
        for api, word in (("/yok", "adımı yok"), ("/segment", "Yeni")):
            with self.assertRaisesRegex(RuntimeError, word):
                holo_parts._call(client, api, mesh_path="x")
        client.predict.assert_not_called()

    def test_names_are_not_invented(self):
        from core import holo_parts
        with patch("core.gemini.as_json", return_value={"parts": [{"n": 1, "name": "Gövde", "info": "Taşır.", "mat": "steel"}, {"n": 1, "name": "Yine"}, {"n": 9, "name": "Yok"}, {"n": "x"}, {"n": 2, "name": ""}, 5]}):
            self.assertEqual(holo_parts.names("Araba", None, 3), [{"n": 1, "name": "Gövde", "info": "Taşır."}])
            self.assertEqual(holo_parts.names("Araba", None, 3, True)[0]["mat"], "steel")
        with patch("core.gemini.as_json", return_value=None):
            self.assertEqual(holo_parts.names("Araba", None, 3), [])


class Engines(unittest.TestCase):
    def client(self, ends, asked, answer):
        return Mock(view_api=lambda **_k: {"named_endpoints": {k: {"parameters": [{"parameter_name": n} for n in v]} for k, v in ends.items()}}, predict=lambda api_name, **k: asked.append((api_name, k)) or answer.get(api_name))

    def test_a_space_is_asked_by_the_steps_it_has(self):
        from core import holo_engines as hs
        cases = (({"/image_to_glb": ["image", "resolution"]}, ["/image_to_glb"]),
                 ({"/start_session": [], "/preprocess_image": ["input"], "/generate_glb": ["image", "seed", "resolution"]}, ["/start_session", "/preprocess_image", "/generate_glb"]),
                 ({"/preprocess": ["image"], "/generate_3d": ["image", "seed", "resolution"], "/extract_glb_api": ["state_path", "decimation_target", "texture_size"]}, ["/preprocess", "/generate_3d", "/extract_glb_api"]),
                 ({"/image_to_3d": ["multiimages", "seed", "resolution"], "/extract_glb": ["decimation_target", "texture_size"]}, ["/image_to_3d", "/extract_glb"]))
        with patch.dict("sys.modules", {"gradio_client": Mock(handle_file=lambda p: p)}):
            for ends, steps in cases:
                asked = []
                hs.recipe(self.client(ends, asked, {"/generate_3d": {"state_path": "/tmp/x"}}))(["a.png", "b.png"], lambda *_: None, "normal")
                self.assertEqual([a for a, _k in asked], steps)
            self.assertEqual(len(asked[0][1]["multiimages"]), 2)
            for ends in ({"/image_to_3d": ["image", "multiimages"], "/extract_glb": []}, {"/generate": ["image"]}, {}):      # the first TRELLIS, TripoSR, nothing known
                self.assertIsNone(hs.recipe(self.client(ends, [], {})))

    def test_order_choice_and_permission(self):
        from core import holo_engines as hs, holo_model as hm
        for allowed, liked, first in ((False, "", "Upsampler/trellis-2"), (False, "triposr", "stabilityai/TripoSR"), (False, "hunyuan", "Upsampler/trellis-2"), (True, "hunyuan", "tencent/Hunyuan3D-2")):
            with patch.object(hs, "_saved", lambda n, v=liked: v if n == "engine" else ""), patch.object(hm, "tencent_allowed", lambda v=allowed: v):
                got = hm.spaces()
                self.assertEqual((got[0], len(got)), (first, len(set(got))))
                self.assertNotIn("TencentARC/Pixal3D", got)
                self.assertEqual(hm.spaces("pixal3d"), ["TencentARC/Pixal3D"])
        self.assertTrue(all(hs.page(e["id"]).startswith("https://") for g in hs.sheet()["groups"] for e in g["list"] if e["id"] != "friday"))
        self.assertEqual(hs.page("https://kotu.example"), "")

    def test_no_time_is_wasted_when_the_day_is_used_up(self):
        from core import holo_model as hm
        asked = []

        def client(space, _t):
            asked.append(space)
            raise RuntimeError("You have exceeded your GPU quota (45s requested vs. 40s left)")
        with patch.object(hm, "_key", lambda: "hf_x"), patch.object(hm, "_client", client), patch.object(hm, "tencent_allowed", lambda: False), patch("core.holo_engines._saved", lambda _n: ""):
            with self.assertRaisesRegex(RuntimeError, "yarın"):
                hm.build(["a.png"], lambda *_: None)
        self.assertEqual(asked, ["Upsampler/trellis-2", "trellis-community/TRELLIS", "JeffreyXiang/TRELLIS", "stabilityai/TripoSR"])

    def test_the_same_picture_goes_to_an_engine_that_has_not_seen_it(self):
        from core import holo_engine as he, holo_engines as hs, holo_model as hm
        with tempfile.TemporaryDirectory() as tmp:
            tmp, used = Path(tmp), []
            (tmp / "x.png").write_bytes(b"p")

            def build(images, _log, engine="", _q=""):
                used.append(engine or "trellis2")
                out = tmp / f"uzak{len(used)}.obj"
                out.write_text("v 0 0 0", encoding="utf-8")
                return out, hs.known(used[-1])["space"]
            with patch.object(he, "folder", lambda: tmp), patch.object(hm, "build", build), patch.object(hm, "tencent_allowed", lambda: False):
                key = he.photos([tmp / "x.png"], "Sandalye")["key"]
                for _ in range(3):
                    key = he.again(key)["key"]
                self.assertEqual(used, ["trellis2", "trellis", "triposr", "pixal3d"])
                with self.assertRaises(he.Nothing):
                    he.again(key)
                self.assertTrue(he.from_shelf(key)["src"])
                with self.assertRaises(he.Nothing):
                    he.again("yok")


class Guide(unittest.TestCase):
    OUT = {"result": "R", "way": "W", "materials": [{"name": "Vida M3", "qty": "8"}, {"name": "vida m3"}, "x"], "tools": [{"name": "Tornavida"}], "stages": [{"title": "Bir", "parts": ["gövde", "Yok"]}, {"title": "İki"}, {"goal": "adsız"}]}

    def ask(self, answers, *a, **k):
        from core import holo_guide as hg
        with patch("core.gemini.as_json", answers):
            return hg.write(*a, log=lambda *_: None, **k)

    def answers(self, bad=()):
        def model(what, **_k):
            if "Write ONLY stage" not in what:
                return self.OUT
            n = 1 if "stage 1," in what else 2
            return None if n in bad else {"steps": [{"title": f"Adım {n}{x}", "do": ["<b>Yap</b>"], "parts": ["Gövde"], "uses": ["vida m3", "Uydurma"], "tools": ["tornavida"]} for x in "ab"] + [{"title": "boş"}]}
        return model

    def test_only_what_is_there_is_named(self):
        g = self.ask(self.answers(), "Kutu", ["Gövde", "Kapak"], key="k")
        self.assertEqual([m["name"] for m in g["materials"]], ["Vida M3"])
        self.assertEqual([s["parts"] for s in g["stages"]], [["Gövde"], []])
        from core import holo_guide as hg
        self.assertEqual(len(hg.steps(g)), 4)
        self.assertEqual((hg.steps(g)[0]["uses"], hg.steps(g)[0]["tools"]), (["Vida M3"], ["Tornavida"]))
        self.assertNotIn("<b>", hg.page(g).split("<h2>1.")[1].split("</ol>")[0])

    def test_a_lost_stage_is_said_and_filled_and_ticks_go_with_their_step(self):
        from core import holo_guide as hg
        g = self.ask(self.answers(bad=(1,)), "Kutu", ["Gövde"], key="k")
        self.assertIn("gelmedi", hg.short(g))
        hg.go(g, 1, "done")
        self.assertEqual((g["done"], g["now"]), ([1], 2))
        with patch("core.gemini.as_json", self.answers()):
            hg.fill(g, lambda *_: None)
        self.assertEqual([hg.steps(g)[n - 1]["title"] for n in g["done"]], ["Adım 2a"])
        with self.assertRaisesRegex(ValueError, "yeniden dene"):
            self.ask(self.answers(bad=(1, 2)), "Kutu", [], key="k")

    def test_refused_and_broken(self):
        with self.assertRaisesRegex(PermissionError, "olmaz"):
            self.ask(lambda *_a, **_k: {"refuse": "Bu olmaz."}, "x", [])
        with self.assertRaisesRegex(ValueError, "yeniden dene"):
            self.ask(lambda *_a, **_k: None, "x", [])

    def test_steps_are_walked_within_their_number(self):
        from core import holo_guide as hg
        g = self.ask(self.answers(), "Kutu", ["Gövde"], key="k")
        self.assertEqual([hg.go(g, *a)["now"] for a in ((0, "back"), (0, "next"), (99, ""), (0, "next"), (2, ""), (0, "done"))], [1, 2, 4, 4, 2, 1])
        with self.assertRaises(ValueError):
            hg.mark(g, 9)
        with self.assertRaises(ValueError):
            hg.mark(g, item="Uydurma")

    def test_kept_only_under_a_plain_name_and_followed(self):
        from core import holo_engine as he, holo_guide as hg
        with tempfile.TemporaryDirectory() as tmp, patch.object(he, "folder", lambda: Path(tmp)):
            g = hg.keep(self.ask(self.answers(), "Kutu", ["Gövde"], key="hazir-1"))
            hg.follow("hazir-1", "cizim-2")
            self.assertEqual({r["key"] for r in hg.all_()}, {"hazir-1", "cizim-2"})
            for bad in ("", "../x", "a/b"):
                self.assertIsNone(hg.find(bad))
                with self.assertRaises(ValueError):
                    hg.keep({**g, "key": bad})

    def test_an_opened_part_is_not_brought_for_a_wish(self):
        from core import holo_engine as he, holo_ready
        box = {"name": "A", "shapes": [{"type": "box", "size": [1, 1, 1]}]}
        with tempfile.TemporaryDirectory() as tmp, patch.object(he, "folder", lambda: Path(tmp)), patch("core.gemini.as_json", lambda *_a, **_k: {"title": "x", "parts": [box, {**box, "name": "B"}, {**box, "name": "C"}]}) as _m:
            whole = he.ready("saat")
            part = he.inside(whole["ref"], whole["title"], "Zemberek", log=lambda *_: None)
            self.assertEqual((part["title"], part["open"]), ("Zemberek", True))
            self.assertEqual(he.inside(whole["ref"], whole["title"], "Zemberek", log=lambda *_: None)["key"], part["key"])
            self.assertEqual(he.outside(part["of"])["title"], holo_ready.READY["saat"][0])
            with patch.object(he, "_from_library", lambda *_a: {"title": "başka"}):
                self.assertEqual(he.bring("zemberek", "mainspring")["title"], "başka")
            with self.assertRaises(he.Nothing):
                he.inside(whole["ref"], "x", "Parça 3")


class Key(unittest.TestCase):
    KEY = "hf_" + "a1B2" * 8

    def test_whatever_was_pasted_around_it(self):
        from core import holo_model
        for text in (self.KEY, f"  {self.KEY}\n", f'"{self.KEY}"', f"Bearer {self.KEY}", self.KEY[:12] + "\n" + self.KEY[12:]):
            self.assertEqual(holo_model.clean(text), self.KEY)
        for text in ("", "hf_", "hf_kisa", "sk-" + "a" * 40):
            self.assertEqual(holo_model.clean(text), "")

    def test_the_owner_is_asked(self):
        import requests

        from core import holo_model
        for code, body, good in ((200, {"name": "deniz"}, True), (401, {}, False), (503, {}, None)):
            with patch("requests.get", return_value=Mock(status_code=code, json=lambda b=body: b)):
                self.assertEqual(holo_model.ask_owner(self.KEY)[0], good)
        with patch("requests.get", side_effect=requests.ConnectionError("x")):
            self.assertIsNone(holo_model.ask_owner(self.KEY)[0])

    def test_a_refused_key_is_left_out_and_not_called_working(self):
        from core import holo_model
        with patch.object(holo_model, "token", lambda: self.KEY), patch.object(holo_model, "ask_owner", lambda *_: (False, "kabul etmiyor")), patch.object(holo_model, "_client") as client:
            client.return_value.view_api.return_value = {"named_endpoints": {"/x": {}}}
            with patch.dict("sys.modules", {"gradio_client": Mock()}):
                status, said = holo_model.check()
            self.assertEqual(status, "ok")
            self.assertIn("Anahtarsız", said)
            self.assertNotIn("Anahtar çalışıyor", said)
            self.assertEqual({c.args[1] for c in client.call_args_list}, {""})

    def test_the_reason_says_whose_fault_it_is(self):
        from core import holo_model
        for text, word in (("You have exceeded your ZeroGPU quota (120s requested vs. 40s left)", "yarın"), ("401 Client Error: Unauthorized", "yenisini ekle"), ("has not enabled verbose error reporting. show_error=True", "anahtarınla ilgisi yok"),
                           ("The current space is in the invalid state: PAUSED", "kapalı"), ("başka", "başka")):
            self.assertIn(word, holo_model.why(RuntimeError(text)))


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_a_gltf_may_only_bring_its_own_files(self):
        (self.tmp / "gizli.txt").write_text("x" * 36)
        inside = self.tmp / "model"
        inside.mkdir()
        path = inside / "a.gltf"
        for uri in ("../gizli.txt", "file:///etc/passwd", "yok.bin"):
            path.write_text(json.dumps(triangle(buffers=[{"byteLength": 36, "uri": uri}])))
            with self.assertRaises(ValueError):
                holo_glb.settle(path, self.tmp / "o.glb")
        self.assertFalse((self.tmp / "o.glb").exists())

    def test_old_metal_stays_metal(self):
        path = self.tmp / "a.glb"
        path.write_bytes(glb(triangle(materials=[{"extensions": {"KHR_materials_pbrSpecularGlossiness": {"diffuseFactor": [0, 0, 0, 1], "specularFactor": [.9, .8, .3], "glossinessFactor": .8}}}]), b"\0" * 36))
        doc, _ = holo_glb._chunks(holo_glb.settle(path, self.tmp / "o.glb").read_bytes())
        self.assertEqual((doc["materials"][0]["pbrMetallicRoughness"]["metallicFactor"], doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"][:3]), (1, [.9, .8, .3]))

    def test_half_and_foreign_files_are_refused_in_words(self):
        whole = glb(triangle(), b"\0" * 36)
        for data in (b"", b"<html>", whole[:-9], glb({"asset": {}}), glb(triangle(extensionsRequired=["KHR_draco_mesh_compression"]), b"\0" * 36)):
            path = self.tmp / "a.glb"
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                holo_glb.settle(path, self.tmp / "o.glb")

    def test_an_archive_cannot_write_outside(self):
        box = io.BytesIO()
        with zipfile.ZipFile(box, "w") as z:
            z.writestr("../kotu.gltf", "{}")
            z.writestr("run.exe", "x")
            z.writestr("scene.gltf", "{}")
        self.assertEqual(holo_glb.unzip(box.getvalue(), self.tmp / "z"), self.tmp / "z" / "scene.gltf")
        self.assertEqual(sorted(p.name for p in self.tmp.rglob("*") if p.is_file()), ["scene.gltf"])

    def test_own_files(self):
        with patch.object(he, "folder", lambda: self.tmp):
            src = self.tmp / "salon masası.glb"
            src.write_bytes(glb(triangle(), b"\0" * 36))
            thing = he.open_file(f'"{src}"')
            self.assertEqual((thing["kind"], thing["title"]), ("glb", "salon masası"))
            self.assertEqual([r["title"] for r in he.shelf()], ["salon masası"])
            for name, word in (("a.dwg", "DXF"), ("a.exe", "koyamıyorum")):
                (self.tmp / name).write_bytes(b"x")
                with self.assertRaisesRegex(ValueError, word):
                    he.open_file(self.tmp / name)
            with self.assertRaisesRegex(ValueError, "bulamadım"):
                he.open_file(self.tmp / "yok.glb")

    def test_a_plan_lies_down_in_layers_and_in_metres(self):
        dxf = self.tmp / "kat.dxf"
        line = lambda layer, *p: ["0", "LINE", "8", layer, "10", p[0], "20", p[1], "11", p[2], "21", p[3]]               # noqa: E731
        rows = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "5", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES", *line("DUVAR", 0, 0, 1000, 0), *line("DUVAR", 1000, 0, 1000, 800), *line("KAPI", 100, 0, 190, 0), "0", "ENDSEC", "0", "EOF"]
        dxf.write_text("\n".join(map(str, rows)) + "\n")
        thing = he.open_file(dxf)
        self.assertEqual({x["name"] for x in thing["lines"]}, {"DUVAR", "KAPI"})
        self.assertAlmostEqual(thing["size_m"], 10)


class Wishes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        p = patch.object(he, "folder", lambda: self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_the_last_word_is_what_the_thing_is(self):
        self.assertEqual(he.fits("human heart", "Realistic Human Heart"), 1)
        self.assertEqual(he.fits("race car", "Race track"), 0)
        self.assertGreater(he.fits("V8 engine", "Chevrolet V8 Engines"), .9)
        self.assertEqual(he.fits("chair", "Hair salon"), 0)

    def test_the_way_follows_the_wish(self):
        order = []

        def way(name, ok):
            def go(*_a):
                order.append(name)
                if ok:
                    return {"title": name}
                raise he.Nothing(name + " yok.")
            return go
        for said, how, ways, want in (("kalp", "auto", (False, False, True), ["library", "generate", "parts"]), ("saç kurutma makinesinin iç yapısı", "auto", (True, True, True), ["parts"]), ("kedi", "generate", (True, True, True), ["generate"])):
            order.clear()
            with patch.object(he, "_from_library", way("library", ways[0])), patch.object(he, "generate", way("generate", ways[1])), patch.object(he, "draw", way("parts", ways[2])), patch.object(he, "english", lambda s: s):
                he.bring(said, how=how, log=lambda *_: None)
            self.assertEqual(order, want, said)
        with patch.object(he, "_from_library", way("library", 0)), patch.object(he, "generate", way("generate", 0)), patch.object(he, "draw", way("parts", 0)), self.assertRaisesRegex(RuntimeError, "library yok.*generate yok.*parts yok"):
            he.bring("kalp", "heart", log=lambda *_: None)

    def test_no_library_is_not_nothing_found(self):
        with patch.object(he, "_get", side_effect=ConnectionError("x")), self.assertRaises(ConnectionError):
            he.search("chair", lambda *_: None)

    def test_a_broken_model_gives_way_to_the_next(self):
        rows = [{"from": "sketchfab", "id": c * 32, "title": t, "pic": b""} for c, t in (("a", "Bir"), ("b", "İki"))]
        with patch.object(he, "search", lambda *_: rows), patch.object(he, "fetch", side_effect=[ValueError("bozuk"), {"title": "İki"}]):
            thing = he._from_library("sandalye", "chair", lambda *_: None)
        self.assertEqual((thing["title"], [o["on"] for o in thing["others"]]), ("İki", [False, True]))

    def test_the_shelf_forgets_the_oldest_with_its_file(self):
        with patch.object(he, "KEEP", 2):
            for n in "abc":
                (self.tmp / f"{n}.glb").write_bytes(b"x")
                he._keep(he._thing(self.tmp / f"{n}.glb", n), self.tmp / f"{n}.glb")
        self.assertEqual([r["title"] for r in he.shelf()], ["c", "b"])
        self.assertFalse((self.tmp / "a.glb").exists())


class Spoken(unittest.TestCase):
    def test_every_order_has_its_words(self):
        for mode in STAGE:
            if mode in ("photo", "state"):
                continue
            player = Mock()
            player.holo_desk_command.return_value = {"status": "done", "parts": ["A"], "part": "A", "title": "T", "size": "1 m"}
            said = command.run({"mode": mode, "part": "a", "look": "holo", "meters": 2, "name": "t"}, player)
            self.assertTrue(said.startswith("[done]"), (mode, said))
        for mode in ("photo", "state", "patlat"):
            self.assertIn("[failed]", command.run({"mode": mode}, Mock()))

    def test_bringing_is_not_said_to_be_done(self):
        player = Mock()
        player.holo_desk_command.return_value = {"status": "started"}
        said = command.run({"mode": "show", "query": "kalp", "english": "human heart"}, player)
        self.assertTrue(said.startswith("[started]"))
        order = player.holo_desk_command.call_args[0][0]
        self.assertEqual(order["english"], "human heart")
        for result, word in (({"asked": "kalp", "error": "İnternet yok."}, "Could not"), ({"title": "Kalp", "parts": 3, "credit": "X"}, "now stands")):
            player.request_say.reset_mock()
            order["report"](result)
            end = time.monotonic() + 3
            while not player.request_say.called and time.monotonic() < end:
                time.sleep(.01)
            self.assertIn(word, player.request_say.call_args[0][0])

    def test_numbers_are_held(self):
        player = Mock()
        player.holo_desk_command.return_value = {"status": "done"}
        command.run({"mode": "section", "at": 55, "axis": "w", "on": "false"}, player)
        self.assertEqual(player.holo_desk_command.call_args[0][0], {"mode": "section", "at": 1, "on": False})
        self.assertIn("[failed]", command.run({"mode": "scale", "factor": float("nan")}, player))


class Window(unittest.TestCase):
    """The desk without the page: what it says when it cannot do a thing. The page itself is tried by tools/verify_holo_stage.py."""
    def test_without_the_page_nothing_is_promised(self):
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gui.holo_desk import HoloDesk
        with tempfile.TemporaryDirectory() as tmp, patch("gui.globe_view.available", return_value=False):
            desk = HoloDesk(notes_path=Path(tmp) / "n.json")
            self.assertIn("WebEngine", desk.status.text())
            self.assertIn("WebEngine", desk.bring({"mode": "show", "query": "kalp"}))
            box = []
            desk.order({"do": "explode"}, box.append)
            self.assertFalse(box[0]["ok"])
            from types import SimpleNamespace
            from gui.window import MainWindow
            owner = SimpleNamespace(_holo_desk=desk, _log=Mock(), _cam_stop=Mock(), _gesture_stop=Mock(), _hud_cam_stack=Mock())
            owner._holo_desk_command = lambda r: MainWindow._holo_desk_command(owner, r)
            event = Mock()
            for params, status in (({"mode": "explode"}, "failed"), ({"mode": "show", "query": "x"}, "failed")):
                request = {"params": params, "event": event}
                MainWindow._holo_desk_command(owner, request)
                self.assertEqual(request["result"]["status"], status)
                self.assertTrue(event.set.called)
                event.reset_mock()
            desk.close()
            app.processEvents()

    def test_the_page_may_read_only_what_is_on_the_table(self):
        from PyQt6.QtCore import QUrl

        from gui import holo_page as hs
        table = {Path("/tmp/model.glb").resolve()}
        ok = lambda u: hs.allowed(u, table)                                                                          # noqa: E731
        self.assertTrue(ok(QUrl.fromLocalFile(str(hs.HOLO_ROOT / "holo.js"))) and ok(QUrl.fromLocalFile("/tmp/model.glb")))
        for bad in (QUrl("https://example.com/a.js"), QUrl("http://127.0.0.1/"), QUrl.fromLocalFile("/tmp/other.glb"), QUrl.fromLocalFile(str(hs.HOLO_ROOT.parent.parent / "config" / "api_keys.json"))):
            self.assertFalse(ok(bad), bad.toString())


if __name__ == "__main__":
    unittest.main()
