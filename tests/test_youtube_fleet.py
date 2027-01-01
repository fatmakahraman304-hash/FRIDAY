"""A channel in every account, two Shorts a day on each, and what happens when something goes wrong on the way."""
from __future__ import annotations

import time
import unittest
from pathlib import Path
from unittest import mock

from core import confirm, video_studio as vs, youtube_brand as yb, youtube_channel as yc, youtube_film as yf, youtube_fleet as fl, youtube_open as yo
from core.routines import desktop
from plugins import youtube_studio as ys
from tests.test_youtube_channels import A, B, Kept

MAILS = ["ben@gmail.com", "iki@gmail.com", "uc@gmail.com", "dort@gmail.com"]
IDS = {m: "UC" + m[0] * 22 for m in MAILS}


class Times(unittest.TestCase):
    def test_slots(self):
        self.assertEqual(fl.slots(0), ["17:00", "20:00"])
        self.assertEqual(fl.slots(3), ["17:30", "20:30"])
        self.assertEqual((fl.slots(0, 1), fl.slots(1, 3)), (["17:00"], ["17:10", "18:40", "20:10"]))

    def test_a_film_opens_at_its_slot_or_two_hours_after_the_last(self):
        day = lambda h, m=0: time.mktime((2027, 1, 5, h, m, 0, 0, 0, -1))                                             # noqa: E731
        times = ["12:00", "19:00"]
        self.assertEqual([fl.opens_at(times, i, day(8)) for i in (0, 1)], [day(12), day(19)])
        self.assertEqual([fl.opens_at(times, i, day(15)) for i in (0, 1)], [0.0, day(19)])
        self.assertEqual([fl.opens_at(times, i, day(20)) for i in (0, 1)], [0.0, day(22)])
        self.assertEqual(fl.opens_at(times, 1, day(23)), 0.0)

    def test_reach(self):
        def fault(reason):
            class R:
                status_code = 403
                json = staticmethod(lambda: {"error": {"errors": [{"reason": reason}]}})
            return yc.ChannelError(yc._why(R))
        self.assertEqual([fl.reach(fault(r)) for r in ("quotaExceeded", "uploadLimitExceeded", "invalidTitle", "backendError", "bilinmeyen")], ["all", "channel", "film", "moment", "moment"])
        self.assertEqual(fl.reach(OSError()), "moment")
        for reason in fl.REACH:                                       # each is told in the owner's words where YouTube sends it for a film or a channel
            self.assertTrue(str(fault(reason)))


