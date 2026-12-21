# FRIDAY nihai çalışma — ilerleme

Kural: main'e dokunulmaz. Her iş ayrı dalda; hepsi `friday/nihai-entegrasyon` dalında birlikte denenir.
PR'lar GitHub'ın "Create pull request" bağlantısıyla açılır (bu ortamın GitHub anahtarı PR açamıyor;
bkz. KARARLAR.md).

## Başlangıç fotoğrafı (Aşama 0)

- main: `fcebc0f` (2026-12-21).
- Tüm testler (main, Linux): **2111 geçti, 86 atlandı, 0 kaldı**.
  Atlanma nedenleri: Windows'a özgü testler (DPAPI, CIM, pythonw, güç), PATH'te gerçek `blender`
  olmaması (Blender testleri ayrıca bpy taklit komutuyla çalıştırıldı), node/headless tarayıcı yok,
  isteğe bağlı paketler (numpy, cv2, cryptography), elle çalıştırılan Blender testi, bu platformda
  kum havuzu yalıtımı yok.
- Özellik durumu (docs/nihai/OZELLIKLER.md, 154 özellik): kanıtlandı 14 · kısmi 139 · cihaz/hesap gerekli 1 · bozuk 0.
  "Kısmi" = yalnız aracın sese bağlı olduğu ve kodun var olduğu denetleniyor; uçtan uca denetim yok.
- Ölçümler (açılış, boşta CPU/bellek, ilk yanıt): **henüz alınmadı.** Bu Linux makinesinde ekran,
  mikrofon ve Gemini anahtarı yok; ölçüm Windows CI'da ya da kullanıcının laptopunda alınacak.

## İşler

| Aşama | İş | Durum | Dal | PR | Son test |
|---|---|---|---|---|---|
| 1.1 | Blender betik koruması (izin listesi, yol sınırı, sırsız ortam) | bitti | guvenlik/blender-betik-korumasi | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/blender-betik-korumasi) | tüm testler 2121/2122 → düzeltildi; gerçek bpy ile Blender testleri 123 geçti |
| 1.2 | Ortak para/risk modülü (core/action_risk.py) | sırada | guvenlik/para-risk | — | — |
| 1.3 | Web kurulum bağlantısı onayı | bekliyor | — | — | — |
| 1.4 | Cihazlar arası komut kaybı | bekliyor | — | — | — |
| 1.5 | Onay yarışı | bekliyor | — | — | — |

## SIRADAKİ TEK ADIM

1.2: `guvenlik/para-risk` dalını main'den aç; core/action_risk.py için 60+ etiketlik başarısız tabloyu yaz.
