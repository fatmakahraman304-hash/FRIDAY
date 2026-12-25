"""One risk decision for every agent (2026-12-22 review, P0-2).

Table: 60+ Turkish/English labels × every activating move × Tam Yetki on/off. Money must never go
through without the owner's yes; harmless look-alikes ("Paylaş", "Sipariş geçmişi", "Kartvizit")
must not be called money.
"""
import threading
import unittest
from unittest import mock

from core import action_risk as ar

MONEY_LABELS = [
    "Siparişi tamamla", "Siparişi onayla", "SİPARİŞİ ONAYLA", "siparisi onayla", "Siparişinizi tamamlayın",
    "Sipariş ver", "Hemen al", "Şimdi al", "Satın al", "Satın Al", "SATIN AL", "Ödemeyi tamamla", "Öde",
    "Ödemeye geç", "Kasaya git", "Parayı gönder", "Para gönder", "Havale yap", "EFT gönder", "Bakiye yükle",
    "TL yükle", "Abone ol", "Aboneliği başlat", "Ücretsiz denemeyi başlat", "Denemeyi başlat",
    "Rezervasyonu tamamla", "Rezervasyon yap", "Bağış yap", "Kirala", "Fatura öde", "Bilet al",
    "Place order", "Place your order", "Order now", "Buy", "Buy now", "Purchase", "Pay", "Pay now",
    "Checkout", "Check out", "Proceed to checkout", "Complete order", "Confirm purchase", "Confirm booking",
    "Subscribe", "Start free trial", "Start trial", "Upgrade", "Upgrade now", "Donate", "Send money",
    "Top up", "Add funds", "Book now", "Reserve", "Rent", "Place bet", "Confirm and pay",
    "Alışverişi tamamla", "Alışverişi bitir", "Para yatır", "Para aktar", "Transferi onayla", "Transfer yap", "Yükselt", "Hesabını yükselt", "Yer ayırt", "Create order",
]
OTHER_LABELS = {
    "Paylaş": ar.OUTBOUND, "Gönder": ar.OUTBOUND, "Send": ar.OUTBOUND, "Yayınla": ar.OUTBOUND,
    "Post": ar.OUTBOUND, "Kaydol": ar.OUTBOUND, "Sil": ar.DELETE, "Kalıcı olarak sil": ar.DELETE,
    "Delete": ar.DELETE, "Kaldır": ar.DELETE, "Uninstall": ar.DELETE, "Kaydetme": ar.DELETE,
    "Yükle": ar.SYSTEM, "Install": ar.SYSTEM, "İzin ver": ar.SYSTEM, "Kabul ediyorum": ar.SYSTEM,
    "Oturumu kapat": ar.SYSTEM,
}
# As real programs write them: 14,562 English / Turkish label pairs of Firefox, a web shop and a cloud drive were compared (2026-12-25);
# where one language was asked about and the other was not, one of the two was wrong. These are the kinds of label that were.
SEEN = {
    ar.DELETE: ["K&aldır", "&Sil", "Geri Dönüşüm Kutusu'nu Boşalt", "Çöp kutusunu boşalt", "Empty Recycle Bin", "Geçmişi temizle…", "Tüm verileri temizle", "Önbelleği temizle", "Clear browsing data",
                "Varsayılanlara dön", "Seçilenleri imha et", "Siparişi iptal et", "Aboneliğimi iptal et", "Cancel subscription", "Cancel order", "Biçimlendir...", "Format...", "USB'yi sıfırla",
                "Silin", "Kaldırın", "Delete file", "Kaydetme"],
    ar.OUTBOUND: ["Yayımla", "Yayına al", "Cevapla", "Yönlendir", "Görüş bildir", "Geri bildirim gönder", "Başvur", "Randevu al", "Kayıt ol", "Create an account", "Create new account",
                  "Paylaşılabilir bağlantı oluştur", "Create share link", "Gönderin", "Gönder (Ctrl+Enter)", "Paylaşın", "Reply all", "Forward"],
    ar.SYSTEM: ["Yetkilendir", "Diğer tüm oturumları kapat", "Riski kabul ederek devam et", "E-posta adresinizi doğrulayın", "Doğrula", "Hesabınızı bağlayın", "Bağlan", "İstemciyi kurun",
                "Yüklemeye devam et", "Erişme izni ver", "Katılıyorum", "Yönetici olarak çalıştır", "Run as administrator", "Bilgisayarı kapat", "Güvenli çıkış", "Install now"],
    ar.SAFE: ["Gönderilenler", "Gönderilmiş Öğeler", "Gönderen", "Paylaşılanlar", "Benimle paylaşılanlar", "Paylaşım seçenekleri", "Yayınlananlar", "Yeniden yükle", "Daha fazla yükle", "Daha çok yükle",
              "Tüm seçimi kaldır", "Sabitlemeyi kaldır", "İşareti kaldır", "Filtreyi kaldır", "Kilidi kaldır", "Kaldırıldı", "Silinmiş Öğeler", "Deleted Items", "Installed apps", "Şifreleme", "Şifreli bağlantı",
              "Pin to taskbar", "Pin tab", "Dosya biçimi", "File format", "Koşullu Biçimlendirme", "Hücreleri biçimlendir", "Kaydetme seçenekleri", "Reset zoom", "Döviz kurları", "Kur farkı", "İzin verilen siteler",
              "İzin verme", "Kabul edildi", "Go forward", "Post code", "Publisher", "Sorular ve cevaplar", "Aramayı temizle", "Biçim", "Yakınlaştırmayı sıfırla"],
}
HARMLESS = ["Sipariş geçmişi", "Siparişlerim", "Order history", "Kartvizit", "Ödev", "Ödevler",
            "Ana sayfa", "Sepete git", "Ürünü incele", "Ayarlar", "Aç", "Kapat", "Geri", "Ara", "Menü",
            "Kartvizit tasarla", "Paraşüt", "Abonelerim"]
