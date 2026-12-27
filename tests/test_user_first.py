"""FRIDAY thinks of the user: hand-ins, the site diary and the user's moment, the same on the laptop and on the phone."""
import json
import shutil
import subprocess
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from core import deadlines as dl
from core import site_diary as sd
from core import user_now

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
MEMORY = {"notes": {
    "teslim: Villa": {"value": "2026-12-30", "updated": "x"}, "teslim: Ruhsat": "05.01.2027", "teslim: bozuk": {"value": "yakında"},
    "teslim: Okul": {"value": "2026-02-30"}, "yapılacak: Statikçiyi ara": {"value": "açık"},
    "şantiye: 2026-12-21 09:05:00": {"value": "iş | Villa | Demir bağlandı"}, "şantiye: 2026-12-22 14:00:01": {"value": "sorun |  | Ölçü | tutmuyor"},
    "şantiye: 2026-12-22": {"value": "iş | Villa | saatsiz"}, "şantiye: 2026-12-22 15:00:00": {"value": "biçimsiz"}}}


class Days(unittest.TestCase):
    def test_dates_are_read_strictly(self):
        self.assertEqual(dl.parse_day("2026-12-30"), date(2026, 12, 30))
        self.assertEqual(dl.parse_day("5.1.2027"), date(2027, 1, 5))
        for bad in ("", None, "yarın", "2026-02-30", "30-12-2026", "2026-12-30 17:00"):
            self.assertIsNone(dl.parse_day(bad), bad)

    def test_order_and_words(self):
        self.assertEqual([n for n, _ in dl.entries(MEMORY)], ["Villa", "Ruhsat"])
        t = date(2026, 12, 22)
        self.assertEqual([dl.left(t + timedelta(days=n), t) for n in (0, 1, 8, -2)], ["bugün", "yarın", "8 gün kaldı", "2 gün geçti"])

    def test_plan_fits_before_the_day(self):
        t = date(2026, 12, 22)
        for n in range(3, 120):
            days = [d for _, d in dl.plan(t + timedelta(days=n), t)]
            self.assertEqual(days, sorted(days))
            self.assertTrue(t < days[0] and days[-1] < t + timedelta(days=n), n)
        self.assertEqual(dl.plan(t + timedelta(days=2), t), [])

    def test_each_warning_is_given_once(self):
        told, said = {}, []
        for n in range(12):
            now = datetime(2026, 12, 20, 9) + timedelta(days=n)
            for _ in range(3):
                hit = dl.warning({"notes": {"teslim: Villa": {"value": "2026-12-30"}}}, now, told)
                if hit:
                    told[hit[0]] = (hit[2] - now.date()).days
                    said.append(told[hit[0]])
        self.assertEqual(said, [7, 3, 1, 0])


