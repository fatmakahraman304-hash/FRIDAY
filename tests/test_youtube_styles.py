"""Painted films, the world and its countries, and several channels trying different things side by side."""
from __future__ import annotations

import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import youtube_channel as yc, youtube_film as yf, youtube_paint as yp, youtube_race as rc, youtube_watch as yw, youtube_world as wo
from plugins import youtube_studio as ys
from tests.test_youtube_channels import A, B, Kept


def ball(iso, **k):
    return {"id": iso.lower(), "iso": iso, "kind": "ball", **k}


def country_film():
    say = lambda who, text, **k: {"who": who, "text": text, **k}
    return {"title": "Sofrayı kim kuracak", "cast": [ball("TR"), ball("KZ", hat="fur"), ball("XX")],
            "scenes": [{"kind": "map", "title": "Başkent?", "show": ["TR", "KZ", "ZZ"], "balls": ["tr", "kz"], "pins": [{"iso": "TR", "name": "Ankara", "lat": 39.93, "lon": 32.86}, {"iso": "TR", "name": "Paris", "lat": 48.85, "lon": 2.35}],
                        "values": [{"iso": "KZ", "text": "20 milyon"}], "lines": [say("tr", "Sofrayı ben kurarım"), say("kz", "En büyük tencere bende", own="Ең үлкен қазан менде!")]}] * 6}


class World(unittest.TestCase):
    def test_places_and_countries(self):
        self.assertEqual([wo.code(x) for x in ("TR", "Kazakistan", "uk", "KKTC", "Atlantis", "", None)], ["tr", "kz", "gb", "kktc", "", "", ""])
        self.assertTrue(wo.holds("tr", 41.01, 28.97) and wo.holds("az", 40.41, 49.87))       # harbours too
        self.assertFalse(wo.holds("tr", 48.85, 2.35))
        for iso in wo.flags():
            if iso in wo.countries():
                self.assertGreater(wo.box(iso)[2], 0, iso)

    def test_only_what_is_true_on_the_map_comes_through(self):
        film = yf.fit(country_film(), "ulkeler")
        sc = film["scenes"][0]
        self.assertEqual((sc["show"], [p["name"] for p in sc["pins"]], [b["iso"] for b in sc["balls"]]), (["tr", "kz"], ["Ankara"], ["tr", "kz"]))
        self.assertEqual(film["cast"][1]["name"], "Kazakistan")
        self.assertEqual((sc["lines"][1]["text"], sc["lines"][1]["say"]), ("En büyük tencere bende", "Ең үлкен қазан менде!"))
        self.assertFalse(any("map" in w for w in yf.faults(film)))
        self.assertEqual(yf.fit(country_film(), "cizgi_film")["scenes"], [])                    # other formats have no map

    def test_the_camera_sees_them_all(self):
        film = yf.fit(country_film(), "ulkeler")
        for sc in film["scenes"]:
            for i, x in enumerate(sc["lines"]):
                x.update({"from": 0.3 + i * 2, "dur": 1.8})
            sc["dur"] = 5
        with tempfile.TemporaryDirectory() as d:
            for tall in (True, False):
                wo.direct(film, Path(d), tall)
                x, _y, w = film["scenes"][0]["view"]
                for iso in ("tr", "kz"):
                    b = wo.box(iso)
                    self.assertTrue(x - w / 2 <= b[0] - b[2] / 2 and b[0] + b[2] / 2 <= x + w / 2, iso)
            self.assertTrue((Path(d) / "bayrak-tr.svg").is_file())
        self.assertEqual(film["scenes"][0]["values"][0]["at"], 2.45)                            # when its country speaks
        self.assertIsNone(film["scenes"][0]["before"])
        self.assertEqual(film["scenes"][1]["before"], film["scenes"][0]["view"])
        self.assertLess(len(json.dumps(film)), 2_500_000)


def sheet(path: Path, ground=(0, 255, 0), figures=6):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (900, 600), ground)
    d = ImageDraw.Draw(im)
    for i in range(figures):
        x, y = 150 + i % 3 * 300, 150 + i // 3 * 300
        d.ellipse((x - 70, y - 110, x + 70, y + 110), fill=(200, 40 + i * 20, 160))
    im.save(path)
    return path