ACTIVATING = ["click", "double_click", "triple_click", "middle_click", "modifier_click", "mouse_up", "smart_click", "tap"]


class Table(unittest.TestCase):
    def test_at_least_sixty_labels(self):
        self.assertGreaterEqual(len(MONEY_LABELS) + len(OTHER_LABELS) + len(HARMLESS), 60)

    def test_money_labels_are_money_with_every_move(self):
        for label in MONEY_LABELS:
            for action in ACTIVATING:
                with self.subTest(label=label, action=action):
                    r = ar.classify(label, action=action)
                    self.assertEqual(r.kind, ar.MONEY)
                    self.assertFalse(r.auto_ok)
            with self.subTest(label=label, action="press enter on it"):
                self.assertEqual(ar.classify(label, action="press", key="enter").kind, ar.MONEY)
            with self.subTest(label=label, action="press space on it"):
                self.assertEqual(ar.classify(label, action="press", key="space").kind, ar.MONEY)

    def test_other_classes(self):
        for label, kind in OTHER_LABELS.items():
            with self.subTest(label=label):
                self.assertEqual(ar.classify(label).kind, kind)
                self.assertTrue(ar.classify(label).auto_ok)

    def test_labels_as_real_programs_write_them(self):
        wrong = [f"{label}: {ar.classify(label).kind}, beklenen {kind}" for kind, labels in SEEN.items() for label in labels if ar.classify(label).kind != kind]
        self.assertEqual(wrong, [])

    def test_harmless_look_alikes_are_not_money(self):
        for label in HARMLESS:
            with self.subTest(label=label):
                self.assertNotEqual(ar.classify(label).kind, ar.MONEY)
            with self.subTest(label=label, where="order page"):    # still safe on a checkout page
                if label in ("Sipariş geçmişi", "Siparişlerim", "Order history", "Kartvizit", "Sepete git", "Geri"):
                    self.assertNotEqual(ar.classify(label, url="https://shop.example/checkout").kind, ar.MONEY)

    def test_moves_that_set_nothing_off_are_safe(self):
        for action in ("hover", "scroll", "move", "wait", "right_click", "mouse_down", "drag"):
            with self.subTest(action=action):
                self.assertEqual(ar.classify("Satın al", action=action).kind, ar.SAFE)


