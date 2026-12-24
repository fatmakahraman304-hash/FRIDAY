"""Saved data that is not as it should be: an older version, a hand edit, another device, half a disk. One odd row
must not close the whole list, and no tool may answer with a Python error."""
import copy
import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import statefile, sync_hub
from core.statefile import Maybe, Must, fit

BAD = (None, "x", "", 5, -1, 1e308, True, [], {}, [None], [5], {"a": None})
ERROR = re.compile(r"has no attribute|not subscriptable|unsupported operand|indices must be|is not iterable|invalid literal|could not convert|not supported between|"
                   r"argument must be|unhashable|must be str|NoneType|can only concat|out of range|: '\w+'$")


def _places(value, at=()):
    if at:
        yield at
    rows = value.items() if isinstance(value, dict) else enumerate(value[:2]) if isinstance(value, list) else ()
    for key, inner in rows:
        yield from _places(inner, (*at, key))


def _with(value, at, new):
    value = copy.deepcopy(value)
    inner = value
    for key in at[:-1]:
        inner = inner[key]
    if new is _with:
        del inner[at[-1]]
    else:
        inner[at[-1]] = new
    return value


def odd(value):
    for at in _places(value):
        for new in (*BAD, _with):
            yield at, _with(value, at, new)


def saved():
    from core import coding_router, expenses, flashcards, folder_backup, gemini_web, habit_log, mcp_client, meeting, page_watch, quiet, sources, timers, web_chats, whatsapp_contacts
    from plugins import _pc_kit, focus_mode, screen_time, smart_home, wake_lan
    now, day = time.time(), "2026-12-24"
    return {
        "timers": ([{"name": "çay", "end": now + 900, "length": 900.0}], timers.load, lambda: timers.take_due(now)),
        "expenses": ({"items": [{"id": "a", "day": day, "kurus": 12500, "currency": "TRY", "what": "çelik", "category": "Malzeme", "project": "Villa"}], "limits": {"Yemek": 500}},
                     expenses.load, lambda: expenses.totals(expenses.pick(expenses.load()["items"], "2026-12"))),
        "habits": ([{"name": "Eskiz", "week": 5, "days": [day]}], habit_log.load, lambda: [habit_log.line(h, habit_log._day(day)) for h in habit_log.load()]),
        "cards": ({"Statik": [{"id": "a", "q": "M?", "a": "K", "note": "", "box": 1, "due": day, "seen": 1, "wrong": 0}]}, flashcards.load,
                  lambda: [flashcards.due(c, habit_log._day(day)) for c in flashcards.load().values()]),
        "sources": ({"Tez": [{"kind": "book", "title": "Yapı", "authors": [{"family": "Çelik", "given": "Ayşe Işıl"}], "editors": [], "year": 2020, "publisher": "YEM", "id": "b"}]},
                    sources.load, lambda: [sources.plain(sources.entry(s)) for v in sources.load().values() for s in v]),
        "meeting": ({"name": "V", "start": now, "lines": [["14:40", "Tamam"]], "done": True, "file": "a.docx", "result": {
            "title": "V", "summary": "K", "questions": ["Kim?"], "decisions": [{"text": "Ahşap", "quote": "q", "who": "", "due": ""}],
            "tasks": [{"text": "Hesap", "quote": "q", "who": "M", "due": "2027-01-02"}]}}, meeting.load,
            lambda: (meeting.transcript(meeting.load()), meeting.as_text(meeting.load()["result"]) if meeting.load().get("result") else "")),
        "pages": ([{"url": "https://a.test", "name": "B", "about": "fiyat", "hours": 3.0, "below": 5.0, "fails": 0, "checked": now, "seen": ["a"], "last": ["b"]}], page_watch.load,
                  lambda: (page_watch.due(now), [page_watch.compare(w, "fiyat 3 TL burada yazıyor") for w in page_watch.load()])),
        "quiet": ({"since": now, "until": now + 900, "open": False, "reason": "film", "listen": True}, quiet.state, quiet.describe),
        "backup": ([{"folder": "/x/Villa", "to": "", "tried": now, "failed": "y"}], folder_backup.watched, lambda: folder_backup.due(now)),
        "contacts": ({"people": [{"name": "Ahmet Örnek", "phone": "905330000001", "saved": True}], "groups": ["Şantiye"], "at": now}, whatsapp_contacts.load,
                     lambda: (whatsapp_contacts.find("ahmet"), whatsapp_contacts.summary(), whatsapp_contacts.listing())),
        "servers": ({"h": {"spec": {"command": "py", "args": ["a"], "env": []}, "added": now, "tools": {"t": {"mark": "m", "description": "d", "schema": {}, "trusted": False}}}},
                    mcp_client.load, lambda: [mcp_client.shown(v["spec"]) for v in mcp_client.load().values()]),
        "accounts": ({"enabled": True, "accounts": [0, 1], "current": 0, "resting": {"0": now + 9}}, gemini_web.settings, gemini_web.summary),
        "chats": ({"claude": {"last": "https://c", "rest_until": now + 9}}, web_chats._load, lambda: (web_chats.summary(), web_chats.stand_in("chatgpt"))),
        "coders": ({"codex": {"until": now + 9, "why": "429"}}, coding_router._load, lambda: coding_router.resting("codex")),
        "focus.json": ({"phases": [{"at": now + 9, "text": "Mola."}], "shared": ["a"], "task": "C", "log": [{"start": now, "end": now + 9, "task": ""}]},
                       lambda: _pc_kit.load("focus.json"), lambda: focus_mode.status_text(_pc_kit.load("focus.json"), now)),
        "pc_extras.json": ({"wol": {"ofis": "AA:BB:CC:DD:EE:FF"}, "screen_time": False}, lambda: _pc_kit.load("pc_extras.json"), lambda: wake_lan.run({"action": "list"})),
        "screen_time.json": ({time.strftime("%Y-%m-%d"): {"Blender": 5400}}, lambda: _pc_kit.load("screen_time.json"),
                             lambda: screen_time.report_text(_pc_kit.load("screen_time.json"), "week")),
        "home": ([{"at": now + 900, "params": {"action": "off", "target": "salon"}}], smart_home._load_timers, lambda: smart_home.run({"action": "timers"})),
    }


