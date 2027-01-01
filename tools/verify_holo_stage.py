"""The full Holo Masa in a real Qt window: the page starts, things come, come apart, are cut, measured and go. Saves pictures.

    python tools/verify_holo_stage.py OUT        (Linux: under xvfb-run; without a graphics card set QTWEBENGINE_CHROMIUM_FLAGS as in .github/workflows/holo-desk.yml)

No internet, camera, microphone or key is used.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "holo-stage")
    out.mkdir(parents=True, exist_ok=True)
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication
    from gui.globe_view import WAYS, available
    assert available(), "PyQt6-WebEngine is missing"
    app = QApplication(sys.argv)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FRIDAY_DATA_DIR"] = tmp
        from core import holo_engine
        from memory import config_manager
        kept = [WAYS.index(os.environ.get("HOLO_WAY", "card"))]
        config_manager.get_holo_way, config_manager.save_holo_way = lambda: kept[-1], kept.append
        holo_engine.folder = lambda: Path(tmp)
        from gui.holo_desk import HoloDesk
        desk = HoloDesk(notes_path=Path(tmp) / "notes.json")
        desk.resize(1500, 900)
        desk.show()

        def until(check, what, seconds=90):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                app.processEvents()
                if check():
                    return
                time.sleep(.01)
            raise AssertionError(f"not in {seconds} s: {what}")

        def ask(**order):
            box = []
            desk.order(order, box.append)
            until(lambda: box, f"answer to {order}")
            return box[0]

        def shot(name, seconds=2.6):
            end = time.monotonic() + seconds
            until(lambda: time.monotonic() > end, name)
            # the page is another process's window: only the screen shows it
            at = desk.mapToGlobal(desk.rect().topLeft())
            desk.screen().grabWindow(0, at.x(), at.y(), desk.width(), desk.height()).save(str(out / f"{desk.stage.way}-{name}.png"))
        until(lambda: desk.stage is None or desk.stage.state.get("items") == ["Çekirdek"], "first thing on the table")
        assert desk.stage is not None, desk.status.text()
        assert not desk.camera.isChecked() and desk._thread is None, "camera opened by itself"
        asleep = []

        def rests():
            desk.stage.runJavaScript("holo.debug.asleep", asleep.append)
            return any(asleep)
        until(rests, "the table stops drawing when nothing moves", 120)
        shot("1-acilis")
        # typed into the page: FRIDAY has the keyboard, the page gets the letters
        from PyQt6.QtTest import QTest
        script = lambda code: (box := [], desk.stage.runJavaScript(code, box.append), until(lambda: box, code))[0][0]          # noqa: E731
        script("document.getElementById('q').focus(), 1")
        desk.stage._own_word({"pressed": True})
        for letter in "ağaç ev":
            QTest.keyClick(desk.stage, letter) if letter.isascii() else desk.stage._proc.send(key=[True, ord(letter), 0, letter, False])
        until(lambda: script("document.getElementById('q').value") == "ağaç ev", "the letters in the box")
        app.clipboard().setText("yapıştır")
        QTest.keyClick(desk.stage, "v", Qt.KeyboardModifier.ControlModifier)
        until(lambda: script("document.getElementById('q').value") == "ağaç evyapıştır", "pasted words")
        script("document.getElementById('q').value = '', 1")
        told = []
        assert not desk.bring({"mode": "show", "query": "jet motoru"}, told.append)
        assert desk.bring({"mode": "show", "query": "başka"}), "two at once"
        until(lambda: told, "jet engine")
        assert told[0]["parts"] == 14 and "Fan" in told[0]["state"]["parts"], told
        shot("2-jet-motoru")
        assert ask(do="explode")["ok"]
        got = ask(do="part", part="yanma odası")
        assert got["part"] == "Yanma odası" and got["info"], got
        shot("3-parcali", 4)
        assert not ask(do="part", part="direksiyon")["ok"], "a part that is not there was found"
        ask(do="assemble")
        assert ask(do="section", axis="z", at=.5)["ok"]
        shot("4-kesit", 4)
        ask(do="section", on=False)
        ask(do="look", look="holo")
        shot("5-hologram")
        assert ask(do="size", meters=4.6)["size"].startswith("4,6 m"), "real size"
        assert ask(do="hide", part="kaporta")["ok"] and "Kaporta" in ask(do="state")["state"]["hidden"]
        # something that does not exist, drawn and then changed in words (the language model is played here)
        from unittest.mock import patch
        dome = {"type": "sphere", "r": .7, "part": .5, "at": [0, .3, 0], "mat": "glass"}
        house = {"title": "Uzay evi", "parts": [{"name": "Gövde", "shapes": [{"type": "cylinder", "r": .8, "h": .6, "round": .1, "mat": "white"}]}, {"name": "Kubbe", "shapes": [dome]},
                                                {"name": "Ayaklar", "shapes": [{"type": "cylinder", "r": .06, "h": .9, "at": [.6, -.7, 0], "mat": "steel", "repeat": {"n": 3, "around": "y"}}]}]}
        lines = [house, {"parts": []}, {"paint": [{"part": "Gövde", "mat": "paint_red"}], "say": "Gövde kırmızı oldu."}, {"parts": [{"name": "Kubbe", "shapes": [{**dome, "scale": [1, 1.8, 1]}]}], "say": "Kubbe yükseldi."}]
        with patch("core.gemini.as_json", lambda *_a, **_k: lines.pop(0)):
            told.clear()
            assert not desk.bring({"mode": "make", "query": "üç ayaklı uzay evi"}, told.append)
            assert not desk.bring({"mode": "change", "query": "gövdesi kırmızı olsun"}, told.append) and not desk.bring({"mode": "change", "query": "kubbe yüksek olsun"}, told.append), "changes were not put in line"
            until(lambda: len(told) == 3, "drawing and two changes")
        assert [t.get("did") for t in told] == ["", "Gövde kırmızı oldu.", "Kubbe yükseldi."] and not any(t.get("error") for t in told), told
        assert ask(do="state")["state"]["items"] == ["Turbofan uçak motoru", "Uzay evi"], "a change left a second copy"
        shot("6-uzay-evi")
        views = ask(do="views")
        assert views["data"].startswith("data:image/jpeg") and views["loose"] == [], views["loose"]
        # set by hand, as the sliders beside the parts say it
        desk._stage_said("adjust", {"ref": desk.stage.state["ref"], "part": "Kubbe", "scale": [1, 1.5, 1]})
        until(lambda: not desk._bringing and desk.stage.state.get("undo") is not False, "adjust")
        from core import holo_engine as engine
        assert next(p for p in engine._drawings[desk.stage.state["ref"]]["plan"]["parts"] if p["name"] == "Kubbe")["fix"]["scale"] == [1, 1.5, 1]
        assert ask(do="size", meters=6)["ok"] and ask(do="dims")["size"], "sizes"
        ask(do="look", look="clay")
        shot("7-maket-olculu")
        from core import holo_glb
        for kind in ("glb", "stl"):
            told.clear()
            file = Path(tmp) / f"ev.{kind}"
            assert not desk.bring({"mode": "save", "format": kind, "path": str(file)}, told.append)
            until(lambda: told, "save " + kind)
            assert told[0].get("path") == str(file), told
            if kind == "glb":
                assert {"Kubbe", "Ayaklar"} <= {n.get("name") for n in holo_glb._chunks(file.read_bytes())[0]["nodes"]}, "parts lost their names"
            else:
                assert file.stat().st_size == 84 + 50 * int.from_bytes(file.read_bytes()[80:84], "little"), "broken STL"
        told.clear()
        desk.bring({"mode": "undo"}, told.append)                  # the slider
        until(lambda: told, "undo")
        assert told[0]["did"].startswith("Son") and ask(do="remove")["title"] == "Uzay evi", told
        obj = Path(tmp) / "masa ayağı.obj"
        obj.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n", encoding="utf-8")
        told.clear()
        desk.bring({"mode": "file", "path": str(obj)}, told.append)
        until(lambda: told, "own file")
        assert told[0].get("triangles") == 4, told
        # the model of one skin gets its real parts and their names (the Space and the language model are played here)
        from core import holo_parts

        def found(path, out_file, log, *_n):
            log("Bakıyorum…")
            import numpy as np
            doc, binary = holo_glb._chunks(Path(path).read_bytes())
            pieces = holo_parts._pieces(doc, binary)
            n = sum(len(p["faces"]) for p in pieces)
            return out_file, holo_parts.divide(doc, binary, pieces, np.arange(n) % 2, Path(out_file)), "SegviGen"
        with patch("core.holo_parts.find", found), patch("core.gemini.as_json", lambda *_a, **_k: {"parts": [{"n": 1, "name": "Tabla", "info": "Üstü."}]}):
            told.clear()
            assert not desk.bring({"mode": "find_parts"}, told.append)
            until(lambda: told, "real parts")
        assert not told[0].get("error") and told[0]["parts"] == 2 and told[0]["named"] == 1, told
        assert ask(do="state")["state"]["parts"] == ["Tabla", "Parça 2"], desk.stage.state
        shot("8-gercek-parcalar", 4)
        # the list of free engines, another engine beside the first, and a new surface (Hugging Face is played here)
        from core import holo_engines, holo_model
        from PIL import Image
        photo = Path(tmp) / "foto.png"
        Image.new("RGB", (64, 64), "white").save(photo)
        dressed = []

        def build(images, log, engine="", quality=""):
            copy = Path(tmp) / f"uzak-{time.monotonic_ns()}.glb"
            copy.write_bytes((Path(tmp) / "ev.glb").read_bytes())
            return copy, holo_engines.known(engine or "trellis2")["space"]

        def dress(path, picture, log, quality=""):
            dressed.append(path)
            return build([], log)[0]
        with patch.object(holo_engines, "states", lambda: {"Upsampler/trellis-2": "on", "stabilityai/TripoSR": "off"}), patch.object(holo_model, "build", build), patch.object(holo_model, "dress", dress), patch.object(holo_model, "token", lambda: "hf_x"), \
                patch("core.image_studio.make", lambda *_a, **_k: (photo, "")):
            ask(do="clear")
            for order in ({"mode": "photos", "paths": [str(photo)], "query": "Koltuk"}, {"mode": "again"}, {"mode": "dress", "query": "ceviz"}):
                told.clear()
                time.sleep(1.1)                                     # the files are named by the second
                assert not desk.bring(order, told.append), order
                until(lambda: told, str(order))
                assert not told[0].get("error"), told
            state = ask(do="state")["state"]
            assert state["items"] == ["Koltuk", "Koltuk"] and len(dressed) == 1, state
            assert ask(do="engines")["ok"]
            shot("9-motorlar")
        # the workshop: a stool is put together by the arms, loaded, dropped and tilted, kept as a Mark, changed, brought back and made into files
        ask(do="clear")
        legs = {"type": "cylinder", "r": .09, "h": 2.5, "at": [.75, 1.2, 0], "rot": [0, 0, 8], "mat": "light_wood", "repeat": {"n": 3, "around": "y"}}
        stool = engine._drawn({"title": "Tabure", "size_m": .45, "parts": [{"name": "Oturak", "shapes": [{"type": "cylinder", "r": 1, "h": .16, "round": .05, "at": [0, 2.5, 0], "mat": "light_wood"}]},
                                                                            {"name": "Ayaklar", "shapes": [legs]}, {"name": "Ara halka", "shapes": [{"type": "torus", "r": .82, "wire": .035, "at": [0, .8, 0], "mat": "steel"}]}]}, key="cizim-tabure")
        up = []
        desk.stage.put(stool, up.append)
        until(lambda: up, "stool")
        got = ask(do="fabricate")
        assert got["parts"] == 3, got
        shot("10a-montaj", 5)
        until(lambda: script("holo.debug.cur.parts.every(p => !p.faint && p.grow === undefined) ? 1 : 0"), "the arms are done", 180)

        def trial(**order):
            told.clear()
            assert not desk.bring({"mode": "test", **order}, told.append), order
            until(lambda: told, str(order), 400)
            return told[0].get("tested") or told[0].get("error")
        assert "kg" in trial(kind="weight") and "derece eğilene" in trial(kind="tip"), told
        assert "ton taşır" in trial(kind="load"), told
        shot("10b-yuk", 8)
        assert "taşıyor" in trial(kind="load", kg=80) and "kırılır" in trial(kind="load", kg=90000), told
        assert "bulamadım" in trial(kind="load", part="direksiyon"), told
        assert "dayanır" in trial(kind="drop", height=.02) and "kırılır" in trial(kind="drop", height=20), told
        shot("10c-dusme", 9)
        assert ask(do="mark", query="ilk hali")["n"] == 1
        desk._stage_said("adjust", {"ref": "cizim-tabure", "part": "Oturak", "scale": [1, 2, 1]})
        until(lambda: not desk._bringing and not desk.stage.state.get("tested"), "a changed stool has no old results")
        assert ask(do="mark")["n"] == 2
        told.clear()
        assert not desk.bring({"mode": "to_mark", "n": 1}, told.append)
        until(lambda: told, "back to Mark 1")
        assert told[0]["did"] == "Mark 1 masada." and ask(do="state")["state"]["items"] == ["Tabure"], told
        until(lambda: script("document.querySelector('#marks .on b')?.textContent || ''") == "Mark 1", "the Marks on the page")
        shot("10d-mark", 2)
        told.clear()
        with patch("core.image_studio.out_dir", lambda: Path(tmp)), patch("core.open_page.path", lambda _p: True):
            assert not desk.bring({"mode": "produce"}, told.append)
            until(lambda: told, "files to make it from")
        made = Path(told[0]["path"])
        assert sorted(f.name for f in made.iterdir()) == ["01 Oturak.stl", "02 Ayaklar.stl", "03 Ara halka.stl", "Üretim listesi.html"], told
        raw = (made / "01 Oturak.stl").read_bytes()
        import numpy as np
        seat = np.frombuffer(raw[84:], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))["v"].reshape(-1, 3)
        assert abs(np.ptp(seat, axis=0) - np.array([1, 1, .08]) * np.ptp(seat, axis=0)[0]).max() < 1 and 300 < np.ptp(seat, axis=0)[0] < 360, np.ptp(seat, axis=0)
        assert ask(do="remove")["ok"]
        # how it is made: a wish is drawn, its guide is written and walked, a part is opened and closed again (the language model is played here)
        from core import holo_guide

        def solid(name, info, **s):
            return {"name": name, "info": info, "shapes": [s]}
        lamp = {"title": "Masa lambası", "size_m": .45, "parts": [
            solid("Taban", "Lambayı ayakta tutan ağır disk.", type="cylinder", r=1, h=.18, round=.05, at=[0, 0, 0], mat="wood"), solid("Gövde borusu", "Kablonun içinden geçtiği taşıyıcı.", type="cylinder", r=.08, h=2.2, hole=.05, at=[0, 1.19, 0], mat="brass"),
            solid("Kablo", "Fişten duya giden kablo.", type="tube", points=[[-1.9, 0, .4], [-1, .04, .1], [0, .12, 0], [0, 2.2, 0]], r=.03, mat="black"), solid("Duy", "Ampulün vidalandığı yuva.", type="cylinder", r=.17, h=.3, at=[0, 2.4, 0], mat="black"),
            solid("Ampul", "LED ampul.", type="sphere", r=.26, at=[0, 2.75, 0], mat="glow_white"), solid("Abajur", "Işığı aşağı yayan gölgelik.", type="cylinder", r=1, top=.55, h=.95, hole=.96, at=[0, 2.75, 0], mat="fabric")]}
        inner = {"title": "x", "parts": [solid("Porselen gövde", "Isıya dayanır.", type="cylinder", r=.8, h=1, hole=.6, at=[0, 0, 0], mat="white"), solid("Vidalı yuva", "Ampul buraya döner.", type="cylinder", r=.55, h=.8, hole=.5, at=[0, .1, 0], mat="brass"),
                                         solid("Orta kontak", "Fazı ampule iletir.", type="cylinder", r=.15, h=.1, at=[0, -.35, 0], mat="copper")]}
        stuff = [("Kontrplak", "1 levha", "18 mm, 20 × 20 cm", "Taban"), ("Pirinç boru", "1 adet", "10 mm çap, 35 cm", "Gövde borusu"), ("Duy", "1 adet", "E27, porselen, vidalı bağlantı", "Ampul yuvası"), ("Kablo", "2 m", "2 × 0,75 mm², fişi takılı", "Besleme"), ("LED ampul", "1 adet", "E27, 7 W, 2700 K", "Işık"), ("Kumaş", "1 parça", "30 × 90 cm", "Abajur")]
        outline = {"result": "Çalışan bir masa lambası.", "truth": "", "way": "Ahşap taban, pirinç boru; elle yapılabilir.", "skill": "başlangıç", "time": "1 hafta sonu", "care": ["Fişe takmadan önce bağlantıyı bir elektrikçiye göster."],
                   "materials": [{"name": n, "qty": q, "spec": s, "for": f, "search": n} for n, q, s, f in stuff], "tools": [{"name": "Matkap", "for": "Boru deliği", "instead": "El matkabı"}, {"name": "Zımpara", "for": "Kenar", "instead": ""}],
                   "stages": [{"title": "Tabanı hazırla", "goal": "Taban bitmiş olur.", "time": "2 saat", "parts": ["Taban"]}, {"title": "Gövde ve kablo", "goal": "Boru diktir, kablo içinden geçer.", "time": "1 saat", "parts": ["Gövde borusu", "Kablo", "Duy"]}, {"title": "Abajur ve deneme", "goal": "Lamba yanar.", "time": "3 saat", "parts": ["Ampul", "Abajur"]}]}

        def job(title, parts, uses, *do):
            return {"title": title, "do": list(do), "parts": parts, "uses": uses, "tools": ["Matkap"] if "Taban" in parts else [], "time": "30 dk", "check": "Elle ittiğinde oynamaz.", "care": "Parçayı masaya sabitle, elinle tutma.", "watch": "ahşap taban delme"}
        stages = {"Tabanı": [job("Diski kes", ["Taban"], ["Kontrplak"], "Kontrplağa 20 cm çapında daire çiz.", "Dekupajla çizginin 1 mm dışından kes.", "Kenarı 120, sonra 240 kum zımparayla düzelt."), job("Boru deliğini aç", ["Taban"], ["Kontrplak"], "Merkeze 10 mm ahşap ucuyla dik delik aç.", "Alttan 8 mm genişliğinde kablo kanalı aç.")],
                  "Gövde": [job("Boruyu dik", ["Gövde borusu"], ["Pirinç boru"], "Boruyu deliğe 15 mm sok.", "Epoksiyle sabitle, 24 saat bekle."), job("Kabloyu geçir, duyu bağla", ["Kablo", "Duy"], ["Kablo", "Duy"], "Kabloyu alttan yukarı geçir.", "İki damarı duyun vidalarına bağla.")],
                  "Abajur": [job("Abajuru kapla", ["Abajur"], ["Kumaş", "Tel halka"], "Kumaşı halkalara sar.", "Kenarı 1 cm içe katla.")]}
        asked = []

        def speaks(what, **_k):
            text = what[0] if isinstance(what, list) else what
            asked.append(text[:60])
            if "Write ONLY stage" in text:
                got = next(v for k, v in stages.items() if f", “{k}" in text)
                return {"steps": got, "materials": [{"name": "Tel halka", "qty": "2 adet", "spec": "20 ve 11 cm", "for": "Abajur iskeleti", "search": "abajur halkası"}] if "Abajuru kapla" == got[0]["title"] else []}
            if "Plan how one person" in text:
                return outline
            if "Divide it into" in text:
                return {"moves": ["Merkezi işaretle.", "Matkabı dik tut.", "Yavaş yavaş in.", "Talaşı temizle."]}
            return {"parts": []} if "You drew this" in text else inner if "a part of" in text else lamp
        with patch("core.gemini.as_json", speaks):
            ask(do="clear")
            told.clear()
            assert not desk.bring({"mode": "howto", "query": "masa lambası", "wish": "elektrikli testerem yok"}, told.append)
            until(lambda: told, "guide")
            assert "3 aşama, 5 adım, 7 malzeme" in told[0].get("guide", ""), told
            assert "elektrikli testerem yok" in holo_guide.find(desk.stage.state["ref"])["wishes"][0]
            shot("10-yol-haritasi", 3)
            assert "Diski kes" in ask(do="step")["text"]
            for _ in range(3):
                assert ask(do="step", to="done")["ok"]
            assert desk._guide["now"] == 4 and desk._guide["done"] == [1, 2, 3]
            shot("11-adim-4", 3)
            desk._stage_said("guide", {"do": "have", "item": "Kumaş", "on": True})
            needs = ask(do="plan")["needs"]
            assert not any(n.startswith("Kumaş") for n in needs) and any(n.startswith("Tel halka") for n in needs), needs
            told.clear()
            assert not desk.bring({"mode": "detail"}, told.append)
            until(lambda: told, "small moves")
            assert "Matkabı dik tut." in told[0]["guide"], told
            whole = desk.stage.state["ref"]
            told.clear()
            assert not desk.bring({"mode": "inside", "part": "Duy"}, told.append)
            until(lambda: told, "inside of a part")
            state = ask(do="state")["state"]
            assert state["items"] == ["Duy"] and state["of"]["title"] == "Masa lambası" and desk._guide is None, state
            shot("12-parcanin-ici", 3)
            told.clear()
            assert not desk.bring({"mode": "outside"}, told.append)
            until(lambda: told, "back to the whole")
            until(lambda: desk._guide is not None, "the guide comes back with its model")
            assert ask(do="state")["state"]["ref"] == whole and desk._guide["done"] == [1, 2, 3]
            page = holo_guide.page(desk._guide)
            assert "Tel halka" in page and page.count("<section>") == 5
            # a downloaded model has nothing inside: it is drawn from its picture first, and stays beside the drawing
            with patch.object(holo_model, "build", build), patch.object(holo_model, "token", lambda: "hf_x"):
                told.clear()
                assert not desk.bring({"mode": "photos", "paths": [str(photo)], "query": "Lamba"}, told.append)
                until(lambda: told, "a model of skins")
            until(lambda: desk.stage.state.get("current") == "Lamba" and not desk.stage.state.get("ref"), "it stands in front")
            desk.stage.state["parts"] = ["Parça 1"]
            told.clear()
            assert not desk.bring({"mode": "howto"}, told.append)
            until(lambda: told, "guide of a downloaded model")
            assert told[0].get("guide") and desk.stage.state["ref"] and "Lamba" in ask(do="state")["state"]["items"], told
            ask(do="clear")
            until(lambda: not desk.stage.state.get("items"), "an empty table")
        assert not ask(do="step")["ok"], "a step of nothing"
        for order in ({"mode": "photos", "paths": [str(photo)], "query": "Koltuk"}, {"mode": "photos", "paths": [str(photo)], "query": "Koltuk"}):
            with patch.object(holo_model, "build", build), patch.object(holo_model, "token", lambda: "hf_x"):
                told.clear()
                time.sleep(1.1)
                assert not desk.bring(order, told.append)
                until(lambda: told, "two chairs again")
        bad = Path(tmp) / "bozuk.stl"
        bad.write_bytes(b"solid nothing")
        told.clear()
        desk.bring({"mode": "file", "path": str(bad)}, told.append)
        until(lambda: told, "broken file")
        assert told[0].get("error"), told
        assert len(ask(do="state")["state"]["items"]) == 2, "a broken file changed the table"
        assert ask(do="clear")["ok"] and not ask(do="state")["state"]["items"]
        assert not ask(do="explode")["ok"], "an empty table was taken apart"
        # the page's process is ended by force, as a driver does it: FRIDAY goes on, the next way draws, the thing stands there again
        for _ in range(3):
            told.clear()
            assert not desk.bring({"mode": "show", "query": "jet motoru"}, told.append)
            until(lambda: told, "jet engine once more")
            way, process = desk.stage.way, desk.stage._proc
            process.proc.kill()
            until(lambda: desk.stage._proc is not process and desk.stage.state.get("items") == ["Turbofan uçak motoru"], f"the table after {way} ended", 120)
            shot(f"13-{way}-sonrasi")
            assert ask(do="explode")["ok"]
        assert desk.stage.way == WAYS[-1] and kept[-1] == len(WAYS) - 1, kept
        desk.hide()
        app.processEvents()
        desk.close()
        desk.deleteLater()
        app.processEvents()
    print("PASS: 3D table in Qt: ready model, parts, section, look, size, own file, broken file, empty table, how it is made, inside of a part; camera off; the page's process killed in every way and the table back")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
