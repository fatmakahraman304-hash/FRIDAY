"""A question is answered by the tool that looks it up.

"Bu ay ne harcadım", "günüm nasıl geçti", "bu merdiven kaç basamak olur": 49 of these 59 questions came back as NOT EXECUTED,
because the gate that keeps a question from CHANGING something did not know that these steps only look. The other half of
the gate stays: a question still deletes, sends, buys and switches off nothing.
"""
import unittest

from core import intent

ASKED = [
    ("bugün haberlerde ne var", "web_search", {"mode": "news"}),
    ("bu telefon kaç para", "web_search", {"mode": "price"}),
    ("iphone mu samsung mu daha iyi", "web_search", {"mode": "compare"}),
    ("bu ay ne harcadım", "expenses", {"action": "summary"}),
    ("günüm nasıl geçti", "day_report", {}),
    ("bu hafta ne yaptım", "day_report", {"period": "week"}),
    ("iki seksen için kaç basamak lazım", "site_tools", {"action": "stairs"}),
    ("bu arsaya kaç metrekare yapabilirim", "site_tools", {"action": "zoning"}),
    ("güney cephe kaç saat güneş alır", "site_tools", {"action": "sun"}),
    ("merdiveni neden kuzeye almıştık", "project_memory", {"action": "ask"}),
    ("kaç dakika oldu", "timers", {"action": "watch"}),
    ("ne kadar kaldı", "timers", {"action": "list"}),
    ("son toplantıda ne karar aldık", "meeting_notes", {"action": "last"}),
    ("yeni sözleşmede ne değişmiş", "doc_compare", {"action": "compare"}),
    ("iki ifc arasında ne fark var", "ifc_model", {"action": "compare"}),
    ("diskte en çok yeri ne kaplıyor", "file_controller", {"action": "largest"}),
    ("diskte ne kadar yer var", "file_controller", {"action": "disk_usage"}),
    ("ne kadar geçici dosya var", "disk_cleanup", {"action": "scan"}),
    ("bu video neyi anlatıyor", "youtube_video", {"action": "summarize"}),
    ("youtubeda ne trend", "youtube_video", {"action": "trending"}),
    ("en çok hangi program bellek yiyor", "native_diagnostics", {"view": "memory_processes"}),
    ("hangi programlar çalışıyor", "computer_control", {"action": "busiest"}),
    ("wifi şifresi ne", "computer_settings", {"action": "wifi_status"}),
    ("bu şifre güçlü mü", "pc_security", {"action": "password_check"}),
    ("ışıklar ne zaman kapanacak", "smart_home", {"action": "timers"}),
    ("bugün ajandamda ne var", "background_tasks", {"action": "agenda_day"}),
    ("araştırma ne buldu", "background_tasks", {"action": "result"}),
    ("vizeye nasıl hazırlanayım kaç gün kaldı", "deadlines", {"action": "plan"}),
    ("tarayıcıda ne yazıyor", "browser_control", {"action": "get_text"}),
    ("rehberimde kaç kişi var", "whatsapp", {"action": "contacts"}),
    ("bu rapor kaç kelime", "file_processor", {"action": "word_count"}),
    ("bu excelde ne var", "file_processor", {"action": "analyze"}),
    ("duvar kağıdım hangisi", "desktop_control", {"action": "current_wallpaper"}),
    ("deneme alanım kaç saat dayanır üç bin istekte", "capacity_simulation", {}),
    ("bugün ne fark ettin", "awareness", {"action": "recent"}),
    ("hangi mcp araçları var", "mcp_servers", {"action": "tools"}),
    ("hafızamda ne var", "recall_memory", {}),
    ("döviz kaç", "currency", {}),
    ("villa kaç metrekare", "architect", {"action": "areas"}),
    ("projem kaç sürüm oldu", "architect", {"action": "versions"}),
    ("kurallarım neler", "architect", {"action": "rules"}),
    ("autocadde tarama nasıl yapılır", "architect", {"action": "acad"}),
    ("bilgisayarımda hangi mimari programlar var", "architect", {"action": "env"}),
    ("ampuller hangileri", "wiz_light", {"action": "discover"}),
    ("Mağusa'dan Lefkoşa ne kadar", "normal_map", {"action": "route"}),
    ("deprem oldu mu", "normal_map", {"action": "quakes"}),
    ("bana ne sorarsın", "flashcards", {"action": "review"}),
    ("ekranda ne var", "screen_process", {}),
    ("photoshopta kırpma kısayolu ne", "photoshop", {"action": "shortcuts"}),
    ("odak ne durumda", "focus_mode", {"action": "status"}),
    ("açılıp kapanan pencere neydi", "window_flash", {}),
    ("bu eklenti güvenli mi", "plugin_review", {}),
    ("sistemim nasıl", "self_check", {"action": "full"}),
    ("dolar kaç lira", "currency", {"base": "USD"}),
    ("uçak bileti kaç para istanbula", "flight_finder", {}),
    ("bugün takvimimde ne var", "apps", {"action": "run", "tool_slug": "GOOGLECALENDAR_EVENTS_LIST"}),
    ("yeni mail var mı", "apps", {"action": "run", "tool_slug": "GMAIL_FETCH_EMAILS"}),
    ("Girne nerede", "normal_map", {"place": "Girne"}),
    ("buradan havaalanına nasıl gidilir", "normal_map", {"action": "route"}),
]
CHANGES = [("send_message", {}), ("file_controller", {"action": "delete"}), ("expenses", {"action": "remove"}), ("smart_home", {"action": "off"}), ("computer_control", {"action": "close_app"}),
           ("computer_control", {"action": "end_program"}), ("computer_settings", {"action": "shutdown"}), ("apps", {"action": "run", "tool_slug": "GMAIL_SEND_EMAIL"}),
           ("apps", {"action": "run", "tool_slug": "GMAIL_GET_AND_DELETE"}), ("disk_cleanup", {"action": "clean"}), ("architect", {"action": "edit"}), ("timers", {"action": "cancel"})]
