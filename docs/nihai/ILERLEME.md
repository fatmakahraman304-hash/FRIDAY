# FRIDAY nihai çalışma — ilerleme

Kural: main'e dokunulmaz. Her iş ayrı dalda; hepsi `friday/nihai-entegrasyon` dalında birlikte denenir.
Açık tek PR **#387**; bütün iş onun içinde. #372–#386 ve #388 kapatıldı, dalları duruyor.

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
| 1.1 | Blender betik koruması (izin listesi, yol sınırı, sırsız ortam) | bitti | guvenlik/blender-betik-korumasi | [#372](https://github.com/fatmakahraman304-hash/JARV-S/pull/372) | gerçek bpy ile Blender testleri 123 geçti |
| 1.2 | Ortak para/risk modülü (core/action_risk.py) | bitti | guvenlik/para-risk | [#373](https://github.com/fatmakahraman304-hash/JARV-S/pull/373) | 60+ etiket × 9 hareket × Tam Yetki açık/kapalı: para onaysız geçiş 0 |
| 1.3 | Web kurulum bağlantısı onayı | bitti | guvenlik/kurulum-baglantisi | [#374](https://github.com/fatmakahraman304-hash/JARV-S/pull/374) | node'da sayfanın kendi kodu: iptalde ayar 0, istek 0 |
| 1.4 | Cihazlar arası komut kaybı | bitti | guvenlik/komut-kaybi | [#375](https://github.com/fatmakahraman304-hash/JARV-S/pull/375) | 2 cihaz × 100 komut, kararsız yazma: kayıp 0, çift 0 |
| 1.5 | Onay yarışı | bitti | guvenlik/onay-yarisi | [#376](https://github.com/fatmakahraman304-hash/JARV-S/pull/376) | yapay gecikmeyle 1.000 deneme: yanlış ret 0, onaysız geçiş 0 |

| 2.1 | Chrome köprüsü eşleştirme + iki yönlü HMAC | bitti | guvenlik/chrome-eslestirme | [#377](https://github.com/fatmakahraman304-hash/JARV-S/pull/377) | sahte istemci/sunucu reddedildi; uzantının kendi kodu node'da |
| 2.2 | Kod ajanı onayı (komut, paket, dosya özeti) | bitti | guvenlik/kod-ajani-onayi | [#378](https://github.com/fatmakahraman304-hash/JARV-S/pull/378) | farklı komut / yeni paket / değişen dosya ayrı ayrı yeniden soruluyor |
| 2.3 | İmza kapısı (Windows + güvenlik + kilit yeşil olmadan imza yok) | bitti | guvenlik/imza-kapisi | [#379](https://github.com/fatmakahraman304-hash/JARV-S/pull/379) | iş akışı testi; gerçek GitHub koşusu birleştirmeden sonra görülecek |
| 2.4 | Ortak hafızayı şifrele (AES-256-GCM), kurtarma kodu, yedek | bitti | guvenlik/hafiza-sifreleme | [#380](https://github.com/fatmakahraman304-hash/JARV-S/pull/380) | PC, web ve Java aynı biçimi okuyor; sahte GitHub'da kayıpsız geçiş. Gerçek hesapta denenmedi |
| 2.5 | Web sayfası: sıkı içerik politikası, kaçırma, bağlantı süzgeci | bitti | guvenlik/web-sertlestirme | [#381](https://github.com/fatmakahraman304-hash/JARV-S/pull/381) | gerçek Chrome'da kötü adlarla betik çalışması 3–4 → 0 |
| 2.6–2.7 | Panel oturumlarını tek düğmeyle kapatma; kayıtlarda gizli bilgi temizliği | bitti | guvenlik/panel | [#382](https://github.com/fatmakahraman304-hash/JARV-S/pull/382) | kendi sunucusunda 3 bağlı cihaz aynı anda düştü |
| 3 | Türkçe niyet: soru / buyruk / koşul / olumsuz | bitti | ses/niyet | [#383](https://github.com/fatmakahraman304-hash/JARV-S/pull/383) | hiç bakılmamış sette ilk bakışta %98,2; buyruk sanılan soru 0 |
| 6 | Mimari: döndür, aynala, yöne çevir hesapla; yalnız söyleneni değiştir | bitti | mimari/dondur-aynala | [#384](https://github.com/fatmakahraman304-hash/JARV-S/pull/384) | 25 bina × 5 hareket: duvar, kapı, menteşe, mobilya, tesisat, çatı ≤ 1 cm; gerçek Blender'da 5 bina |

| 9 | Denetim: 167 özelliğin her biri gerçekten deneniyor; bozulan yakalanıyor | bitti | denetim/gercek-deneme | [#385](https://github.com/fatmakahraman304-hash/JARV-S/pull/385) | 112 deneme, internet kapalı kopyada ~30 sn. 267 kasıtlı bozmanın 243'ü yakalandı |
| 8, 10 | Durum dosyaları kesinti / dolu disk / bozulmaya dayanıklı; dış metin her kanalda "veri" diye işaretli | bitti | saglamlik/dosyalar | [#386](https://github.com/fatmakahraman304-hash/JARV-S/pull/386) | yazarken 20 kez öldürülen süreçte dosya hep sağlam; 9 kanalda komut enjeksiyonu testi |
| 11 | Kaçan bozulmalar için 25 yeni deneme; gerçek Windows'ta çıkan hatalar | bitti | denetim/kalan-bosluklar | [#388](https://github.com/fatmakahraman304-hash/JARV-S/pull/388) | 137 deneme; denemeye bağlı 252 parçanın 252'si bozulunca yakalandı |
| 12 | Temizlik, filmdeki FRIDAY üslubu, telefon / tablet / TV / projeksiyon arayüzü, şantiye hesapları | bitti | temizlik/cop | #387 içinde | yeni 10 parça bilerek bozuldu, 10'u yakalandı |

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

### PR'lar açılınca gerçek Windows'ta ve yeni denemelerde bulunan hatalar

- Bilgisayar yeni açıldıysa Chrome eşleştirme sorusu ilk 10 dakika **hiç çıkmıyordu**; sistem uyarıları da gecikiyordu.
- Sistem denetiminden sonra eklentiler belleğe ikinci kez yükleniyordu: "Blender'ı durdur" boştaki kopyaya gidebiliyordu.
- Ekran görüntüsü bir kez alınamazsa FRIDAY bağlantı yenilenene kadar ekrana bir daha bakmıyordu.
- Windows'ta program çıktısındaki tek bir bilinmeyen harf bütün cevabı kaybettiriyordu; çalıştırılan kodun Türkçe yazısı bozuluyordu.
- Ekran kartı sürücüsü çizerken çökerse render hiç yapılmıyordu; artık işlemciyle yeniden çiziliyor ve bu söyleniyor.
- Gemini hesabı değişirken Chrome penceresi eski sayfada takılabiliyordu ve "ikinci hesap oturum açmamış" deniyordu; artık yeni pencere açılıyor.
- Her mimari proje çizildiğinde yaklaşık 1 GB bellek alınıp geri verilmiyordu; paftalar artık tek tek yazılıyor (3.179 MB → 327 MB).
- Mola, toplantı ve su kaçağı uyarılarında modele "Efendim, çalışıyorsunuz" örneği veriliyordu; artık "patron" ve "sen".

**Birleştirme sırası.** 1.1–2.3 birbirinden bağımsız. 2.4'ten sonrakiler üst üste açıldı: her dal kendinden
öncekilerin hepsini içerir. En kolayı: yalnız `friday/nihai-entegrasyon` dalını birleştirmek (hepsi orada).

**Gerçek Windows + gerçek Blender 5.3 (GitHub, 2026-12-22): 2402 test, 16 atlandı, 0 hata.** Main'in son koşusunda bu iş 4 hatayla kırmızıydı.

Entegrasyon (`friday/nihai-entegrasyon`, bütün dallar): **2338 geçti, 87 atlandı** (Linux, 2026-12-22).
Atlananlar Windows'a özgü ya da Blender isteyen testler; Blender testleri ayrıca gerçek Blender ile çalıştırıldı.
Bu makinede (8 GB) tam takım tek süreçte öldürülüyor; 8 parçada sırayla çalıştırılıyor.

## Aynı çekirdek, insan gibi konuşma, birbirine bağlı cihazlar (dal `cihaz/ayni-cekirdek`)

- Telefon, tablet, TV, projeksiyon, saat ve panelde ortadaki yuvarlak laptoptaki çekirdeğin aynısı. İki çizim test içinde resim resim karşılaştırılıyor.
  Mavi halka laptopun gerçek işlemcisi, sarı halka belleği; laptop kapalıysa boş.
- Konuşma tarifi baştan yazıldı: durum raporu yerine doğal cümle, önce kullanıcı. Uyarı ve dürüst itiraz aynen duruyor; övgü ve uydurma duygu yasak.
- Her oturum, telefonda da, kullanıcının o anını biliyor: saat, ne kadardır çalıştığı, yaklaşan teslim, sıradaki hatırlatma, açık işler.
- Yeni: **teslim takvimi** (kalan gün, geriye doğru plan; 7, 3, 1 gün kala ve o gün birer kez uyarı) ve **şantiye defteri** (telefonda not, laptopta Word raporu).
- Bulunan kopukluklar: laptopta verilen sürekli talimat ("daha kısa konuş") öbür cihazlara hiç gitmiyordu; telefonda kaydedilen yer laptopun haritasında
  açılmıyordu; öğrenilen araç onaylanırken yerleşik ad koruması çalışmıyordu; TV'de modüller açılınca çekirdeğin üstü kesiliyordu. Hepsi düzeltildi.

## Rölöve (dal `cihaz/rolove`)

- Telefonda mekân ölçüsü yazılır; laptop aynı ölçülerden formüllü metraj Excel'i, gerçek ölçülü DXF ve mimari araca verilecek plan tarifini çıkarır.
- Bulunan hata: telefonda 80'den çok kayıt olunca kullanıcının adı ve tercihleri konuşmadan düşüyordu; laptopta da yeni notlar yakınlarını dışarı itebiliyordu. Düzeltildi.

## Kendini dinleme (dal `konusma/kendini-dinle`)

- FRIDAY son 14 gerçek cevabını sayar: etiketle konuşma, telgraf cümlesi, tekrar eden giriş, fazla "patron", ünlem, her cevabı teklifle bitirme.
  Alışkanlık varsa sonraki oturuma düzeltmesi söylenir; sistem denetiminde de görünür. Model kullanmaz, bilgisayardan bir şey çıkmaz. Telefonda da aynı.
- Yeni tarzın gerçek seste tutup tutmadığı ilk sohbetten sonra bu satırdan okunacak.

## Yarım yüklenen araçlar (dal `denetim/yarim-yukleme`)

- Denetim birkaç satırı aynı anda çalıştırırken araç listesi yarım yüklenmişken okunabiliyordu; eksik liste saklandığı için sağlam araçlar
  FRIDAY yeniden başlatılana kadar "KOPUK" görünüyordu. Artık her dosya bir kez ve tam yüklenir (core/one_load.py). Üç test hatayı önce gösterdi.

## Telefonda teslim uyarısı (dal `telefon/teslim-uyarisi`)

- Teslim yaklaşınca, FRIDAY sayfası açıkken telefon da haber verir. Söylendiği bilgisi ortak hafızada; telefonun söylediğini laptop yinelemez.

- Laptop açık ama başında kimse yoksa uyarı telefona bildirim olarak gider; sayfa kapalı olsa da. Bildirim ulaşmazsa söylenmemiş sayılır.

## Güncelleme provası (dal `guncelleme/prova`)

- Laptoptaki sürümün **kendi güncelleyicisi** bu dalın birleşmiş hâliyle çalıştırıldı. İlk denemede güncellemeyi reddetti: requirements.txt'te bir paketin adı
  değişmişti. Eski ad geri kondu, tests/test_update_from_the_field.py bunu artık bekliyor.
- Sonra zip ve git yolu baştan sona geçti: kişisel dosyalar yerinde, yeni sürüm eski hafızayla açılıyor. Linux'ta denendi, laptopta değil.

## Yapılmadı / burada denenemedi

- Yeni konuşma tarzı gerçek sesli oturumda duyulmadı; yalnız modele giden tarif denetlendi.
- Sizin laptopunuz (Windows denemesi GitHub'ın bilgisayarında yapıldı), mikrofon, Chrome eşleştirmesi, telefon, TV, projeksiyon ve gerçek hesaplar.
- Alıcı APK 6.4 GitHub'da derlendi (imzasız); hiçbir cihaza kurulmadı.
- Açılış, GitHub'ın Windows'unda ölçüldü: ilk pencere 1,5–1,7 sn (ilk açılış 4,1 sn). Sizin laptopunuzda ve boşta işlemci / bellek ölçülmedi.
- Büyük dosyaların bölünmesi (main.py, dev_agent.py): davranış değiştirmeyen ama riskli bir iş; yapılmadı.
- Araç tarifleri modele yaklaşık 32 bin jeton tutuyor (92 araç); kısaltılmadı, çünkü doğru aracı seçme başarısı gerçek modelle
  ölçülmeden kısaltmak riskli.

## SIRADAKİ TEK ADIM

Kullanıcı eve gelince: `friday/nihai-entegrasyon` main'e birleştirilir, laptopta `docs/nihai/LAPTOP-DENEMESI.md` yapılır.
