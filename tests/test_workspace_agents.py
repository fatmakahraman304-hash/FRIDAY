"""Workspace agents: FRIDAY picks the right specialist, a code job is made to
verify itself, running out of steps keeps the work, and the voice knows the
whole workspace."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.tasks.engine import TaskEngine
from core.workspace_service import Controller
from integrations.workspace.engine import features, jobs
from tests import test_workspace_integration as twi
from tests.test_workspace_integration import ROOT, wait_for


class Routing(unittest.TestCase):
    def test_the_right_specialist(self):
        cases = {"bu kodu incele": "kod-inceleme", "python ile hesap makinesi yaz": "kod",
                 "şu pdfi özetle": "belge", "instagram için paylaşım planı": "sosyal",
                 "sözleşmeyi incele": "hukuk", "excel tablosundaki hataları bul": "csv",
                 "internette araştır yapay zeka": "web", "kısa video çıkar": "shorts",
                 "diskte yer aç": "disk", "merhaba nasılsın": "genel"}
        for prompt, role in cases.items():
            self.assertEqual(features.route_role(prompt), role, prompt)

    def test_every_routed_role_exists(self):
        ids = {k for k, _n, _i in features.SPECIALISTS}
        self.assertTrue(set(features.ROLE_WORDS) <= ids, set(features.ROLE_WORDS) - ids)


class AgentLoop(unittest.TestCase):
    setUp = twi.WorkspaceHTTP.setUp
    request = twi.WorkspaceHTTP.request

    def run_job(self, payload, replies):
        replies = iter(replies)
        with patch("core.gemini.agent_message", side_effect=lambda *a, **k: next(replies)):
            identifier = self.request("api/job", {"kind": "agent", "payload": payload})["id"]
            store = self.controller.server.store
            return wait_for(lambda: (j if (j := store.job(identifier))["status"] in ("completed", "failed", "interrupted") else None), 8), identifier

    def test_code_job_is_pushed_to_run_its_tests_once(self):
        project = self.request("api/project", {"name": "deneme"})["id"]
        seen = []
        def reply(messages, **_k):
            seen.append(messages[-1]["content"] if isinstance(messages[-1].get("content"), str) else "")
            return {"role": "assistant", "content": "Bitti, kod yazıldı."}
        with patch("core.gemini.agent_message", side_effect=reply):
            identifier = self.request("api/job", {"kind": "agent", "payload": {"prompt": "python ile toplama fonksiyonu yaz", "project_id": project}})["id"]
            store = self.controller.server.store
            job = wait_for(lambda: (j if (j := store.job(identifier))["status"] in ("completed", "failed") else None), 8)
        self.assertEqual(job["status"], "completed", job.get("error"))
        self.assertEqual(sum("run_command ile testleri" in s for s in seen), 1)    # pushed once, not forever
        events = str(self.request("api/job?id=" + identifier)["events"])
        self.assertIn("Doğrulama: henüz hiçbir komut çalıştırılmadı", events)
        self.assertIn("Kod asistanı (FRIDAY seçti)", events)

    def test_running_out_of_steps_keeps_the_work(self):
        call = {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "function": {"name": "search_knowledge", "arguments": "{\"query\": \"x\"}"}}]}
        summary = {"role": "assistant", "content": "Yapılanlar: arama. Kalanlar: rapor."}
        with patch.object(jobs, "MAX_STEPS", 3):
            job, identifier = self.run_job({"prompt": "uzun bir araştırma", "role": "genel"}, [call, call, call, summary])
        self.assertEqual(job["status"], "completed", job.get("error"))
        self.assertIn("Kalanlar: rapor", json.dumps(self.request("api/job?id=" + identifier)["job"], ensure_ascii=False))


class VoiceKnowsTheWorkspace(unittest.TestCase):
    def test_guide_open_and_agents(self):
        from plugins import second_brain as sb
        guide = sb.run({"action": "guide"})
        for word in ("Sohbet", "Üret", "Ajanlar", "Sistem", "Video Üret", "Görev Merkezi", "uzman"):
            self.assertIn(word, guide)
        class P:
            opened = None
            def open_workspace_page(self, page): self.opened = page
        p = P()
        self.assertIn("Video Üret", sb.run({"action": "open", "page": "video"}, player=p))
        self.assertEqual(p.opened, "Video Üret")
        agents = json.loads(sb.run({"action": "agents"}))
        self.assertGreaterEqual(len(agents), 60)

    def test_start_names_the_chosen_agent(self):
        from plugins import second_brain as sb
        with patch("core.workspace_commands.dispatch", return_value={"ok": True, "data": {"id": "abcdef123456"}}) as d:
            out = sb.run({"action": "start", "task": "şu sözleşmeyi incele"})
        self.assertIn("Hukuk ajanı", out)
        self.assertEqual(d.call_args.args[0]["data"]["payload"]["role"], "hukuk")

    def test_shell_lists_every_page_the_voice_knows(self):
        from plugins import second_brain as sb
        shell = (ROOT / "integrations/workspace/dist/mark.js").read_text(encoding="utf-8")
        for page in sb.PAGES:
            self.assertIn(f"'{page}'", shell, page)


if __name__ == "__main__":
    unittest.main()
