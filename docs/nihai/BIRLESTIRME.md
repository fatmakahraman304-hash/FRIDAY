# Main'e alma sırası

Yalnız sahibi evdeyken ve "al" dediğinde. Her çalışma ayrı PR'da bekler; sağlamlaştırma turları zincirdir, en yenisi öncekilerin hepsini içerir.

1. **Sağlamlaştırma:** açık olan en yüksek numaralı `friday/saglamlastir-N` PR'ı (#427'den bu yana bütün turlar içinde).
2. **Yeni yüz:** #443. Çakışma yok.
3. **Ofis çizim standardı:** #445. Çakışan tek dosya `docs/FRIDAY_OZELLIKLER.md`; elle birleştirilmez, yeniden üretilir.
4. **Skydive:** #433, yalnız ayrıca isterse. `core/trials/__init__.py` içindeki `MODULES` satırında iki listenin birleşimi kalır; liste dosyası yeniden üretilir.

Listeyi üretme: `PYTHONPATH=. python -c "from core import feature_catalog as fc; import pathlib; pathlib.Path('docs/FRIDAY_OZELLIKLER.md').write_text(fc.markdown(), encoding='utf-8')"`

25.12.2026'da dördü bu sırayla birleştirilip bütün testler koşuldu, hepsi geçti (Linux; klasör `/tmp` içinde olduğu için `test_audit_security` dışında). Birleştirmeden sonra testler ve tam Windows koşusu yeniden yapılır.
Sonra `LAPTOP-DENEMESI.md`.