WRITTEN = {"Ahmet'e yaz geç kalıyorum": True, "anneme mesaj at akşam geliyorum": True, "Ahmet'e yaz yarın geliyor mu": True, "friday Ayşe'ye söyle toplantı iptal oldu": True,
           "babama whatsapptan yaz ekmek alacağım": True, "gruba yaz yarın ders yok": True, "Ahmet'e yaz dedim ama yazmadın": False, "anneme yaz demiştim": False, "Ahmet'e yaz mı dedin": False,
           "Ali bana mesaj attı geliyormuş": False, "Ahmet'e yazmış mıydık": False,
           "annem kapatmış": False, "mesajı gönderdim": False, "evet onayladım": True, "gönder dedim": True}


class Questions(unittest.TestCase):
    def test_the_tool_that_looks_may_answer(self):
        for said, tool, args in ASKED:
            with self.subTest(said):
                self.assertEqual(intent.guard(tool, args, said), "")

    def test_a_question_still_changes_nothing(self):
        for said in ("bu ay ne harcadım", "ışık açık mı", "silersem ne olur", "hangi programlar çalışıyor", "yeni mail var mı"):
            for tool, args in CHANGES:
                with self.subTest(f"{said} / {tool} {args}"):
                    self.assertIn("NOT EXECUTED", intent.guard(tool, args, said))

    def test_every_row_is_a_real_step(self):
        """A step that was renamed must not leave a hole or a dead row here."""
        from core import feature_catalog
        real = feature_catalog.declarations()
        for name, steps in intent._LOOKS.items():
            with self.subTest(name):
                self.assertIn(name, real)
                self.assertEqual([s for s in steps if s != "*" and s not in real[name]], [])

    def test_who_the_order_and_the_message(self):
        for said, sends in WRITTEN.items():
            with self.subTest(said):
                self.assertEqual(not intent.guard("send_message", {}, said), sends)


class SaidSoftlyOrNot(unittest.TestCase):
    def test_a_soft_request_is_a_request(self):
        for said in ("şunu bir düzeltsen", "bir baksan şu dosyaya", "müziği biraz kıssan", "kapıyı kilitlesen", "bana bir kahve molası hatırlatsan", "Ahmet'e bir mesaj atsan", "cv mi güncelle", "cv'mi güncelle"):
            self.assertEqual(intent.kind(said), "task", said)
        for said in ("sen olsan ne yapardın", "bir bilsen", "kapatsan elektrik gider mi", "ışığı açsan ne olur", "müziği kapatsam mı", "bunu silsem geri gelir mi", "kapatsan elektrik gider"):
            self.assertNotEqual(intent.kind(said), "task", said)

    def test_what_he_said_not_to_do_is_not_done(self):
        for said, tool, step in (("sakın silme", "file_controller", "delete"), ("hayır, gönderme", "send_message", ""), ("bilgisayarı kapatma", "computer_settings", "shutdown"), ("Mehmet'i arama", "whatsapp_call", "call"),
                                 ("yayınlama daha", "github_develop", "publish"), ("açma", "open_app", "")):
            self.assertIn("said NOT to", intent.guard(tool, {"action": step}, said), said)
        for said, tool, step in (("silme, taşı", "file_controller", "move"), ("onu silme bunu sil", "file_controller", "delete"), ("müziği çalma artık", "video_player", "stop"),
                                 ("bana mola hatırlatma", "care_notes", "off"), ("bunu unutma", "save_memory", ""), ("ışıkları kapatma", "wiz_light", "on")):
            self.assertEqual(intent.guard(tool, {"action": step}, said), "", said)


if __name__ == "__main__":
    unittest.main()
