# Main'e alma sırası

> 25.12.2026: aşağıdakilerin hepsi #451 ve #452 ile main'e alındı. Bu sayfa nasıl yapıldığının kaydıdır.

Yalnız sahibi evdeyken ve "al" dediğinde. Her çalışma ayrı PR'da bekler; sağlamlaştırma turları zincirdir, en yenisi öncekilerin hepsini içerir.

1. **Sağlamlaştırma:** açık olan en yüksek numaralı `friday/saglamlastir-N` PR'ı (#427'den bu yana bütün turlar içinde).
2. **Kulak sınavı:** #449. Sağlamlaştırma 34'ün üstüne kurulu. Çakışan tek dosya `docs/FRIDAY_OZELLIKLER.md` (yeniden üretilir). Kendi testlerinde `hearing` aracı için üç eksik vardı (denetim denemesi, ekran kararı, "test" ve "stop"
   denemeleri); almadan önce tamamlanmış olmalı.
3. **Yeni yüz:** #443. Çakışma yok.
4. **Ofis çizim standardı:** #445. Çakışan tek dosya `docs/FRIDAY_OZELLIKLER.md`; elle birleştirilmez, yeniden üretilir.
5. **Skydive:** #433, yalnız ayrıca isterse. `core/trials/__init__.py` içindeki `MODULES` satırında iki listenin birleşimi kalır; liste dosyası yeniden üretilir.

Listeyi üretme: `PYTHONPATH=. python -c "from core import feature_catalog as fc; import pathlib; pathlib.Path('docs/FRIDAY_OZELLIKLER.md').write_text(fc.markdown(), encoding='utf-8')"`

25.12.2026'da beşi bu sırayla birleştirilip bütün testler koşuldu; #449'un kendi üç eksiği dışında hepsi geçti (Linux; klasör `/tmp` içinde olduğu için `test_audit_security` dışında). Birleştirmeden sonra testler ve tam Windows koşusu yeniden yapılır.
Sonra `LAPTOP-DENEMESI.md`.
