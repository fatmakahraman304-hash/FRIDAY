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
| 2.4 | Ortak hafızayı şifrele (AES-256-GCM), kurtarma kodu, yedek | bitti | guvenlik/hafiza-sifreleme | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/hafiza-sifreleme) | PC, web ve Java aynı biçimi okuyor; sahte GitHub'da kayıpsız geçiş. Gerçek hesapta denenmedi |
| 2.5 | Web sayfası: sıkı içerik politikası, kaçırma, bağlantı süzgeci | bitti | guvenlik/web-sertlestirme | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/web-sertlestirme) | gerçek Chrome'da kötü adlarla betik çalışması 3–4 → 0 |
| 2.6–2.7 | Panel oturumlarını tek düğmeyle kapatma; kayıtlarda gizli bilgi temizliği | bitti | guvenlik/panel | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...guvenlik/panel) | kendi sunucusunda 3 bağlı cihaz aynı anda düştü |
| 3 | Türkçe niyet: soru / buyruk / koşul / olumsuz | bitti | ses/niyet | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...ses/niyet) | hiç bakılmamış sette ilk bakışta %98,2; buyruk sanılan soru 0 |
| 6 | Mimari: döndür, aynala, yöne çevir hesapla; yalnız söyleneni değiştir | bitti | mimari/dondur-aynala | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...mimari/dondur-aynala) | 25 bina × 5 hareket: duvar, kapı, menteşe, mobilya, tesisat, çatı ≤ 1 cm; gerçek Blender'da 5 bina |

| 9 | Denetim: 167 özelliğin her biri gerçekten deneniyor; bozulan yakalanıyor | bitti | denetim/gercek-deneme | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...denetim/gercek-deneme) | 112 deneme, internet kapalı kopyada ~30 sn. 267 kasıtlı bozmanın 243'ü yakalandı |
| 8, 10 | Durum dosyaları kesinti / dolu disk / bozulmaya dayanıklı; dış metin her kanalda "veri" diye işaretli | bitti | saglamlik/dosyalar | [aç](https://github.com/fatmakahraman304-hash/JARV-S/compare/main...saglamlik/dosyalar) | yazarken 20 kez öldürülen süreçte dosya hep sağlam; 9 kanalda komut enjeksiyonu testi |

### Aşama 9'da denerken bulunan ve düzeltilen hatalar

- CSV dosyaları **hiç açılmıyordu**; sıralanan Excel aslında bozuk bir dosyaydı. Artık ek paket gerekmeden okunuyor (`core/table.py`).
- ffmpeg başarısız olsa da "kaydedildi" deniyordu; ses kırpma kurulu olmayan bir pakete bağlıydı.
- Uçuş araması ne istenirse istensin içinde **15 Mart 2025 İstanbul–Londra** kodu taşıyordu; anlaşılmayan tarihte sessizce bugünü arıyordu.
- Olmayan pencere için "öne geldi" deniyordu.
- Kapatma, program sonlandırma ve geçici dosya silmede modelin "kullanıcı onayladı" demesi yetiyordu; artık onay ekranda.
- Akıllı evde komut gönderilip bırakılıyordu; artık cihaz geri okunuyor, tepki vermeyen söyleniyor.
- Şezlonglar havuza ters bakıyordu ve sırtlıkları yan yatıyordu.
- Bozulan rutin dosyası bir sonraki kayıtta bütün rutinleri siliyordu.
- Aynı web sayfası farklı adresle iki ayrı kaynak sayılıyordu.

**Birleştirme sırası.** 1.1–2.3 birbirinden bağımsız. 2.4'ten sonrakiler üst üste açıldı: her dal kendinden
öncekilerin hepsini içerir. En kolayı: yalnız `friday/nihai-entegrasyon` dalını birleştirmek (hepsi orada).

Entegrasyon (`friday/nihai-entegrasyon`, bütün dallar): **2285 geçti, 87 atlandı, 0 kaldı** (Linux, 2026-12-22, temiz koşu).
Atlananlar Windows'a özgü ya da Blender isteyen testler; Blender testleri ayrıca gerçek Blender ile çalıştırıldı.
Bu makinede (8 GB) tam takım tek süreçte öldürülüyor; 8 parçada sırayla çalıştırılıyor.

## Yapılmadı / burada denenemedi

- Gerçek Windows laptop, mikrofon, Chrome eşleştirmesi, telefon, TV, projeksiyon ve gerçek hesaplar.
- Alıcı APK 6.4 derlenmedi (Android SDK yok); GitHub iş akışı derler.
- Açılış süresi, boşta işlemci ve bellek ölçümü (laptop gerekir).
- Büyük dosyaların bölünmesi (main.py, dev_agent.py): davranış değiştirmeyen ama riskli bir iş; yapılmadı.
- Araç tarifleri modele yaklaşık 32 bin jeton tutuyor (92 araç); kısaltılmadı, çünkü doğru aracı seçme başarısı gerçek modelle
  ölçülmeden kısaltmak riskli.

## SIRADAKİ TEK ADIM

Kullanıcı eve gelince: `friday/nihai-entegrasyon` main'e birleştirilir, laptopta `docs/nihai/LAPTOP-DENEMESI.md` yapılır.