class Forms(unittest.TestCase):
    def test_what_fits_stays_as_it_is(self):
        like = {"items": [{"day": Must(""), "n": Must(0), "what": "?"}], "limits": {"*": 0}, "seen": Maybe([""])}
        good = {"items": [{"day": "a", "n": 3, "what": "b", "own": [1, {"x": None}]}], "limits": {"a": 5}, "else": None}
        self.assertEqual(fit(good, like), good)
        self.assertEqual(fit({"items": [{"day": "a", "n": "12"}, {"day": "", "n": 1}, {"n": 1}, "x", {"day": "b", "n": None}], "limits": [], "seen": 5}, like),
                         {"items": [{"day": "a", "n": 12, "what": "?"}], "limits": {}})
        self.assertEqual(fit(None, like), {"items": [], "limits": {}})

    def test_a_missing_thing_is_not_a_zero(self):
        self.assertEqual(fit({"battery": None}, {"battery": Maybe(0.0)}), {})
        self.assertEqual(fit({"on": "evet"}, {"on": True}), {"on": True})
        self.assertEqual(fit({"at": True, "to": 1e308}, {"at": 0.0, "to": 7.0}), {"at": 0.0, "to": 7.0})

    def test_the_file_keeps_its_good_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.json"
            path.write_text(json.dumps([{"n": 1}, {"n": "x"}, 5, {"n": 2}]), encoding="utf-8")
            with mock.patch("builtins.print") as said:
                self.assertEqual(statefile.read(path, [], [{"n": Must(0)}]), [{"n": 1}, {"n": 2}])
            self.assertIn("2 kayıt okunamadı", said.call_args[0][0])