class Fleet(Kept):
    def setUp(self):
        super().setUp()
        from core.trials.assistant import _Host, _engine
        self.eng, self.asked, self.opened, self.leaves = _engine(self.dir, _Host()), [], [], []
        self.fail_open, self.fail_leave, self.pressed = {}, {}, False
        self.cfg["client_id"] = "x"

        def request(key, title, detail, run, **_k):
            self.asked.append((key, title, detail, run))
            return "[CONFIRMATION_PENDING]"

        def design(_w, **k):
            n = len(k["others"])
            return {"name": f"Kanal {n}", "handle": f"kanal{n}", "theme": f"konu {n}.", "format": "ulkeler", "kids": True, "slogan": "", "about": "", "keywords": [], "country": "TR"}

        def draw(_b, folder, **_k):
            folder.mkdir(parents=True, exist_ok=True)
            for f in ("profil.png", "banner.jpg"):
                (folder / f).write_bytes(b"x")
            return {"round": folder / "profil.png", "banner": folder / "banner.jpg"}

        def open_channel(account, brand, _pic, *_a):
            if self.fail_open.get(account):
                raise yo.PageError(self.fail_open[account])
            self.opened.append(account)
            return {"id": IDS[account], "name": brand["name"], "picture": True, "right": True}

        def sign_in(_open, expect="", account="", **_k):
            if self.fail_leave.get(account):
                raise yc.ChannelError(self.fail_leave[account])
            self.leaves.append(account)
            self.cfg["channels"] = {**self.cfg.get("channels", {}), expect: {"refresh_token": "r", "channel": account, "channel_id": expect, "uploads": "U"}}
            return account
        rows = [{"n": i, "email": m, "name": "", "inside": ["Eski"] if i == 2 else []} for i, m in enumerate(MAILS)]
        for p in (mock.patch.object(ys, "_engine_first", lambda *_a: ""), mock.patch.object(vs, "engine_ready", lambda: True), mock.patch.object(desktop, "_engine", self.eng), mock.patch.object(confirm, "request", request),
                  mock.patch.multiple(yo, look_in=lambda *_a: rows, open_channel=open_channel, was_pressed=lambda: self.pressed, put_away=lambda: None), mock.patch.multiple(yb, design=design, draw=draw), mock.patch.object(yc, "sign_in", sign_in), mock.patch.object(yc, "_http", mock.MagicMock()),
                  mock.patch.object(yc, "dress", lambda **_k: ["hakkında yazısı", "banner"])):
            p.start()
            self.addCleanup(p.stop)
        ys._tries.clear()
        ys._wait.clear()

    def wait(self, what):
        end = time.monotonic() + 15
        while not what() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(what())

    def begin(self):
        self.assertIn("[STARTED]", ys.run({"action": "open_all"}))
        self.wait(lambda: self.asked)
        self.over()
        self.asked[0][3]()
        self.over()

    def daily_of(self, cid):
        return next((r for r in self.eng.list() if (r.get("options") or {}).get("channel_id") == cid), None)

    def test_one_yes_opens_all_but_his_own(self):
        self.begin()
        self.assertEqual((self.opened, self.leaves), (MAILS[1:], MAILS[1:]))
        self.assertEqual(len(self.asked), 1)
        for m in MAILS[1:]:
            self.assertIn(m, self.asked[0][2])
            o = self.daily_of(IDS[m])["options"]
            self.assertEqual((o["per_day"], o["shorts"], o["kids"], o["privacy"], len(o["slots"])), (2, True, True, "public", 2))
        self.assertIn("Dokunulmayan kendi hesabın: ben@gmail.com", self.asked[0][2])
        self.assertIn("hesapta zaten: Eski; dokunulmaz", self.asked[0][2])
        self.assertEqual(len({ys._book()["plans"][IDS[m]]["theme"] for m in MAILS[1:]}), 3)
        self.assertEqual(yc.channel_id(), A)                           # the channel he had chosen stays chosen
        ys.run({"action": "open_all", "fresh": True})
        self.over()
        self.assertIn("hesap yok", ys._job["note"])

    def test_one_that_fails_does_not_stop_the_next_and_is_gone_on_with(self):
        self.fail_open["iki@gmail.com"] = "YouTube telefonla doğrulama istiyor"
        self.begin()
        self.assertEqual(self.opened, MAILS[2:])
        self.assertIn("2/3 hesapta kanal hazır", ys._job["note"])
        self.assertIn("telefonla", ys._job["note"])
        self.fail_open.clear()
        self.assertIn("1 hesap kaldı", ys.run({"action": "open_all"}))
        self.over()
        self.assertEqual((self.opened, len(self.asked)), ([*MAILS[2:], "iki@gmail.com"], 1))

    def test_two_failures_in_a_row_stop_it(self):
        self.fail_open.update({m: "Chrome penceresi kapandı" for m in MAILS})
        self.begin()
        self.assertIn("arka arkaya", ys._job["note"])
        self.assertEqual([x["state"] for x in ys._book()["batch"]["rows"]], ["planned"] * 3)

    def test_nothing_is_opened_twice(self):
        """'Oluştur' was pressed and the end not seen: the next start looks for the channel first."""
        self.fail_open["iki@gmail.com"], self.pressed = "sayfa cevap vermedi", True
        self.begin()
        self.assertEqual(ys._book()["batch"]["rows"][0]["state"], "unsure")
        with mock.patch.object(yo, "find", lambda account, _n, *_a: IDS[account]):
            ys.run({"action": "open_all"})
            self.over()
        self.assertEqual((self.opened, self.leaves[-1], ys._book()["batch"]["rows"][0]["state"]), (MAILS[2:], "iki@gmail.com", "done"))

    def test_no_leave_is_asked_for_later_without_a_new_channel(self):
        self.fail_leave["uc@gmail.com"] = "Google sayfasında onay gelmedi"
        self.begin()
        row = next(c for r in ys._table() if r["account"] == "uc@gmail.com" for c in r["channels"] if c["opened"])
        self.assertEqual(fl.state(row), "açıldı, izin bekliyor")
        self.fail_leave.clear()
        ys.run({"action": "open_all"})
        self.over()
        self.assertEqual((self.opened, self.leaves[-1]), (MAILS[1:], "uc@gmail.com"))

    def test_two_a_day_on_every_connected_channel(self):
        ys._plan(A, {"name": "Bir", "theme": "ülkeler", "format": "ulkeler", "kids": True, "slogan": "", "about": "", "keywords": [], "country": "TR"}, "iki@gmail.com")
        ys.run({"action": "schedule"})
        self.assertIn("dışarıda kalan: İki Kanal", self.asked[0][2])
        self.assertIsNone(self.daily_of(A))                            # nothing before the yes
        self.assertIn("haftada 14", self.asked[0][3]())
        self.assertEqual((self.daily_of(A)["options"]["per_day"], self.daily_of(B)), (2, None))
        ys.run({"action": "schedule", "channel": "İki Kanal", "topic": "uzay", "kids": False})
        self.asked[1][3]()
        self.assertEqual((self.daily_of(B)["options"]["topic"], self.daily_of(B)["options"]["kids"]), ("uzay", False))
        self.assertEqual(len([r for r in self.eng.list() if r.get("builtin") == "youtube_daily"]), 2)
        self.assertIn("günde 2 Shorts (17:00, 20:00), bugün 0/2", ys.run({"action": "overview"}))

    def test_his_own_hours(self):
        plan = {"name": "Bir", "theme": "ülkeler", "format": "ulkeler", "kids": True, "slogan": "", "about": "", "keywords": [], "country": "TR"}
        ys._plan(A, plan, "iki@gmail.com")
        ys.run({"action": "schedule", "time": "18.30 ve 21:00"})
        self.assertIn("18:30, 21:00", self.asked[0][2])
        self.asked[0][3]()
        self.assertEqual(self.daily_of(A)["options"]["slots"], ["18:30", "21:00"])
        ys._shorts_every_day(self.eng, B, "İki", plan, 1, 2)           # one opened later keeps to them
        self.assertEqual(self.daily_of(B)["options"]["slots"], ["18:40", "21:10"])
        for bad in ("akşam", "17:00, 17:20", "03:00, 20:00", "18:00, 23:30"):
            self.assertNotIn("PENDING", ys.run({"action": "schedule", "time": bad}))
        self.assertEqual(len(self.asked), 1)

    # ── the day ──
    def day(self, sends, proof="yes", due=None, **more):
        """One moment of the routine; `sends`: what each upload does."""
        made, sent = [], []

        def make(_p, a, *_x):
            f = self.dir / f"film{len(made)}-{time.monotonic_ns()}"
            f.mkdir()
            (f / "video.mp4").write_bytes(b"x")
            film = {"folder": str(f), "title": f"Film {len(made)}", "description": "", "tags": [], "category": "24", "format": "ulkeler", "tall": True, "kids": True, "realistic": False, "at": time.time(), "id": "", "privacy": "", "sent": 0.0, "views": 0}
            made.append(a["topic"])
            ys._change(lambda b: b["films"].append(film))
            return film

        def send(_p, film, privacy, when=""):
            got = sends.pop(0) if sends else ""
            if got:
                raise got
            sent.append((film["title"], privacy, bool(when)))
            ys._mark(film["folder"], id="V" + film["title"], privacy=privacy, channel=yc.channel_id())
            return film["title"]
        opts = {"topic": "ülkeler", "format": "ulkeler", "kids": True, "shorts": True, "privacy": "public", "agreed": True, "channel_id": A, "per_day": 2, "slots": ["12:00", "19:00"], **more}
        with mock.patch.multiple(ys, _make=make, _send=send, _follow=lambda: None, _proof=lambda: proof, _learn=mock.Mock(side_effect=yc.ChannelError("yok"))), mock.patch.object(yf, "ideas", lambda *_a, **_k: ["bir", "iki", "üç"]), \
                mock.patch.object(fl, "opens_at", lambda _t, i, now=None: time.time() + 9000 if i else 0.0), mock.patch.object(fl, "due", due or (lambda *_a: True)):
            said = ys.daily(opts)
            self.over()
        return said, made, sent

    def test_two_films_one_now_one_later(self):
        _s, made, sent = self.day([])
        self.assertEqual((len(made), sent), (2, [("Film 0", "public", False), ("Film 1", "private", True)]))
        self.assertEqual(ys._book()["counts"][A][1], 2)
        self.assertEqual(self.day([])[0], "")                          # asked every ten minutes, it says nothing when all is done
        self.assertIn("zaten", self.day([], at_once=True)[0])

    def test_what_was_made_is_not_made_again(self):
        """The net went away while the second film was on its way: the next try sends that very film."""
        _s, made, sent = self.day([None, yc.ChannelError("YouTube'a ulaşılamadı")])
        self.assertEqual((len(made), len(sent), ys._book()["counts"][A][1]), (2, 1, 1))
        self.assertIn("ulaşılamadı", ys._book()["notes"][A])
        self.assertEqual(self.day([]), ("", [], []))                   # not again at once, but in half an hour
        ys._wait.clear()
        _s, made, sent = self.day([])
        self.assertEqual((made, [x[0] for x in sent]), ([], ["Film 1"]))
        self.assertNotIn(A, ys._book()["notes"])

    def test_a_film_youtube_refuses_is_not_sent_for_ever(self):
        self.day([yc.ChannelError(yc._said("YouTube başlığı kabul etmedi", "invalidTitle"))])
        ys._wait.clear()
        _s, made, sent = self.day([])
        self.assertEqual((len(made), len(sent)), (2, 2))

    def test_the_project_is_used_up_so_all_channels_wait(self):
        self.day([yc.ChannelError(yc._said("Kullanım hakkı doldu", "quotaExceeded"))])
        said, made, _sent = self.day([], channel_id=B)
        self.assertEqual((said, made), ("", []))
        self.assertIn("bekliyor", self.day([], channel_id=B, at_once=True)[0])

    def test_only_asked_for_films_are_never_sent_by_themselves(self):
        self.day([], ask=True)
        self.assertFalse([f for f in ys._book()["films"] if f["day"]])

    def test_the_clip_channel_is_gone(self):
        self.assertIn("kaldırıldı", ys.daily({"clipper": True, "agreed": True, "channel_id": A}))
        self.assertNotIn("clip_channel", ys.PLUGIN["description"] + str(ys.PLUGIN["parameters"]))
        self.assertFalse((Path(ys.__file__).parent.parent / "core" / "youtube_clipper.py").exists())

    def test_the_first_film_shows_whether_they_stay_public(self):
        """An unchecked Google project's films are locked as private for good: no second one goes out before the first has proved itself."""
        _s, _made, sent = self.day([], proof="first")
        self.assertEqual(sent[0][1:], ("public", False))
        said, made, sent = self.day([], proof="wait", channel_id=B)
        self.assertEqual((made, sent), ([], []))
        self.assertEqual(self.day([], channel_id=B)[0], "")            # nobody asks again before the hour is over
        ys._change(lambda b: b.update(halt={}))
        ys._wait.clear()
        _s, made, sent = self.day([], proof="no", channel_id=B)
        self.assertEqual((made, sent), ([], []))
        self.assertIn("denetim", ys._book()["notes"][B])
        self.assertIn("bekliyor", self.day([], channel_id=B, at_once=True)[0])

    def test_each_film_is_made_for_its_hour(self):
        """The first is due, the second not: one is made now, the other when its time comes, whoever asks in between."""
        first = lambda _t, i, *_a: i == 0                                                                              # noqa: E731
        self.assertEqual(len(self.day([], due=first)[1]), 1)
        self.assertEqual(self.day([], due=first), ("", [], []))
        self.assertEqual(len(self.day([])[1]), 1)
        self.assertEqual(ys._book()["counts"][A][1], 2)

    def test_due(self):
        day = lambda h, m=0: time.mktime((2027, 1, 5, h, m, 0, 0, 0, -1))                                             # noqa: E731
        times = ["13:00", "14:00"]
        self.assertEqual([fl.due(times, i, 3600, day(12, 30)) for i in (0, 1)], [True, False])
        self.assertEqual([fl.due(times, i, 3600, day(13, 7)) for i in (0, 1)], [True, True])
        self.assertEqual((fl.lead(1, 600), fl.lead(6, 1200), fl.lead(30, 1200)), (45 * 60, 15 * 60 + 7200, 4 * 3600))

    def test_set_up_after_the_hour_it_begins_the_same_day(self):
        """1.1.2027, 13:07, hours 13:00 and 14:00: nothing was made, the routine waited for the next morning."""
        from datetime import datetime
        from core.routines import rules
        plan = {"theme": "ülkeler", "format": "ulkeler", "kids": True}
        ys._shorts_every_day(self.eng, A, "Bir", plan, 0, 2, ("13:00", "14:00"))
        now = datetime(2027, 1, 1, 13, 7)
        self.assertEqual(rules.next_fire(self.daily_of(A)["trigger"]["rule"], now), datetime(2027, 1, 1, 13, 10))
        old = {"type": "time", "rule": {"type": "weekly", "time": "08:00", "days": [1, 2, 3, 4, 5, 6, 7]}}
        self.eng.update(self.daily_of(A)["id"], trigger=old)
        ys._table()                                                    # one from the version before is renewed by itself
        self.assertEqual(self.daily_of(A)["trigger"]["rule"]["type"], "interval")

    def test_now(self):
        self.assertIn("kurulu değil", ys.run({"action": "now"}))
        ys._shorts_every_day(self.eng, A, "Bir", {"theme": "ülkeler", "format": "ulkeler", "kids": True}, 0, 2)
        got = []
        with mock.patch.object(ys, "daily", lambda o, *_a: got.append(o) or "Bugünün YouTube videosu yapılıyor."):
            self.assertIn("doğrudan yüklenecek", ys.run({"action": "now"}))
        self.assertEqual((got[0]["at_once"], got[0]["channel_id"]), (True, A))

    # ── a channel deleted ──
    def two(self):
        ys._plan(A, {"name": "Bir", "theme": "ülkeler", "format": "ulkeler", "kids": True, "slogan": "", "about": "", "keywords": [], "country": "TR"}, "iki@gmail.com")
        self.cfg["channels"][A]["channel"] = self.cfg["channel"] = "Bir"
        ys._seen([{"n": 0, "email": "ben@gmail.com", "name": "", "inside": ["Benimki"]}, {"n": 1, "email": "iki@gmail.com", "name": "", "inside": ["Bir", "Eski"]}])
        ys._shorts_every_day(self.eng, A, "Bir", {"theme": "ülkeler", "format": "ulkeler", "kids": True}, 0, 2)

    def test_a_channel_is_deleted_by_the_owners_own_press(self):
        self.two()
        seen = []
        with mock.patch.object(yo, "leave", lambda cid, name, account, *_a: seen.append((cid, name, account, self.daily_of(A)["enabled"])) or cid), mock.patch.object(yc, "gone", lambda _c: True):
            ys.run({"action": "delete_channel", "channel": "bir", "account": "iki@gmail.com"})
            self.assertEqual(seen, [])                                 # nothing before the yes
            self.assertIn("geri getirilemez", self.asked[0][2])
            self.asked[0][3]()
            self.over()
        self.assertEqual(seen, [(A, "Bir", "iki@gmail.com", False)])   # its films were stopped first
        self.assertIsNone(self.daily_of(A))
        self.assertNotIn(A, [c["id"] for c in yc.channels()])
        self.assertIn(B, [c["id"] for c in yc.channels()])
        self.assertEqual(([c["name"] for r in ys._table() if r["account"] == "iki@gmail.com" for c in r["channels"]], A in ys._book()["plans"]), (["Eski"], False))

    def test_only_that_channel_loses_its_connection(self):
        """The job works for the chosen channel (A); deleting B once took A's key instead."""
        with yc.on(A):
            yc.drop(B)
        self.assertEqual(([c["id"] for c in yc.channels()], yc.channel_id()), ([A], A))
        yc.drop(A)
        self.assertEqual((yc.channels(), yc.connected()), ([], False))

    def test_not_deleted_leaves_all_as_it_was(self):
        self.two()
        with mock.patch.object(yo, "leave", side_effect=yo.PageError("sayfa açılmadı")):
            ys.run({"action": "delete_channel", "channel": "Bir"})
            self.asked[0][3]()
            self.over()
        self.assertTrue(self.daily_of(A)["enabled"])
        self.assertIn(A, [c["id"] for c in yc.channels()])

    def test_his_own_channel_is_not_deleted(self):
        self.two()
        self.assertIn("dokunmuyorum", ys.run({"action": "delete_channel", "channel": "Benimki"}))
        self.assertIn("kanal yok", ys.run({"action": "delete_channel", "channel": "Hiç"}))
        self.assertEqual(self.asked, [])

    def test_one_he_deleted_himself_leaves_the_list(self):
        self.two()
        rows = [{"n": 1, "email": "iki@gmail.com", "inside": ["Eski"]}]
        with mock.patch.object(yc, "gone", lambda _c: False):
            self.assertEqual(ys._prune(rows), [])                      # its page is still there: not sure, not touched
        with mock.patch.object(yc, "gone", lambda _c: True):
            self.assertEqual(ys._prune(rows), ["Bir"])
        self.assertIsNone(self.daily_of(A))

    def test_proof(self):
        def film(ago, privacy, at=None):
            ys._change(lambda b: b["films"].append({"folder": str(ago), "title": "F", "id": f"V{ago}", "channel": A, "opens": at or time.time() - ago, "privacy": "public"}))
            with mock.patch.object(yc, "state", lambda _v: {"privacy": privacy}):
                return ys._proof()
        self.assertEqual(ys._proof(), "first")
        self.assertEqual(film(600, "public"), "wait")
        self.assertEqual(film(1000, "private"), "no")
        ys._prove_again()
        self.assertEqual(ys._proof(), "first")                         # after Google's check it begins anew
        with mock.patch.object(time, "time", lambda now=time.time(): now + 9000):
            self.assertEqual(film(4000, "public"), "yes")
        self.assertEqual(ys._proof(), "yes")


if __name__ == "__main__":
    unittest.main()