PAINTED = {"title": "Otomat ipli parayı anlar mı", "hero": "a man with an orange cap", "cast": [],
           "scenes": [{"kind": "paint", "draw": "an old red vending machine in a dark brick station at night under one lamp", "hero": {"pose": "talk", "x": 0.75}, "marks": [{"text": "Para deliği", "place": "slot"}, {"text": "Yok", "place": "unseen"}],
                       "lines": [{"who": "narrator", "text": "Bu parayı ipe bağladım", "act": "laugh"}, {"who": "narrator", "text": "Şimdi buraya atacağım", "look": "slot", "act": "point"}]}] * 4}


class Paint(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.public, self.asked = self.dir / "public", []
        self.public.mkdir()

    def paint(self, prompt, _aspect, _say):
        from PIL import Image
        self.asked.append(prompt)
        out = self.dir / f"p{len(self.asked)}.png"
        if "Character sheet" in prompt:
            return sheet(out), ""
        Image.new("RGB", (90, 160), (90, 40, 20)).save(out)
        return out, ""

    @staticmethod
    def see(_pic, _prompt):
        return {"wrong": "", "places": [{"name": "slot", "box": [300, 600, 400, 700]}, {"name": "something else", "box": [0, 0, 9, 9]}]}

    def film(self):
        f = yf.fit(PAINTED, "cizgi_sinema")
        for i, sc in enumerate(f["scenes"]):
            sc["draw"] += f" number {i}"
        return f

    def test_the_figure_is_cut_out(self):
        from PIL import Image
        got = yp.cut_out(sheet(self.dir / "s.png"), self.public)
        self.assertEqual(sorted(got), sorted(yp.POSES))
        with Image.open(self.public / got["talk"]) as im:
            self.assertEqual((im.mode, im.getpixel((0, 0))[3], im.getpixel((im.width // 2, im.height // 2))[3]), ("RGBA", 0, 255))
        self.assertEqual(yp.cut_out(sheet(self.dir / "w.png", ground=(255, 255, 255)), self.public), {})     # no green, no figure
        self.assertEqual(yp.cut_out(sheet(self.dir / "f.png", figures=2), self.public), {})

    def test_painted_once_looked_at_and_the_camera_goes_there(self):
        film = self.film()
        yp.fill(film, self.public, self.dir, True, style="sinema", make=self.paint, see=self.see)
        sc = film["scenes"][0]
        self.assertEqual([m["text"] for m in sc["marks"]], ["Para deliği"])                      # what is not in the picture is not pointed at
        self.assertEqual((sc["hero"]["pose"], sc["lines"][1]["pose"]), ("talk", "point"))
        for sc in film["scenes"]:
            sc.update(dur=6.0)
            for i, x in enumerate(sc["lines"]):
                x.update({"from": 0.2 + i * 2.5, "dur": 2.3})
        yp.direct(film)
        cuts = film["scenes"][0]["cuts"]
        self.assertEqual((cuts[0]["from"], round(cuts[1]["x"], 2), cuts[1]["aside"]), (0.0, 0.65, True))
        self.assertAlmostEqual(cuts[-1]["from"] + cuts[-1]["dur"], 6.4)
        n = len(self.asked)
        yp.fill(self.film(), self.public, self.dir, True, style="sinema", make=self.paint, see=self.see)
        self.assertEqual((n, len(self.asked)), (5, 5))                                           # a resumed film paints nothing twice

    def test_a_wrong_picture_is_painted_once_more(self):
        said = []
        yp.fill(self.film(), self.public, self.dir, True, style="bilim3b", make=self.paint, see=lambda *_a: {"wrong": "two hearts", "places": []}, say=said.append)
        self.assertEqual(len(self.asked), 8)
        self.assertIn("two hearts", self.asked[1])
        self.assertTrue(any("izlerken bak" in s for s in said))

    def test_half_a_film_is_not_made(self):
        with self.assertRaises(yp.PaintError):
            yp.fill(self.film(), self.public, self.dir, True, style="sinema", make=lambda *_a: (None, "kota doldu"), see=self.see)

    def test_the_writer_is_told_how(self):
        for fmt, word in (("cizgi_sinema", '"hero": {"pose"'), ("ulkeler", '"pins"'), ("cizgi_film", "")):
            seen = []
            yf.ask_script("x", fmt, 50, True, kids=False, ask=lambda p: seen.append(p) or {})
            self.assertIn(word, seen[0])
            self.assertNotIn("%(more)s", seen[0])
        self.assertNotIn('"pins"', seen[0])


class Race(Kept):
    def lanes(self):
        return {A: {"topic": "ülkeler", "format": "ulkeler", "name": "Bir", "subscribers": 10}, B: {"topic": "makineler", "format": "cizgi_sinema", "name": "İki Kanal", "subscribers": 0}}

    def rows(self, views):
        def read(**_k):
            v = views[yc.channel_id()]
            return {"subscribers": 25, "videos": [{"title": f"f{i}", "views": n, "likes": 1, "privacy": "public", "at": "2099-01-01"} for i, n in enumerate(v)] + [{"title": "eski", "views": 10 ** 6, "likes": 0, "privacy": "public", "at": "2000-01-01"}]}
        return rc.look(self.lanes(), time.time() - 5 * 86400, read=read)

    def test_the_middle_decides_not_one_lucky_film(self):
        began = time.time() - 5 * 86400
        rows = self.rows({A: [10, 12, 9, 11, 90000], B: [400, 380, 420, 390, 410]})
        self.assertEqual((rows[0]["id"], rows[1]["grown"]), (B, 15))
        self.assertEqual(rc.verdict(rows, began)["winner"], B)
        self.assertEqual(rc.verdict(self.rows({A: [400] * 5, B: [380] * 5}), began)["winner"], "")
        early = rc.verdict(self.rows({A: [5, 5], B: [900] * 6}), began)
        self.assertEqual(early["winner"], "")
        self.assertIn("erken", early["text"])

    def test_started_with_one_yes_and_ended(self):
        from core import confirm
        from core.routines import desktop
        from core.trials.assistant import _Host, _engine
        eng, asked = _engine(self.dir, _Host()), []
        with mock.patch.object(desktop, "_engine", eng), mock.patch.object(ys, "_engine_first", lambda *_a: ""), mock.patch.object(confirm, "request", lambda *a: asked.append(a) or a[3]()), mock.patch.object(yc, "stats", lambda **_k: {"subscribers": 3}):
            self.assertIn("başka bir konu", ys.run({"action": "race", "lanes": "Bir = tarih = tarih; iki = tarih", "kids": False}))
            self.assertIn("çocuklar için mi", ys.run({"action": "race", "lanes": "Bir = tarih; iki = uzay"}))
            self.assertEqual(asked, [])
            self.assertIn("başladı", ys.run({"action": "race", "lanes": "Bir = ülkeler ve bayraklar = ülkeler; iki = makinelerin içi = çizgi adam", "kids": False}))
            rows = {r["options"]["channel_id"]: r for r in eng.list() if r.get("builtin") == "youtube_daily" and r["enabled"]}
            self.assertEqual({c: r["options"]["format"] for c, r in rows.items()}, {A: "ulkeler", B: "cizgi_sinema"})
            self.assertEqual(len({r["trigger"]["rule"]["time"] for r in rows.values()}), 2)
            self.assertIn("devam ediyoruz", ys.run({"action": "race_end", "channel": "iki"}))
            self.assertEqual([r["options"]["channel_id"] for r in eng.list() if r.get("builtin") == "youtube_daily" and r["enabled"]], [B])
        self.assertEqual((yc.channel_id(), ys._book()["race"]), (B, {}))


class OfAChannel(Kept):
    def test_a_channel_is_known_by_its_name(self):
        for said, want in (("https://www.youtube.com/@CountriqTR/shorts", "@CountriqTR"), ("@nitraeditz", "@nitraeditz"), ("https://youtube.com/channel/" + A, A), ("https://youtu.be/abcdefghij1", ""), ("mail@site.com", "")):
            self.assertEqual(yw.channel_name_in(said), want)

    def test_its_best_films_are_taken(self):
        def call(_m, path, params=None, **_k):
            if path == "channels":
                return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}]}
            if path == "playlistItems":
                return {"items": [{"contentDetails": {"videoId": f"aaaaaaaaaa{i}"}} for i in range(3)]}
            return {"items": [{"id": v, "snippet": {"title": v, "publishedAt": "2026-12-01T00:00:00Z"}, "statistics": {"viewCount": str(100 * int(v[-1]))}, "contentDetails": {"duration": "PT40S"}, "status": {"privacyStatus": "public"}} for v in params["id"].split(",")]}
        with mock.patch.object(yc, "_call", call):
            self.assertEqual([f["views"] for f in yw.of_channel("@x")], [200, 100, 0])
        with mock.patch.object(yc, "_call", lambda *_a, **_k: {}), self.assertRaises(yw.WatchError):
            yw.of_channel("@yok")


if __name__ == "__main__":
    unittest.main()