class PaymentContext(unittest.TestCase):
    def test_unclear_moves_on_a_payment_page_are_money(self):
        cases = [dict(label="Devam", url="https://shop.example/checkout/step2"),
                 dict(label="", url="https://example.com/odeme"),
                 dict(label="Continue", title="Payment — Example Store"),
                 dict(label="İleri", context="Ara toplam 1.249,90 TL · Kargo ücretsiz"),
                 dict(label="Onayla", context="Total $49.00"),
                 dict(label="", action="press", key="enter", url="https://x.example/cart"),
                 dict(label="", action="press", key="space", context="Ödenecek tutar: 320 ₺"),
                 dict(label="Tamam", action="mouse_up", title="Sepetim - Trendyol")]
        for c in cases:
            with self.subTest(**c):
                self.assertEqual(ar.classify(**{"action": "click", **c}).kind, ar.MONEY)

    def test_the_same_moves_elsewhere_are_not(self):
        self.assertEqual(ar.classify("Devam", url="https://docs.example/rehber").kind, ar.SAFE)
        self.assertEqual(ar.classify("", action="press", key="enter", title="Not Defteri").kind, ar.SAFE)

    def test_enter_in_a_mail_window_is_sending(self):
        self.assertEqual(ar.classify("", action="press", key="ctrl+enter", title="Yeni ileti - Gmail").kind, ar.OUTBOUND)

    def test_typed_newline_counts_as_enter(self):
        r = ar.classify("Arama", action="type", typed="kalem\n", url="https://shop.example/checkout")
        self.assertEqual(r.kind, ar.MONEY)

    def test_secret_fields(self):
        for field in ({"type": "password"}, {"name": "cc-number"}, {"autocomplete": "one-time-code"},
                      {"text": "Doğrulama kodu"}, {"placeholder": "CVV"}, {"protected": True}):
            with self.subTest(field=field):
                r = ar.classify("", action="type", field=field)
                self.assertEqual(r.kind, ar.SECRET)
                self.assertFalse(r.auto_ok)

    def test_model_flag_raises_never_lowers(self):
        self.assertEqual(ar.classify("Kaydet", model_risky=True, model_reason="dosyanın üstüne yazar").kind, ar.SYSTEM)
        self.assertEqual(ar.classify("Satın al", model_risky=False).kind, ar.MONEY)
        self.assertEqual(ar.classify("Tamam", model_reason="siparişi tamamlar").kind, ar.MONEY)

    def test_turkish_dotted_i(self):
        self.assertEqual(ar.fold("SİPARİŞİ ONAYLA"), "siparisi onayla")
        self.assertEqual(ar.fold("IŞIK"), "isik")


class TamYetki(unittest.TestCase):
    """confirm.request with Tam Yetki on/off: money and secrets are always asked; safe things run."""

    def setUp(self):
        from core import confirm, full_authority
        self.confirm, self.fa = confirm, full_authority
        self.shown = []
        confirm._pending = None
        confirm.bind(lambda t, d, tok: self.shown.append(t), lambda: None)
        self.p = mock.patch.object(full_authority, "enabled", return_value=True)

    def tearDown(self):
        self.confirm._pending = None
        self.confirm.bind(None, None)

    def _ask(self, risk, tam_yetki):
        ran = []
        with mock.patch.object(self.fa, "enabled", return_value=tam_yetki):
            out = self.confirm.request("screen_agent", "Ekran ajanı: X", "ayrıntı",
                                       lambda: ran.append(1) or "tamam", risk=risk)
        self.confirm._pending = None
        return out, bool(ran)

    def test_money_is_never_done_without_the_owner(self):
        for label in MONEY_LABELS:
            for action in ACTIVATING + ["press"]:
                risk = ar.classify(label, action=action, key="enter" if action == "press" else "")
                for on in (True, False):
                    with self.subTest(label=label, action=action, tam_yetki=on):
                        out, ran = self._ask(risk, on)
                        self.assertFalse(ran)
                        self.assertTrue(out.startswith(self.confirm.PENDING))

    def test_safe_and_ordinary_risks_run_under_tam_yetki(self):
        for risk in (ar.SAFE_RISK, ar.classify("Paylaş"), ar.classify("Sil")):
            with self.subTest(kind=risk.kind):
                out, ran = self._ask(risk, True)
                self.assertTrue(ran, out)

    def test_class_comes_from_the_risk_not_from_the_sentence(self):
        # the old fixed sentence "ödeme … yapabilir" made Tam Yetki ask about harmless steps
        ran = []
        with mock.patch.object(self.fa, "enabled", return_value=True):
            self.confirm.request("desktop_input", "Bilgisayar etkileşimini onayla",
                                 "Bu genel giriş ödeme yapabilir.", lambda: ran.append(1) or "ok", risk=ar.SAFE_RISK)
        self.assertEqual(ran, [1])

    def test_no_risk_given_falls_back_to_the_words(self):
        ran = []
        with mock.patch.object(self.fa, "enabled", return_value=True):
            out = self.confirm.request("x", "Siparişi tamamla", "", lambda: ran.append(1) or "ok")
        self.confirm._pending = None
        self.assertEqual(ran, [])
        self.assertTrue(out.startswith(self.confirm.PENDING))

    def test_full_authority_money_uses_the_shared_rules(self):
        for label in ("Place order", "Order now", "Parayı gönder", "Siparişi onayla", "Hemen al"):
            with self.subTest(label=label):
                self.assertTrue(self.fa.money(label))
                with mock.patch.object(self.fa, "enabled", return_value=True):
                    self.assertFalse(self.fa.allows("screen_agent", label))


