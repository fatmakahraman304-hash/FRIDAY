"""Everything of FRIDAY's in ~/FRIDAY: each older folder is moved whole or left whole, and old paths keep working."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import identity, one_home


class OneHome(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve() / "kullanici"
        self.base = self.home / ("AppData/Local" if os.name == "nt" else ".local/share")
        self.base.mkdir(parents=True)
        self.enterContext(mock.patch.object(Path, "home", return_value=self.home))
        self.enterContext(mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.base), "XDG_DATA_HOME": str(self.base)}))
        for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            self.enterContext(mock.patch.dict(os.environ, {k: ""}))

    def put(self, *files):
        for name in files:
            p = self.home / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(name, encoding="utf-8")

    def shown(self):
        """What stands in the user folder and is no link."""
        return sorted(p.relative_to(self.home).as_posix() for p in self.home.rglob("*") if p.is_file() and not any(identity.linked(q) for q in p.parents))

    OLD = {"veri": "{base}/AetherMurat/hafiza.db", "hatirlaticilar": ".aether/reminders/a.py", "eklentiler": ".friday/user_plugins/x.py", "gelistirme": "AetherDevelopment/Murat/main.py",
           "imza": "FRIDAY-imza/anahtar.p12", "kod-ajani": "{base}/FRIDAY-KodAjani/sohbetler/1.json", "kayitlar": "{base}/Aether/logs/restart.log"}

    def old(self, name):
        return self.OLD[name].format(base=self.base.relative_to(self.home).as_posix())

    def test_ten_places_become_one(self):
        self.put(*(self.old(n) for n in self.OLD), "Documents/FRIDAY/Oyunlar/yilan/index.html", "Documents/FRIDAY/YouTube/film.mp4", "Pictures/FRIDAY/kedi.png",
                 "Desktop/AetherProjects/site/a.txt", "FRIDAY/Blender/ev.blend", "Documents/tez.docx")
        self.assertEqual(len(one_home.gather()), 10)
        self.assertEqual(self.shown(), sorted([
            "Documents/tez.docx", "FRIDAY/.sistem/tasindi.json", "FRIDAY/NE NEREDE.txt", "FRIDAY/Blender/ev.blend", "FRIDAY/Oyunlar/yilan/index.html", "FRIDAY/YouTube/film.mp4",
            "FRIDAY/Resimler/kedi.png", "FRIDAY/Projeler/site/a.txt", "FRIDAY/.sistem/veri/hafiza.db", "FRIDAY/.sistem/hatirlaticilar/a.py", "FRIDAY/.sistem/eklentiler/x.py",
            "FRIDAY/.sistem/gelistirme/Murat/main.py", "FRIDAY/.sistem/imza/anahtar.p12", "FRIDAY/.sistem/kod-ajani/sohbetler/1.json", "FRIDAY/.sistem/kayitlar/restart.log"]))
        for name in (*(self.old(n) for n in self.OLD), "Documents/FRIDAY/YouTube/film.mp4", "Pictures/FRIDAY/kedi.png"):
            self.assertEqual((self.home / name).read_text(encoding="utf-8"), name)               # a path written down earlier, a reminder set in Windows
        system = self.home / "FRIDAY/.sistem"
        self.assertEqual((identity.data_home(), identity.reminders_home(), identity.plugins_home(), identity.coder_home(), identity.logs_home(), identity.workspace_parent()),
                         tuple(system / n for n in ("veri", "hatirlaticilar", "eklentiler", "kod-ajani", "kayitlar", "gelistirme")))
        self.assertEqual((identity.works_home(), identity.pictures_home(), identity.projects_home()), (self.home / "FRIDAY", self.home / "FRIDAY/Resimler", self.home / "FRIDAY/Projeler"))
        self.assertIn("10 klasörü", one_home.take_note())
        self.assertEqual((one_home.take_note(), one_home.gather()), ("", []))                    # said once, done once

    def test_a_new_computer_starts_there(self):
        self.assertEqual(one_home.gather(), [])
        self.assertFalse((self.home / "FRIDAY").exists())
        self.assertEqual(identity.data_home(), self.home / "FRIDAY/.sistem/veri")

    def test_nothing_is_written_over(self):
        self.put("FRIDAY/Kod/a.txt", "Documents/FRIDAY/Kod/a.txt", "Documents/FRIDAY/Kod/b.txt")
        one_home.gather()
        self.assertEqual((self.home / "FRIDAY/Kod/a.txt").read_text(encoding="utf-8"), "FRIDAY/Kod/a.txt")
        self.assertEqual((self.home / "FRIDAY/Kod/a (2).txt").read_text(encoding="utf-8"), "Documents/FRIDAY/Kod/a.txt")
        self.assertTrue((self.home / "FRIDAY/Kod/b.txt").is_file())

    def test_what_fails_halfway_is_put_back_whole(self):
        self.put("FRIDAY/x.txt", "Documents/FRIDAY/A/1.txt", "Documents/FRIDAY/B/2.txt", "Documents/FRIDAY/C/3.txt")
        before, real = self.shown(), os.rename

        def rename(a, b):
            if Path(a).name == "C" and Path(b).parent.name == "FRIDAY" and "Documents" not in Path(b).parts:
                raise PermissionError(13, "açık")
            return real(a, b)
        with mock.patch.object(one_home.os, "rename", rename):
            self.assertEqual(one_home.gather(), [])
        self.assertEqual(self.shown(), before)
        self.assertEqual(identity.works_home(), self.home / "Documents/FRIDAY")                  # it goes on where it is
        with mock.patch.object(one_home, "link", side_effect=OSError(1, "bağ yok")):
            self.assertEqual(one_home.gather(), [])
        self.assertEqual(self.shown(), before)

    @unittest.skipUnless(sys.platform == "win32", "only Windows holds an open file")
    def test_while_another_friday_is_open_nothing_moves(self):
        self.put(self.old("veri"), "Documents/FRIDAY/a.txt")
        with open(self.home / self.old("veri"), "rb"):
            self.assertEqual(one_home.gather(), [])
            self.assertEqual(identity.data_home(), self.base / "AetherMurat")
        self.assertEqual(len(one_home.gather()), 2)

    def test_the_cloud_and_a_program_in_that_folder_are_left_alone(self):
        self.put("OneDrive/Documents/FRIDAY/a.txt")
        self.assertEqual(one_home.move(self.home / "OneDrive/Documents/FRIDAY", self.home / "FRIDAY"), "OneDrive'da")
        self.put("FRIDAY/core/identity.py", self.old("imza"))
        self.assertEqual(one_home.gather(), [])

    def test_the_updaters_trust_moves_as_it_is(self):
        old = identity.OLD_TRUST()[0] if os.name == "nt" else self.home / ".config/FRIDAY/update-trust"
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": ""}):
            self.put((old / "roots.json").relative_to(self.home).as_posix())
            from core.update_security import trust_dir
            self.assertEqual(trust_dir(), old)
            self.assertEqual(one_home.gather(), ["update-trust"])
            self.assertEqual(trust_dir(), self.home / "FRIDAY/.sistem/guncelleme-guven")
            self.assertTrue((trust_dir() / "roots.json").is_file() and (old / "roots.json").is_file())

    def test_out_of_onedrive(self):
        cloud = self.home / "OneDrive" / "Belgeler"
        self.put("OneDrive/Belgeler/FRIDAY/YouTube/film.mp4", "OneDrive/Belgeler/FRIDAY/not.txt", "OneDrive/Belgeler/tez.docx", "FRIDAY/not.txt")
        film = cloud / "FRIDAY/YouTube/film.mp4"
        notes = identity.data_home() / "youtube.json"
        notes.parent.mkdir(parents=True)
        notes.write_text(json.dumps({"films": [str(film)], "other": str(cloud / "FRIDAYX")}), encoding="utf-8")
        from core import places
        with mock.patch.object(places, "known", lambda k: cloud if k == "documents" else self.home / k), \
                mock.patch.dict("sys.modules", {"send2trash": mock.Mock(send2trash=lambda p: __import__("shutil").rmtree(p))}):
            self.assertEqual(places.ours(), cloud / "FRIDAY")
            self.assertEqual(one_home.gather(), [])                    # not fetched yet: nothing is touched
            one_home.after_opening()
            self.assertTrue(film.is_file())
            (cloud / "FRIDAY/not.txt").write_text("sonradan yazıldı", encoding="utf-8")
            self.assertEqual(one_home.gather(), ["OneDrive"])
            one_home.after_opening()
            self.assertEqual(places.ours(), self.home / "FRIDAY")
        self.assertEqual(sorted(p.name for p in cloud.iterdir()), ["tez.docx"])
        now = json.loads(notes.read_text(encoding="utf-8"))
        self.assertEqual((now["films"], now["other"]), ([str(self.home / "FRIDAY/YouTube/film.mp4")], str(cloud / "FRIDAYX")))
        self.assertTrue(Path(now["films"][0]).is_file())
        self.assertEqual((self.home / "FRIDAY/not.txt").read_text(encoding="utf-8"), "FRIDAY/not.txt")      # his own stays
        self.assertEqual((self.home / "FRIDAY/not (2).txt").read_text(encoding="utf-8"), "sonradan yazıldı")

    def test_the_programs_folder(self):
        from core import move_program as mp
        self.put("Murat-MAYK/main.py", "Murat-MAYK/browser_bridge/manifest.json")
        old, new, note = self.home / "Murat-MAYK", self.home / "FRIDAY/.sistem/program", self.home / "FRIDAY/.sistem/program-tasima.json"
        with mock.patch.object(mp, "link", side_effect=OSError(1, "bağ yok")):
            self.assertEqual(mp.move(old, new, 0), "bağ yok")
        self.assertTrue((old / "main.py").is_file() and not new.exists())      # whole at its old place
        self.assertEqual(mp.run(old, new, note, "", 0), "")
        self.assertTrue(identity.linked(old) and (old / "browser_bridge/manifest.json").is_file())           # shortcuts and Chrome find it
        self.assertIn("artık tek klasörde", one_home.take_note())
        self.assertEqual(one_home.take_note(), "")

    @unittest.skipUnless(sys.platform == "win32", "Windows' own rules")
    def test_the_programs_folder_with_a_real_python_in_it(self):
        import subprocess
        import time
        from core import move_program as mp
        old, new, note = self.home / "Murat-MAYK", self.home / "FRIDAY/.sistem/program", self.home / "FRIDAY/.sistem/program-tasima.json"
        subprocess.run([sys._base_executable, "-m", "venv", "--without-pip", str(old / ".venv")], check=True, timeout=120)
        (old / "main.py").write_text("import os, sys, pathlib, time\nhere = pathlib.Path(__file__).resolve().parent\n"
                                     "(here / f'acildi-{os.environ.get(\"FRIDAY_PROGRAM_STAYS\", \"0\")}.txt').write_text(str(here), 'utf-8')\ntime.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 0)\n", encoding="utf-8")
        inside = r".venv\Scripts\python.exe"
        busy = subprocess.Popen([str(old / inside), str(old / "main.py"), "60"], cwd=str(old))
        self.addCleanup(busy.kill)
        time.sleep(2)
        self.assertTrue(mp.move(old, new, 1))                                 # she runs in it: it stays whole
        self.assertTrue((old / "main.py").is_file() and not new.exists())
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(busy.pid)], capture_output=True)
        self.assertEqual(mp.run(old, new, note, inside, 30), "")
        for _ in range(100):
            if (new / "acildi-1.txt").is_file():
                break
            time.sleep(.2)
        self.assertEqual(Path((new / "acildi-1.txt").read_text(encoding="utf-8")).name, "program")
        done = subprocess.run([str(old / inside), str(old / "main.py")], cwd=str(old), timeout=60)              # the shortcut he has
        self.assertEqual(done.returncode, 0)
        time.sleep(1)

    def test_when_the_program_is_not_moved(self):
        root = self.home / "Murat-MAYK"
        self.put("Murat-MAYK/.venv/Scripts/pythonw.exe", "Murat-MAYK/core/move_program.py", "FRIDAY/.sistem/veri/a", "py/pythonw.exe")
        started = []
        with mock.patch.object(sys, "platform", "win32"), mock.patch.object(sys, "_base_executable", str(self.home / "py/pythonw.exe")), \
                mock.patch.object(one_home.subprocess, "Popen", lambda a, **_k: started.append(a)), mock.patch.object(one_home.tempfile, "gettempdir", lambda: str(self.home / "gecici")), \
                mock.patch.object(one_home.tempfile, "mkdtemp", lambda **_k: str(self.home)), mock.patch.dict(os.environ, {"CI": "", "FRIDAY_RESTART_RECEIPT": "", "FRIDAY_PROGRAM_STAYS": ""}), \
                mock.patch("core.boot_watch.unproven", return_value=True) as new:
            self.assertFalse(one_home.settle(root))                            # a version that has not proved itself
            new.return_value = False
            with mock.patch.dict(os.environ, {"FRIDAY_PROGRAM_STAYS": "1"}):
                self.assertFalse(one_home.settle(root))
            one_home._program_note().write_text('{"tries": 5}', encoding="utf-8")
            self.assertFalse(one_home.settle(root))
            one_home._program_note().unlink()
            self.assertEqual(started, [])
            self.assertTrue(one_home.settle(root))
        self.assertEqual(started[0][3:5], [str(root), str(self.home / "FRIDAY/.sistem/program")])

    def test_a_data_folder_chosen_elsewhere_stays_there(self):
        with tempfile.TemporaryDirectory() as other, mock.patch.dict(os.environ, {"LOCALAPPDATA": other, "XDG_DATA_HOME": other}):
            self.assertEqual(identity.data_home(), Path(other) / "FridayAssistant")
            self.assertEqual(identity.coder_home(), Path(other) / "FRIDAY-KodAjani")

    def test_her_searches_and_other_extensions_do_not_look_into_it(self):
        self.put("FRIDAY/.sistem/veri/villa-plani.txt", "FRIDAY/Mimari/villa-plani.txt")
        from core import library, places
        from core.sandbox import permissions
        with mock.patch.object(places, "known", lambda k: self.home / k):
            self.assertEqual(places.file("villa-plani")[0], self.home / "FRIDAY/Mimari/villa-plani.txt")
            with mock.patch("memory.config_manager.get_plugin_config", return_value={}):
                self.assertEqual([p.parent.name for p in library._files(library.folders())], ["Mimari"])
        for asked in ("FRIDAY/.sistem", "FRIDAY", "FRIDAY/.sistem/imza"):
            (self.home / asked).mkdir(parents=True, exist_ok=True)
            with self.assertRaises(permissions.PermissionError_):
                permissions._folder(str(self.home / asked))

    def test_the_note_survives_nonsense(self):
        self.put("FRIDAY/.sistem/tasindi.json")
        self.assertEqual(one_home.take_note(), "")
        (self.home / "FRIDAY/.sistem/tasindi.json").write_text(json.dumps({"moved": ["a"], "stayed": ["b: açık"]}), encoding="utf-8")
        self.assertIn("Yerinde kalan: b: açık", one_home.take_note())


if __name__ == "__main__":
    unittest.main()
