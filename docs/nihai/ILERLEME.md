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
| 1.1 | Blender betik koruması (izin listesi, yol sınırı, sırsız ortam) | bitti | guvenlik/blender-betik-korumasi | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/blender-betik-korumasi) | gerçek bpy ile Blender testleri 123 geçti |
| 1.2 | Ortak para/risk modülü (core/action_risk.py) | bitti | guvenlik/para-risk | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/para-risk) | 60+ etiket × 9 hareket × Tam Yetki açık/kapalı: para onaysız geçiş 0 |
| 1.3 | Web kurulum bağlantısı onayı | bitti | guvenlik/kurulum-baglantisi | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/kurulum-baglantisi) | node'da sayfanın kendi kodu: iptalde ayar 0, istek 0 |
| 1.4 | Cihazlar arası komut kaybı | bitti | guvenlik/komut-kaybi | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/komut-kaybi) | 2 cihaz × 100 komut, kararsız yazma: kayıp 0, çift 0 |
| 1.5 | Onay yarışı | bitti | guvenlik/onay-yarisi | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/onay-yarisi) | yapay gecikmeyle 1.000 deneme: yanlış ret 0, onaysız geçiş 0 |

| 2.1 | Chrome köprüsü eşleştirme + iki yönlü HMAC | bitti | guvenlik/chrome-eslestirme | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/chrome-eslestirme) | sahte istemci/sunucu reddedildi; uzantının kendi kodu node'da |
| 2.2 | Kod ajanı onayı (komut, paket, dosya özeti) | bitti | guvenlik/kod-ajani-onayi | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/kod-ajani-onayi) | farklı komut / yeni paket / değişen dosya ayrı ayrı yeniden soruluyor |
| 2.3 | İmza kapısı (Windows + güvenlik + kilit yeşil olmadan imza yok) | bitti | guvenlik/imza-kapisi | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/imza-kapisi) | iş akışı testi; gerçek GitHub koşusu birleştirmeden sonra görülecek |
| 2.4 | Ortak hafızayı şifrele (AES-256-GCM) | sırada | guvenlik/hafiza-sifreleme | — | — |
Entegrasyon (`friday/nihai-entegrasyon`, Aşama 1 + 2.1–2.3): **2189 geçti, 86 atlandı, 0 kaldı** (Linux, 2026-12-22).
Not: bu makinede (8 GB) tam takım 5,5–6,5 GB bellek kullanıyor; iki kez başka testlerle aynı anda çalışınca bellek yetmedi. En ağır testler video_studio ve ui_tour; tam takımı tek başına çalıştırın.

## SIRADAKİ TEK ADIM

2.4: `guvenlik/hafiza-sifreleme` — gist'teki kişisel veriyi cihazda AES-256-GCM ile şifrele (PC: cryptography, web: WebCrypto); kayıpsız geçiş + yedek; önce başarısız test.