class EveryList(unittest.TestCase):
    def test_no_odd_field_stops_a_list(self):
        for name, (value, load, use) in saved().items():
            state = {}

            def read(_path, default, like=None):
                now = state["v"] if isinstance(state["v"], type(default)) else default
                return copy.deepcopy(now) if like is None else fit(now, like)
            with self.subTest(name), mock.patch.object(statefile, "read", read), mock.patch.object(statefile, "write", lambda *_a, **_k: True):
                state["v"] = value
                self.assertTrue(load(), f"{name}: sağlam kayıt okunmadı")
                use()
                for at, state["v"] in odd(value):
                    try:
                        said = str(use())
                    except Exception as exc:
                        self.fail(f"{name} {at}: {type(exc).__name__}: {exc}")
                    self.assertIsNone(ERROR.search(said), f"{name} {at}: {said[:200]}")


class OtherDevices(unittest.TestCase):
    """The shared memory: one odd line from one device used to stop the commands, the reminders and the heartbeat after it, at every look."""

    def test_the_exchange_goes_on(self):
        ago = lambda s: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - s))      # noqa: E731
        good = {"memory.json": {"notes": {"a": {"value": "b", "updated": ago(9)}}, "_deleted": {"notes/x": ago(3)}},
                "reminders.json": [{"id": "a-1", "text": "ilaç", "due": (time.time() + 3600) * 1000, "cancelled": ""}],
                "images.json": [{"id": "g", "prompt": "ev", "url": "https://x/y.png", "ts": ago(60)}],
                "device-tel.json": {"id": "tel", "name": "Telefon", "kind": "phone", "seen": ago(9), "active": True, "claim": ago(9), "battery": 12, "caps": ["mic"]},
                "push.json": {"publicKey": "p", "privateKey": "k"}, "recent.json": [{"ts": ago(20), "device": "Telefon", "role": "user", "text": "m", "sync_id": "q"}]}
        told, state = [], sync_hub._state
        with mock.patch.object(sync_hub, "settings", return_value={"github_token": "t", "gist_id": "g"}), mock.patch.object(sync_hub, "device_id", return_value="pc1"), \
                mock.patch.object(sync_hub, "_log", told.append), mock.patch.object(sync_hub, "push_to", return_value=True), mock.patch.object(sync_hub, "projects_summary", return_value=[]), \
                mock.patch.object(sync_hub, "_save_known"), mock.patch.object(sync_hub, "_merge_local_memory", lambda cloud: sync_hub.merge_memory({}, cloud)), \
                mock.patch.dict(state, clear=False):
            for name, value in good.items():
                for at, bad in odd(value):
                    wrote, got = [], []
                    state.update(pending=[], done=set(), etag="", last_memory=0.0, last_beat=0.0, last_projects=time.time(), turns=[], out_cmds=[], img_new=[], rem_new=[], journal=None,
                                 journal_required=False, inject=got.append, seen_turns=set(), known_devices={"tel": {}}, was_online=set(), rem_known=set(), apart_told=set(),
                                 recent=[], reminders=[], on_reminder=None, devices=[], gallery=[])
                    files = {k: json.dumps(bad if k == name else v) for k, v in good.items()} | {"inbox-pc1.json": json.dumps([{"id": "k1", "text": "merhaba", "from": "Telefon"}])}
                    with mock.patch.object(sync_hub, "read_gist", return_value=(files, "e", "")), mock.patch.object(sync_hub, "write_files", side_effect=lambda _t, _g, w: wrote.append(w) or True):
                        sync_hub._cycle_locked()
                    self.assertTrue(any("merhaba" in g for g in got), f"{name} {at}: komut alınmadı")
                    self.assertIn("device-pc1.json", wrote[0], f"{name} {at}: bu bilgisayar kendini bildirmedi")
                    sync_hub.status_report()
        self.assertEqual([t for t in told if ERROR.search(t)], [])

    def test_a_phone_that_was_just_spoken_to_keeps_the_voice(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        tel = fit({"id": "tel", "kind": "phone", "seen": now, "active": True, "claim": now}, sync_hub._DEVICE)
        self.assertEqual(sync_hub.voice_owner([tel, {"id": "pc1", "kind": "pc", "seen": now, "active": True}]), "tel")


if __name__ == "__main__":
    unittest.main()