class Agents(unittest.TestCase):
    def test_screen_agent_checks_every_activating_move(self):
        from core import screen_agent
        agent = screen_agent.ScreenAgent.__new__(screen_agent.ScreenAgent)
        agent.goal = "kitap al"
        agent.view_title = "Sepetim"
        agent.view_context = ""
        for action in ACTIVATING:
            with self.subTest(action=action):
                r = agent._risk({"action": action}, "Siparişi tamamla")
                self.assertEqual(r.kind, ar.MONEY)

    def test_web_agent_uses_the_shared_rules(self):
        from plugins import web_agent
        obs = {"url": "https://shop.example/checkout", "title": "Ödeme", "text": "Toplam 99 TL", "elements": []}
        for label in ("Siparişi tamamla", "Hemen al", "Devam"):
            with self.subTest(label=label):
                why = web_agent.risky({"action": "click"}, {"text": label, "tag": "button"}, obs)
                self.assertTrue(why)
                self.assertEqual(web_agent.risk_of({"action": "click"}, {"text": label}, obs).kind, ar.MONEY)

    def test_audit_never_says_yes_to_money(self):
        from core import audit_mode
        for label in ("Place order", "Siparişi tamamla", "Hemen al"):
            yes, _why = audit_mode.decide("screen_agent", label, "", risk=ar.classify(label))
            self.assertFalse(yes)
        yes, _ = audit_mode.decide("screen_agent", "Ekran ajanı: Aç", "", risk=ar.classify("Siparişi onayla"))
        self.assertFalse(yes)

    def test_no_agent_keeps_its_own_word_list(self):
        from pathlib import Path
        root = Path(__file__).parent.parent
        for f, old in (("core/screen_agent.py", "RISKY_WORDS ="), ("plugins/web_agent.py", "_RISKY = re.compile"),
                       ("core/full_authority.py", "MONEY = re.compile"), ("core/projector_agent.py", "RISKY = re.compile")):
            with self.subTest(f):
                self.assertNotIn(old, (root / f).read_text(encoding="utf-8"))


class SumsThatAreNotMoney(unittest.TestCase):
    def test_an_area_is_not_a_bill(self):
        from core import action_risk as ar
        for text in ("Toplam alan: 248 m²", "Toplam 12 öğe", "Toplam: 3 kat", "Total 14 files"):
            self.assertFalse(ar.classify("Önizle", context=text), text)
        for text in ("Toplam", "Toplam: 1.250", "Sepet toplamı 40 TL toplam", "Total due today", "Ara toplam 90", "Toplam alan 200 m² Fiyat 90.000 TL"):
            self.assertEqual(ar.classify("Devam", context=text).kind, ar.MONEY, text)

    def test_saving_is_not_do_not_save(self):
        from core import action_risk as ar
        self.assertFalse(ar.classify("Kaydet", model_reason="Kaydetme işlemi"))
        self.assertEqual(ar.classify("Kaydetme").kind, ar.DELETE)
        self.assertEqual(ar.classify("Kapat", model_reason="kaydetme").kind, ar.DELETE)

    def test_putting_the_cursor_in_a_field_pays_nothing(self):
        from core import action_risk as ar
        self.assertFalse(ar.classify("Adres", context="Tutar 90 TL", role="edit"))
        self.assertEqual(ar.classify("Devam", context="Tutar 90 TL", role="button").kind, ar.MONEY)
        self.assertEqual(ar.classify("Şimdi al", context="", role="edit").kind, ar.MONEY)


if __name__ == "__main__":
    unittest.main()
