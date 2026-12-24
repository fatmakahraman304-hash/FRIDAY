"""The phone, the voice and a background job may add to the same record at the same moment: every entry stays, none runs twice."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from core import adb_control, image_studio, meeting, screen_agent, sentinel, statefile, whatsapp_contacts
from plugins import screen_time, smart_home, wake_lan
from plugins import _pc_kit as kit


def together(do, n: int) -> None:
    gate, failed = threading.Barrier(n), []

    def one(i):
        gate.wait(10)
        try:
            do(i)
        except Exception as exc:
            failed.append(exc)
    threads = [threading.Thread(target=one, args=(i,), daemon=True) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    if failed:
        raise failed[0]


class NothingLostAtOnce(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.addCleanup(sys.setswitchinterval, sys.getswitchinterval())
        sys.setswitchinterval(1e-5)

    def swap(self, where, name, value):
        patch = mock.patch.object(where, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def test_meeting_lines(self):
        self.swap(meeting, "_path", lambda: self.dir / "m.json")
        meeting.begin("deneme")
        together(lambda i: meeting.heard(f"satır {i}"), 20)
        self.assertEqual(len(meeting.load()["lines"]), 20)

    def test_site_notes_of_the_same_second(self):
        from memory import memory_manager as mm
        from plugins import site_diary
        for name in ("MEMORY_PATH", "BACKUP_PATH", "ARCHIVE_PATH", "_LEGACY_MEMORY_PATH"):
            self.swap(mm, name, self.dir / f"{name}.json")
        together(lambda i: site_diary.run({"action": "add", "project": "Yalı", "text": f"not {i}"}), 12)
        kept = [k for k in mm.load_memory()["notes"] if k.startswith("şantiye")]
        self.assertEqual(len(kept), 12)

    def test_a_sentence_written_while_the_summary_is_made_stays(self):
        self.swap(meeting, "_path", lambda: self.dir / "m.json")
        self.swap(meeting, "write_docx", lambda data, folder: self.dir / "x.docx")

        def slow(data):
            meeting.heard("son cümle")
            return {}
        self.swap(meeting, "summarise", slow)
        meeting.begin("deneme")
        meeting.heard("ilk cümle")
        meeting.finish(self.dir)
        self.assertEqual([x[1] for x in meeting.load()["lines"]], ["ilk cümle", "son cümle"])

    def test_events_people_pictures_devices(self):
        self.swap(sentinel, "RECENT_PATH", self.dir / "r.json")
        together(lambda i: sentinel.remember("dosya", str(i)), 15)
        self.assertEqual(len(statefile.read(self.dir / "r.json", [])), 15)
        self.swap(whatsapp_contacts, "FILE", self.dir / "c.json")
        together(lambda i: whatsapp_contacts._store([{"name": f"Kişi {i}", "phone": f"+90555000{i:04d}", "saved": True}]), 15)
        self.assertEqual(len(whatsapp_contacts.load()["people"]), 15)
        self.swap(image_studio, "_STATE", self.dir / "i.json")
        together(lambda i: image_studio._remember(self.dir / f"{i}.png", "resim"), 15)
        self.assertEqual(len(image_studio._state()["history"]), 15)
        self.swap(adb_control, "_STATE", self.dir / "a.json")
        self.swap(adb_control, "connect", lambda ip: (True, ""))
        self.swap(adb_control, "_run", lambda *a, **k: (0, ""))
        together(lambda i: adb_control.learn(f"cihaz{i}", f"192.168.1.{i + 10}"), 8)
        self.assertEqual(len(adb_control._load()["devices"]), 8)

    def test_recipes(self):
        path = self.dir / "recipes.json"
        together(lambda i: screen_agent.save_shown(f"iş {i}", "app", [], path), 10)
        self.assertEqual(len(screen_agent.load_recipes(path)), 10)

    def test_computers_to_wake(self):
        self.swap(kit, "DATA", self.dir)
        together(lambda i: wake_lan.run({"action": "save", "name": f"pc{i}", "mac": f"AA:BB:CC:DD:EE:{i:02X}"}), 10)
        self.assertEqual(len(kit.load("pc_extras.json")["wol"]), 10)

    def test_delayed_home_commands_are_neither_lost_nor_run_twice(self):
        self.swap(smart_home, "_timers_path", lambda: self.dir / "t.json")
        self.swap(smart_home, "_cfg", lambda: {"url": "http://x", "token": "t"})
        real, ran = smart_home._run, []
        smart_home._save_timers([{"at": 1000.0 + i, "params": {"action": "on", "target": f"eski{i}"}} for i in range(10)])
        self.swap(smart_home, "run", lambda p, *a, **k: ran.append(p["target"]) or "ok")

        def do(i):
            if i % 2:
                real({"action": "on", "target": f"yeni{i}", "after_minutes": 60})
            else:
                smart_home.run_due_timers(now=1100.0)
        together(do, 20)
        self.assertEqual(sorted(ran), sorted(f"eski{i}" for i in range(10)))
        self.assertEqual(len(smart_home._load_timers()), 10)

    def test_screen_time_off_and_on_again_counts_once(self):
        self.swap(kit, "DATA", self.dir)
        self.swap(screen_time, "STEP", 0.05)
        self.swap(screen_time, "_state", {"on": False})
        self.swap(screen_time, "_idle_seconds", lambda: 0)
        counters = set()
        self.swap(screen_time, "_active_app", lambda: counters.add(threading.get_ident()) or "app.exe")
        screen_time.run({"action": "start"})
        screen_time.run({"action": "stop"})
        screen_time.run({"action": "start"})
        threading.Event().wait(0.2)                              # the first one has woken up and seen that it is replaced
        counters.clear()
        threading.Event().wait(0.4)
        screen_time.run({"action": "stop"})
        threading.Event().wait(0.2)
        self.assertEqual(len(counters), 1)

    def test_one_change_inside_another_does_not_lock_up(self):
        with statefile.changing(self.dir / "x.json"), statefile.changing(str(self.dir / "x.json")):
            self.assertTrue(statefile.write(self.dir / "x.json", {"a": 1}))


if __name__ == "__main__":
    unittest.main()
