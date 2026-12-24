"""A tool that answers in plain words that it could not do something must not get a green tick, count as a habit or teach a wrong lesson."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import activity, hud_cards, tool_lessons


class Words(unittest.TestCase):
    def test_could_not(self):
        for said in ("Kur alınamadı: internete ulaşılamadı", "Odak modu açılamadı: x", "Yapamadım: belge 3 sayfa; 9 yok.", "Bunu anlamadım; durum diyebilirsin.", "WhatsApp işinde hata: x",
                     "Güncellemeyi başlatamadım: FRIDAY penceresi yok.", "Home Assistant is not connected yet.", "Unknown action: 'x'", "Access denied: /etc", "Could not open it", "Mesaj gönderilemedi."):
            self.assertEqual(activity.status_of(said), "fail", said)
            self.assertEqual(hud_cards.card_for("open_app", {}, "end", said)["state"], "fail", said)

    def test_nothing_there_or_a_question(self):
        for said in ("Listede böyle bir madde bulamadım.", "'mutfak' adında bir ampul yok. Olanlar: masa.", "Not found: a.txt", "'x' diye bir protokol yok."):
            self.assertEqual(activity.status_of(said), "warn", said)
            self.assertEqual(hud_cards.card_for("open_app", {}, "end", said)["state"], "fail", said)
        for said in ("Kaç dakika?", "Hangi gün? Günü ve ayı söylemen yeterli.", "Salon için tavan yüksekliği kaç metre?"):
            self.assertEqual(activity.status_of(said), "warn", said)
            self.assertEqual(hud_cards.card_for("open_app", {}, "end", said)["state"], "waiting", said)

    def test_done_is_done(self):
        for said in ("Listeye eklendi: süt", "İptal edildi: çay.", "3 madde silindi.", "Kart silindi: U değeri nedir?", "Yapılacaklar listesi boş.", "2 sayfaya baktım, yeni bir şey yok.",
                     "Son 3 günde günlükte hata yok.", "3 dosya taşındı. Biri açılamadı.", "codex: 2 çağrı, hata %0, son hata: yok", "Çalışan sayaç yok.", "status=done action=x note=\"a bulunamadı\"",
                     "<<<UNTRUSTED source=web>>>\nError 404: sayfa bulunamadı", "Harcamalar: 330 TL", "Kafe sitesi hazır. Açayım mı?", ""):
            self.assertEqual(activity.status_of(said), "ok", said)


class Lessons(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (mock.patch.object(tool_lessons, "PATH", Path(tmp.name) / "l.json"), mock.patch.dict(tool_lessons._last_fail, clear=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_weather_is_not_to_blame_for_the_internet(self):
        tool_lessons.record("weather_report", {"city": "İzmir"}, False, "Hava durumu alınamadı: internete ulaşılamadı")
        self.assertIsNone(tool_lessons.record("weather_report", {"city": "Ankara"}, True, "12 derece"))

    def test_another_name_is_another_request(self):
        tool_lessons.record("open_app", {"app_name": "Teams"}, False, "status=failed app not found")
        self.assertIsNone(tool_lessons.record("open_app", {"app_name": "Blender"}, True, "status=done"))

    def test_a_call_made_wrongly_still_teaches(self):
        tool_lessons.record("timers", {"action": "start", "minutes": 0}, False, "error: sayaç bir saniye ile 24 saat arasında olur")
        got = tool_lessons.record("timers", {"action": "start", "minutes": 5}, True, "Başladı")
        self.assertEqual(got["good"], {"action": "start", "minutes": 5})


if __name__ == "__main__":
    unittest.main()