class OneWarningBetweenTheDevices(unittest.TestCase):
    def test_what_the_phone_said_the_laptop_does_not_repeat(self):
        notes = {"teslim: Villa": {"value": "2026-12-30"}}
        now = datetime(2026, 12, 27, 10)
        self.assertEqual(dl.warning({"notes": notes}, now, dl.told({"notes": notes}))[0], "Villa|2026-12-30")
        notes["teslim haberi: Villa|2026-12-30"] = {"value": "3"}
        self.assertIsNone(dl.warning({"notes": notes}, now, dl.told({"notes": notes})))
        self.assertIsNotNone(dl.warning({"notes": notes}, now + timedelta(days=2), dl.told({"notes": notes})))
        self.assertEqual([n for n, _ in dl.entries({"notes": notes})], ["Villa"])

    @unittest.skipUnless(NODE, "node not installed")
    def test_the_phone_decides_the_same(self):
        cases = [(n, said) for n in range(-2, 10) for said in (None, "7", "3", "1", "0", "bozuk")]
        js = ("const p=require(process.argv[1]),t=p.parseDay('2026-12-22');console.log(JSON.stringify(JSON.parse(process.argv[2]).map(([n,s])=>{"
              "const d=new Date(t+n*864e5).toISOString().slice(0,10),notes={['teslim: V']:{value:d}};if(s)notes['teslim haberi: V|'+d]={value:s};return !!p.dueWarning({notes},t)})))")
        r = subprocess.run([NODE, "-e", js, str(ROOT / "web" / "plan.js"), json.dumps(cases)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        want = []
        for n, said in cases:
            d = (date(2026, 12, 22) + timedelta(days=n)).isoformat()
            m = {"notes": {"teslim: V": {"value": d}, **({f"teslim haberi: V|{d}": {"value": said}} if said else {})}}
            want.append(bool(dl.warning(m, datetime(2026, 12, 22, 10), dl.told(m))))
        self.assertEqual(json.loads(r.stdout), want)


class Diary(unittest.TestCase):
    def test_shape_survives_odd_text(self):
        v = sd.value_for("  duvar | kapı\n ölçü ", "SORUN", "A | B")
        self.assertEqual(v, "sorun | A / B | duvar / kapı ölçü")
        self.assertTrue(sd.value_for("x", "bilinmeyen").startswith("iş |"))
        rows = sd.entries(MEMORY)
        self.assertEqual([(r["kind"], r["project"], r["text"]) for r in rows], [("iş", "Villa", "Demir bağlandı"), ("sorun", "", "Ölçü | tutmuyor")])
        self.assertEqual(len(sd.entries(MEMORY, since="2026-12-22")), 1)


class RecordsDoNotCrowdOutThePerson(unittest.TestCase):
    """A hundred site notes and rooms must not push who the user is out of the conversation."""

    MANY = {"identity": {"name": {"value": "Murat", "updated": "2026-01-01T00:00:00Z"}}, "relationships": {"kardes": {"value": "Elif", "updated": "2026-01-02T00:00:00Z"}},
            "notes": {f"{p}{i:03}": {"value": "iş | Villa | uzun bir şantiye notu", "updated": "2026-12-22T00:00:00Z"} for p in ("şantiye: ", "ölçü: Ev / ", "teslim: ") for i in range(60)}}

    def test_on_the_laptop(self):
        from memory import memory_manager as mm
        text = mm.format_memory_for_prompt(self.MANY)
        self.assertIn("Elif", text)
        self.assertNotIn("şantiye notu", text)
        self.assertNotIn("Teslim: 0", text)

    @unittest.skipUnless(NODE, "node not installed")
    def test_on_the_phone(self):
        page = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        part = page[page.index("  const CATS = "):page.index("  function mergeMemory(")] + page[page.index("  // lists with a tool of their own"):page.index("  // how the user wants FRIDAY to behave")]
        js = "let memory=JSON.parse(process.argv[1]);" + part + "console.log(memoryText())"
        r = subprocess.run([NODE, "-e", js, json.dumps(self.MANY)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Murat", r.stdout)
        self.assertIn("Elif", r.stdout)
        self.assertNotIn("şantiye notu", r.stdout)


@unittest.skipUnless(NODE, "node not installed")
class PhoneKeepsItsWord(unittest.TestCase):
    def test_what_was_changed_and_taken_off_in_one_second_stays_off_and_what_is_put_back_stays(self):
        page = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        part = page[page.index("  const CATS = "):page.index("  // lists with a tool of their own")]
        js = ("let memory={notes:{fatura:{value:'açık',updated:'2026-12-27T10:00:00Z'}}};" + part +
              "for(let i=0;i<3;i++)memory.notes.fatura={value:'önemli '+i,updated:laterThan(memory.notes.fatura)};"
              "const cloud=JSON.parse(JSON.stringify(memory));forgetKey('notes','fatura');memory=mergeMemory(cloud,memory);const off=!('fatura' in memory.notes);"
              "memory.notes.fatura={value:'yeniden',updated:newStamp('notes','fatura')};memory=mergeMemory(cloud,memory);"
              "console.log(JSON.stringify([off,memory.notes.fatura&&memory.notes.fatura.value]))")
        r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.stdout.strip(), '[true,"yeniden"]', r.stderr)


@unittest.skipUnless(NODE, "node not installed")
class PhoneSaysTheSame(unittest.TestCase):
    def test_same_answers(self):
        js = ("const p=require(process.argv[1]),m=JSON.parse(process.argv[2]),t=p.parseDay('2026-12-22'),now=new Date(2026,11,22,21,30),o=[];"
              "const iso=x=>new Date(x).toISOString().slice(0,10);"
              "console.log(JSON.stringify({dues:p.dues(m).map(([n,d])=>[n,iso(d),p.left(d,t),p.sayDay(d)]),"
              "plans:[3,8,20,61].map(n=>p.planOf(t+n*864e5,t).map(([s,d])=>[s,iso(d)])),"
              "bad:['','yarın','2026-02-30','30-12-2026'].map(p.parseDay),"
              "value:p.siteValue('  duvar | kapı\\n ölçü ','SORUN','A | B'),long:p.siteValue('ş😀'.repeat(400),'','').length,key:p.siteKey(new Date(2026,0,5,7,8,9)),"
              "rows:p.siteRows(m),text:p.siteText(p.siteRows(m)),"
              "now:p.nowFacts(m,now,{lastSpoke:+now-864e5*3,reminders:[{due:+now+36e5,text:'Belediye'},{due:+now+72e5,text:'x',cancelled:true}]}),rule:p.RULE}))")
        r = subprocess.run([NODE, "-e", js, str(ROOT / "web" / "plan.js"), json.dumps(MEMORY)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        got, t = json.loads(r.stdout), date(2026, 12, 22)
        self.assertEqual(got["dues"], [[n, d.isoformat(), dl.left(d, t), dl.say_day(d)] for n, d in dl.entries(MEMORY)])
        self.assertEqual(got["plans"], [[[s, d.isoformat()] for s, d in dl.plan(t + timedelta(days=n), t)] for n in (3, 8, 20, 61)])
        self.assertEqual(got["bad"], [None] * 4)
        self.assertEqual(got["value"], sd.value_for("  duvar | kapı\n ölçü ", "SORUN", "A | B"))
        self.assertEqual(got["key"], sd.key_for(datetime(2026, 1, 5, 7, 8, 9)))
        self.assertEqual(got["rows"], sd.entries(MEMORY))
        self.assertEqual(got["text"], sd.as_text(sd.entries(MEMORY)))
        now = datetime(2026, 12, 22, 21, 30)
        self.assertEqual(got["now"], user_now.facts(MEMORY, now, last_spoke=now.timestamp() - 3 * 86400, reminders=[
            {"due": (now.timestamp() + 3600) * 1000, "text": "Belediye"}, {"due": (now.timestamp() + 7200) * 1000, "text": "x", "cancelled": True}]))
        self.assertEqual(got["rule"], user_now.RULE)


if __name__ == "__main__":
    unittest.main()
