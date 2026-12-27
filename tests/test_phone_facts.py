"""web/facts.js says what the computer says: hours, work outside, gold, rates, what is near — the same data through both."""
import json
import shutil
import subprocess
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np

from core import around, hours, money, open_data

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
TODAY = date(2026, 12, 25)
ASKED = ["yarın öğlen", "cumartesi saat 15:00", "bu akşam", "yarın saat 3'te", "pazar sabahı", "tomorrow", "today", "saat 9:30", "bu hafta", "week", "", "3 gün", "cuma", "salı günü ikindi", "gece"]
KINDS = ["eczane", "en yakın eczaneye", "benzinci", "petrol", "yapı market", "hırdavatçı", "ATM", "ozalitçi", "kahve içecek yer", "uzay üssü", "otobüs durağı"]


def sky(seed):
    rng = np.random.default_rng(seed)
    n = 24 * 7
    out = {"time": [(datetime.combine(TODAY, datetime.min.time()) + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00") for h in range(n)]}
    wet = np.repeat(rng.random(n // 6) < .25, 6)
    out["temperature_2m"] = np.round(8 + 10 * np.sin((np.arange(n) % 24 - 8) / 24 * 6.28) + rng.normal(0, 2, n) + rng.integers(-8, 9), 1).tolist()
    out["precipitation_probability"] = np.where(wet, rng.integers(35, 100, n), rng.integers(0, 45, n)).tolist()
    out["precipitation"] = np.round(np.where(wet, rng.random(n) * 3, 0), 1).tolist()
    out["weather_code"] = np.where(wet, 61, rng.integers(0, 4, n)).tolist()
    out["wind_speed_10m"] = np.round(rng.random(n) * 30, 1).tolist()
    out["wind_gusts_10m"] = np.round(rng.random(n) * 65, 1).tolist()
    out["relative_humidity_2m"] = rng.integers(40, 100, n).tolist()
    return {"hourly": out}


@unittest.skipUnless(NODE, "needs node")
class Same(unittest.TestCase):
    def node(self, code, data):
        js = f"const F=require({json.dumps(str(ROOT / 'web/facts.js'))}); const d=JSON.parse(require('fs').readFileSync(0,'utf8')); console.log(JSON.stringify((()=>{{{code}}})()));"
        r = subprocess.run([NODE, "-e", js], input=json.dumps(data), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        return json.loads(r.stdout)

    today_ms = int(datetime(TODAY.year, TODAY.month, TODAY.day, tzinfo=timezone.utc).timestamp() * 1000)

    def test_when(self):
        got = self.node("return d.said.map(s=>{const [a,b]=F.asked(s,d.today);return [a===null?null:F.iso(a),b]})", {"said": ASKED, "today": self.today_ms})
        want = [(d.isoformat() if d else None, list(s) if s else None) for d, s in (hours.asked(x, TODAY) for x in ASKED)]
        self.assertEqual([tuple(x) for x in got], want)

    def test_hours_and_work(self):
        for seed in range(6):
            js = sky(seed)
            got = self.node("const w=d.wmo,o=[];for(const [n,s] of [[0,null],[1,[11,14]],[2,[15,16]],[6,[18,22]]])o.push(F.told(d.js,'Mağusa',d.today+n*864e5,s,d.today,w));"
                            "for(const k of Object.keys(F.JOBS))o.push(F.work(d.js,'Mağusa',k,9,d.today));return o", {"js": js, "today": self.today_ms, "wmo": open_data.WMO})
            want = [hours.told(js, "Mağusa", TODAY + timedelta(days=n), s, TODAY) for n, s in ((0, None), (1, (11, 14)), (2, (15, 16)), (6, (18, 22)))]
            want += [hours.work(js, "Mağusa", k, (TODAY.isoformat(), 9), TODAY) for k in hours.JOBS]
            for g, w in zip(got, want, strict=True):
                self.assertEqual(g, w)

    def test_gold_and_rates(self):
        with mock.patch.object(open_data, "_get", lambda url, timeout=12: {"price": 3636.99} if "gold-api" in url else {"rates": {"TRY": 51.6}}):
            want = [money.metal(s, n) for s, n in (("gram altın", 1.0), ("çeyrek", 3.0), ("gümüş", 2.5), ("cumhuriyet altını", 1.0))]
        self.assertEqual(self.node("return [['gram altın',1],['çeyrek',3],['gümüş',2.5],['cumhuriyet altını',1]].map(([s,n])=>F.metal(s,n,'TRY',3636.99,51.6))", {}), want)
        rates = {"rates": {"2026-11-25": {"TRY": 50.1234}, "2026-12-10": {"TRY": 52.0}, "2026-12-24": {"TRY": 51.6}}}
        with mock.patch.object(open_data, "_get", lambda *_a, **_k: rates):
            self.assertEqual(self.node("return F.moved(d,'USD','TRY')", rates), money.moved("USD", "TRY", "ay", TODAY))
        self.assertEqual(self.node("return ['ay','3 ay','hafta','yıl','zıpzıp'].map(s=>F.since(s,d.today))", {"today": self.today_ms}), ["2026-11-25", "2026-09-26", "2026-12-18", "2025-12-25", None])

    def test_around(self):
        self.assertEqual(self.node("return d.map(F.kindOf)", KINDS), [around.kind_of(k) for k in KINDS])
        elements = [{"type": "node", "id": i, "lat": 35.12 + i * .004, "lon": 33.94 - i * .003, "tags": {"name": f"Yer {i}", "opening_hours": "08:00-19:00"} if i % 2 else {"addr:street": "İstiklal"}} for i in (5, 1, 3, 2)]
        with mock.patch.object(around, "_ask", lambda _q: {"elements": elements}):
            want = around.told("nalbur", around.nearby("nalbur", 35.12, 33.94), "Mağusa")
        got = self.node("return F.aroundTold('nalbur',F.around(d,'nalbur',35.12,33.94),'Mağusa')", {"elements": elements})
        self.assertEqual(got.replace("Nalbur / yapı market", "nalbur / yapı market"), want.replace("Nalbur / yapı market", "nalbur / yapı market"))


class Page(unittest.TestCase):
    def test_loaded_before_the_app_and_allowed_to_ask(self):
        page = (ROOT / "web/index.html").read_text(encoding="utf-8")
        self.assertLess(page.index("turkish.js"), page.index("facts.js"))
        self.assertLess(page.index("facts.js"), page.index('"app.js"'))
        for host in ("https://api.gold-api.com", "https://overpass-api.de", "https://nominatim.openstreetmap.org"):
            self.assertIn(host, page.split("connect-src")[1].split(";")[0])
        for name in ("sw.js", "denetim.html"):
            self.assertIn("'facts'", (ROOT / "web" / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
