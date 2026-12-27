import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from concurrent.futures import ThreadPoolExecutor
from memory import continuity as c
from memory import memory_manager as m


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.p = patch.object(c, 'data_dir', return_value=self.root)
        self.p.start()
        self.enterContext(patch.object(c, '_said', type(c._said)(maxlen=c._said.maxlen)))
        self.enterContext(patch.object(m, "BACKUP_PATH", self.root / "memory.json.bak"))
    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()
    def test_restart_and_concurrent_writes(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda i: c.record('Kullanıcı', f'görev {i}'), range(24)))
        self.assertEqual(len(c.recent(100)), 24)
        self.assertIn('görev', c.prompt_context())
        self.assertEqual(len(c.recent(100)), 24)  # reading is not consuming
    def test_what_is_said_is_not_written_to_disk(self):
        c.record("Kullanıcı", "bu söz hiçbir yere yazılmasın")
        self.assertIn("yazılmasın", c.search("yazılmasın"))
        for f in self.root.rglob("*"):
            if f.is_file():
                self.assertNotIn("yazılmasın".encode(), f.read_bytes(), f.name)

    def test_lines_of_older_versions_can_be_erased(self):
        with c.connect() as db:
            db.execute("CREATE TABLE events (time TEXT, role TEXT, text TEXT)")
            db.execute("INSERT INTO events(time,role,text) VALUES('2026-11-24T10:00:00+00:00','Kullanıcı','eski söz')")
        self.assertEqual(c.old_lines(), 1)
        c.erase_old_lines()
        self.assertEqual(c.old_lines(), 0)

    def test_recall_matches_reordered_turkish_terms_and_preserves_exact_lookup(self):
        c.record("Kullanıcı", "Kanatları mor olan bir tasarım istiyorum.")
        c.record("Kullanıcı", "Mor bir lamba tasarla.")
        c.record("Kullanıcı", "Bir park çiz.")
        found = c.search("MOR KANAT", limit=1)
        self.assertIn("Kanatları mor", found)
        self.assertNotIn("lamba", found)
        self.assertIn("Bir park çiz", c.search("park çiz", limit=1))
        self.assertEqual(c.search("zeplin"), "")

    def test_fact_recall_ranks_distinct_turkish_clues(self):
        facts = {"preferences": {"ışık": "Bahçede sarı",
                                 "çalışma_odası": "Mor ışıkları seviyorum",
                                 "çalışma_saatleri": "Sabah"}}
        with patch.object(m, "load_memory", return_value=facts):
            result = m.search_memory("benim ISIK calisma", limit=1)
            self.assertIn("Mor ışıkları seviyorum", result)
            self.assertNotIn("Bahçede", result)
            self.assertNotIn("Sabah", result)
            self.assertIn("Bahçede", m.search_memory("IŞIK", limit=1))
            self.assertIn("Bahçede", m.search_memory(""))
            self.assertNotIn("Bahçede", m.search_memory("benim"))

    def test_interrupted_jobs_are_not_replayed(self):
        c.set_application('CapCut', 'geliştiriliyor', 'test bekliyor')
        c.recover_jobs()
        self.assertEqual(c.applications()[0][1], 'yarıda kaldı')

    def test_past_assistant_success_claim_does_not_complete_or_replay_a_project(self):
        active = c.project_start("test", "Aktif proje", "synthetic", "İşi sürdür")
        completed = c.project_start("test", "Bitmiş proje", "synthetic", "Bitmiş iş")
        c.project_update(completed, status="bitti")
        c.record("FRIDAY", "Aktif projeyi tamamladım ve testler geçti.")
        c.recover_jobs()
        self.assertEqual(c.project(active)["status"], "yarıda kaldı")
        self.assertEqual(c.project(completed)["status"], "bitti")
        self.assertEqual([p["id"] for p in c.projects(unfinished_only=True)], [active])
        c.recover_jobs()
        self.assertEqual(c.project(active)["status"], "yarıda kaldı")
        self.assertIn("Pending jobs need status inspection", c.prompt_context())
    def test_an_older_memory_file_is_taken_over(self):
        old = self.root / 'old.json'
        old.write_text('{"notes":{"test":{"value":"hatırla"}}}', encoding='utf8')
        with patch.object(m, 'MEMORY_PATH', self.root/'new.json'), patch.object(m, '_LEGACY_MEMORY_PATH', old):
            self.assertEqual(m.load_memory()['notes']['test']['value'], 'hatırla')
        self.assertTrue(old.exists())

class ApplicationTests(unittest.TestCase):
    def test_plugin_validates_without_starting(self):
        from plugins.application_learning import run
        self.assertIn('Geçersiz', run({'action':'invalid'}))
        self.assertIn('uygulama adı', run({'action':'learn', 'name':''}, player=Mock()))
    def test_failed_research_never_codes_or_releases(self):
        from core import application_learning as app
        from plugins import github_develop as gh
        class ImmediateThread:
            def __init__(self, target, **kwargs): self.target=target
            def start(self): self.target()
        with patch.object(app, 'set_application') as state, patch.object(app, 'record'), patch('actions.web_search._ddg_search', return_value=[]), patch.object(gh, 'self_release') as release, patch.object(app.threading, 'Thread', ImmediateThread):
            app.start('CapCut', 'kurgu', Mock(), True)
            release.assert_not_called()
            self.assertEqual(state.call_args.args[1], 'durduruldu')
            self.assertFalse(app._LOCK.locked())
            self.assertFalse(gh._LOCK.locked())
    def test_success_is_persisted_before_update(self):
        from core import application_learning as app
        from plugins import github_develop as gh
        events=[]
        class ImmediateThread:
            def __init__(self, target, **kwargs): self.target=target
            def start(self): self.target()
        player=Mock()
        player.request_app_update.side_effect=lambda:events.append('update')
        with patch.object(app, 'set_application', side_effect=lambda *a:events.append(a[1])), patch.object(app, 'record'), patch('actions.web_search._ddg_search', return_value=[{'href':'https://example.org/docs'}]), patch.object(gh, 'self_release', return_value='merged'), patch.object(app.threading, 'Thread', ImmediateThread):
            app.start('CapCut', 'kurgu', player, True)
        self.assertEqual(events[-1], 'update')
        self.assertIn("main'e alındı", events[-2])

if __name__ == '__main__':
    unittest.main()

