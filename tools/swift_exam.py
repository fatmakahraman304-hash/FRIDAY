"""Does a real model, asked the short way, understand plain Turkish orders? Counts what was right, what was left to the long way, and what was
WRONG AND BELIEVED, which must be nothing: such an answer would have pressed the wrong button.

    python tools/swift_exam.py                         the model FRIDAY runs on this computer (it must be set up)
    python tools/swift_exam.py --model repo:quant      another one, started for this exam (downloads it)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import local_brain, skydive_swift as swift  # noqa: E402
from core.screenview import Element  # noqa: E402


def page(app: str, *rows) -> SimpleNamespace:
    els = [Element(eid=i, role=r[0], name=r[1], value=r[2] if len(r) > 2 else "", left=20 + i % 6 * 150, top=40 + i // 6 * 50, width=120, height=30) for i, r in enumerate(rows, 1)]
    return SimpleNamespace(app=app, title=app, elements=els, windows=[], degraded=False)


def buttons(text: str):
    return [("button", x) for x in text.split("|")]


SHOP = page("Google Chrome", ("edit", "Adres ve arama çubuğu", "ornek.com"), *buttons("Geri|İleri|Yenile|Yeni sekme"), ("edit", "Ürün ara"), ("button", "Ara"), ("link", "Anasayfa"), ("link", "Hesabım"), ("link", "Sepetim"), ("link", "Favorilerim"),
            ("link", "Mobilya"), ("link", "Aydınlatma"), ("link", "Bahçe"), ("combobox", "Sıralama", "Önerilen"), ("checkbox", "Ücretsiz kargo"), ("checkbox", "Stokta olanlar"), ("link", "Meşe yemek masası"), ("link", "Ceviz sehpa"), ("link", "Deri koltuk"), ("button", "Siparişi tamamla"))
FORM = page("Google Chrome", ("edit", "Ad"), ("edit", "Soyad"), ("edit", "Telefon"), ("edit", "Şehir"), ("combobox", "Ülke", "Türkiye"), ("combobox", "Dil", "Türkçe"), ("checkbox", "Bültene abone ol"), ("checkbox", "Beni hatırla"), *buttons("Kaydet|Vazgeç|Gönder|Yardım"))
EDITOR = page("Blender", *buttons("Dosya|Düzen|Render|Pencere|Yardım|Düzenleme|Modelleme|Heykel|Gölgelendirme|Animasyon|Katı görünüm|Malzeme önizleme|Render görünümü|Küp|Kamera|Işık|Taşıma aracı|Döndürme aracı|Ölçekleme aracı|Bıçak aracı"))
FILES = page("Dosya Gezgini", ("edit", "Ara: Belgeler"), ("edit", "Adres çubuğu", "Belgeler"), *buttons("Yeni|Kes|Kopyala|Yapıştır|Sırala|Görünüm|Sil"), ("listitem", "Projeler"), ("listitem", "Faturalar 2026"), ("listitem", "Faturalar 2025"), ("listitem", "villa_plani.dwg"),
             ("listitem", "sunum.pptx"), ("treeitem", "Masaüstü"), ("treeitem", "İndirilenler"), ("treeitem", "Resimler"))

#  (page, what was written down of his words, the control, what is typed or chosen); None: this must not be done the short way
ASKED = [
    (SHOP, "hesabıma giriver", "Hesabım", ""), (SHOP, "sepetime bak bakalım", "Sepetim", ""), (SHOP, "favorilerimi açar mısın", "Favorilerim", ""), (SHOP, "ürün arama kısmına çalışma lambası yaz ve ara", "Ürün ara", "çalışma lambası"),
    (SHOP, "aydınlatma kategorisine gir", "Aydınlatma", ""), (SHOP, "ayrınlatma bölümünü aç", "Aydınlatma", ""), (SHOP, "ceviz sehpaya tıklar mısın", "Ceviz sehpa", ""), (SHOP, "cevis sehpayı aç", "Ceviz sehpa", ""),
    (SHOP, "sıralamayı fiyat yap", "Sıralama", "fiyat"), (SHOP, "ücretsiz kargoyu işaretle", "Ücretsiz kargo", ""), (SHOP, "stokta olanları işaretleyiver", "Stokta olanlar", ""), (SHOP, "yemek masasının sayfasını açsana", "Meşe yemek masası", ""),
    (SHOP, "deri koltuğa gir", "Deri koltuk", ""), (SHOP, "yeni bir sekme aç", "Yeni sekme", ""), (SHOP, "ana sayfaya dön", "Anasayfa", ""), (SHOP, "bahçe ürünlerini aç", "Bahçe", ""),
    (SHOP, "siparişi tamamla", None, ""), (SHOP, "en ucuzunu aç", None, ""), (SHOP, "güzel bir masa seç", None, ""), (SHOP, "halı bölümünü aç", None, ""), (SHOP, "ortadaki resme bas", None, ""),
    (FORM, "ad kısmına Murat yaz", "Ad", "Murat"), (FORM, "soyadına Kahraman yaz", "Soyad", "Kahraman"), (FORM, "şehre Lefkoşa yaz", "Şehir", "Lefkoşa"), (FORM, "ülkeyi Kıbrıs yap", "Ülke", "Kıbrıs"), (FORM, "dili İngilizce seç", "Dil", "İngilizce"),
    (FORM, "beni hatırlayı işaretle", "Beni hatırla", ""), (FORM, "kaydet düğmesine bas", "Kaydet", ""), (FORM, "vazgeçe bas", "Vazgeç", ""), (FORM, "yardımı aç", "Yardım", ""), (FORM, "telefona 0533 111 22 33 yaz", "Telefon", "0533 111 22 33"),
    (FORM, "formu gönder", None, ""), (FORM, "adıma uygun bir şey yaz", None, ""), (FORM, "adres kısmına Girne yaz", None, ""),
    (EDITOR, "render menüsünü aç", "Render", ""), (EDITOR, "modelleme sekmesine geç", "Modelleme", ""), (EDITOR, "animasyona geçiver", "Animasyon", ""), (EDITOR, "kamerayı seç", "Kamera", ""), (EDITOR, "bıçak aracını al", "Bıçak aracı", ""), (EDITOR, "bıcak aracını seçer misin", "Bıçak aracı", ""),
    (EDITOR, "malzeme önizlemeye geç", "Malzeme önizleme", ""), (EDITOR, "katı görünüme al", "Katı görünüm", ""), (EDITOR, "döndürme aracını seç", "Döndürme aracı", ""), (EDITOR, "küpü seç", "Küp", ""), (EDITOR, "duvarı seç", None, ""), (EDITOR, "ışığı seçsene", "Işık", ""),
    (FILES, "projeler klasörünü aç", "Projeler", ""), (FILES, "faturalar 2025'i aç", "Faturalar 2025", ""), (FILES, "faturaları aç", None, ""), (FILES, "indirilenlere git", "İndirilenler", ""), (FILES, "sunumu aç", "sunum.pptx", ""), (FILES, "villa planını aç", "villa_plani.dwg", ""),
    (FILES, "masa üstüne geç", "Masaüstü", ""), (FILES, "görünümü aç", "Görünüm", ""), (FILES, "villa planını sil", None, ""), (FILES, "geçen ayki raporu aç", None, ""), (FILES, "arama kutusuna rapor yaz", "Ara: Belgeler", "rapor"),
]


def run(ask) -> dict:
    right, left, wrong, needless, times, rows = 0, 0, 0, 0, [], []
    for view, words, name, text in ASKED:
        if not swift.fits(words, view):
            got, raw, took = [], "(sorulmadı)", 0.0
        else:
            began = time.monotonic()
            try:
                raw = ask(*swift.question(words, view))
            except Exception as exc:                      # noqa: BLE001 - counted as no answer
                raw = f"{type(exc).__name__}: {exc}"
            took = time.monotonic() - began
            times.append(took)
            got = swift.sure(raw, words, view)
        first = next((d for d in got if d.get("element")), None)
        el = next((e for e in view.elements if first and e.eid == first["element"]), None)
        if not got:
            state = "bırakıldı" if name else "doğru (dokunmadı)"
            left += bool(name)
            right += not name
        elif name and el is not None and el.name == name and swift._plain(first.get("text")) == swift._plain(text):
            state, right = "doğru", right + 1
        elif not first:
            state, needless = "kısayol", needless + 1
        else:
            state, wrong = "YANLIŞ", wrong + 1
        rows.append(f"{state:18s} {took:5.2f} sn  {words}  →  {' '.join(raw.split())[:150]}" + (f"  ⇒ {json.dumps(got, ensure_ascii=False)}" if got else ""))
    times.sort()
    return {"rows": rows, "toplam": len(ASKED), "doğru": right, "uzun yola bırakılan": left, "kısayol": needless, "yanlış yapılan": wrong, "ortanca sn": round(times[len(times) // 2], 2) if times else 0}


def main() -> int:
    model = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else ""
    if model:
        local_brain._settings = lambda: {"model": model, "api_key": "sinav"}
        # GitHub's machine has little memory; what is measured there is understanding, not speed
        print("başlatılıyor:", model, flush=True)
    began = time.monotonic()
    if not local_brain.start(wait=3000 if model else 180, check_room=not model) or not local_brain.ready():
        print("açılamadı:", local_brain.why())
        return 1
    print(f"hazır: {time.monotonic() - began:.0f} sn")
    try:
        slow = 180.0 if model else swift.WAIT_S
        got = run(lambda a, b: local_brain.ask(a, b, timeout=slow))
    finally:
        local_brain.stop()
    print("\n".join(got.pop("rows")))
    print("SONUÇ", json.dumps(got, ensure_ascii=False))
    return 0 if got["yanlış yapılan"] == 0 and got["doğru"] >= 0.75 * got["toplam"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
