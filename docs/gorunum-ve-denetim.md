# FRIDAY'in görünümü ve sistem denetimi

## Görünüm
- **Üç çekirdek:** Kor (turuncu, varsayılan), Fırtına (mavi) ve Kristal (mor). Ayarlar → Görünüm'den seçilir;
  düğmeler, paneller, hologram ve Kod Ajanı seçilen çekirdeğin rengine geçer. Renklerin tek kaynağı `core/look.py`.
- **Çizim:** masaüstünde `gui/reactor.py`, telefon ve diğer ekranlarda `web/reactor.js`. İkisi aynı çizimdir;
  `tests/test_same_core.py` resimleri karşılaştırır. Dıştaki iki uzun yay işlemci ve bellek yüküdür, çubuklar sesi izler.
- **Hologram:** sağ üstteki düğme çekirdeğin yerine FRIDAY'in yüzünü getirir. Karşıya bakar, konuşurken dudakları
  oynar, göz kırpar. Nasıl yapıldığı: `tools/friday_face/README.md`.
- **Açılış:** ışık toplanır, halkalar yerine oturur, "FRIDAY açılıyor" yazar. Tıklama ya da tuş geçer; Ayarlar'dan kapatılır.
- **Düzen:** altta beş düğme, mikrofon, beş düğme. Açılan panel sağda durur, çekirdek solda küçülür; küçük çekirdeğe
  basmak ana ekrana döndürür. Ana ekranda yazmaya başlayınca Konuşmalar açılır.
- **Ayarlar → Paneller:** açılabilen her şey tek listede.
- **Web kabuğu:** `web/stark.js` çekirdeğin yanına görünüm düğmelerini koyar; seçim o cihazda kalır.

## Sistem denetimi (`denetim.html`)
Web uygulamasında **04 DENETİM** düğmesi ya da doğrudan
`https://<kullanıcı>.github.io/FRIDAY/denetim.html` açılır. Sayfa kendini
otomatik dener:

1. Bütün dosyalar ve yayın sürümü
2. Her JavaScript modülünün sözdizimi, manifest, tema, çevrimdışı önbellek
3. Gerçek uygulamayı gizli bir çerçevede **boş, geçici bir profille**
   (`?selftest=1`) açar: modüller, kimlik, çekirdeğin çizimi, kontroller
4. Bütün panelleri tek tek açıp kapatır; durum geçişleri
5. Telefon, tablet, TV, projeksiyon ve saat görünümlerinde taşma/mikrofon/düzen
6. Bu tarayıcının yetenekleri (HTTPS, mikrofon izni, Türkçe ses, WebGL…)
7. Ağ servisleri (Gemini, GitHub, Open-Meteo, Frankfurter, ntfy)
8. Kişisel kurulum: Gemini anahtarı geçerli mi, beyin gerçekten cevap veriyor mu,
   ortak hafıza (gist) açılıyor mu — anahtarlar ekrana yazılmaz

Sonuç `window.FRIDAY_SELFTEST` nesnesinde de durur; **Raporu kopyala** düz
metin rapor verir. Denetim kayıtlı ayarlara hiçbir şey yazmaz.

## Sistem denetimi (masaüstü)

Alttaki kalkan düğmesiyle açılır (`gui/audit_page.py`, `core/system_audit.py`). Kendiliğinden başlamaz: **Başlat** ile
çalışır, **Durdur** ile hemen durur; sesle "bütün özelliklerini denetle" de başlatır. Çalışırken çekirdeğin çizimi durur,
gizli sayfalar bellekten atılır, denemeler üçer üçer koşar; ekran kartı ve bellek boşta kalır.
Her kırmızı satırın altında ne yapılacağı yazar; **Raporu kopyala** düz metin verir.

## Gerçekçi 3D hologram (Hugging Face)

Holo Masa'da **Kameradakini 3D yap** (ya da **Fotoğraftan 3D**): o anki kare, yalnız
bu düğmeye basınca, kendi Hugging Face anahtarınla görüntüden-3D motoruna
(TRELLIS, sonra TripoSR) gider. Dokulu GLB `holo-desk/models` klasörüne kaydedilir
(Blender için), hafifletilmiş kopyası Holo Masa'da ellerle döndürülür, taşınır,
büyütülür. Anahtar **Hugging Face anahtarı** düğmesiyle girilir; daha önce başka bir
adla kaydedilmiş `hf_…` anahtarı da bulunur. Sesle: "kameradakini 3D model yap".

## Tek beyin: bütün cihazlar bir FRIDAY

- **Konuşma her yerde aynı:** bir cihazda söylenen her satır ortak beyne (gist)
  yazılır; açık olan diğer cihazlar onu birkaç saniye içinde **yanıt vermeden
  bağlam** olarak alır. Telefonda başlayan konuşma bilgisayarda kaldığı yerden sürer.
- **Tek çıkış:** her cihaz anlar, yalnız biri konuşur (önce telefon, sonra
  bilgisayar, sonra diğerleri; az önce dokunduğun cihaz öne geçer). Web cihazları
  artık kullanımdayken 30 sn'de bir kalp atışı yazar — önceden 2 dakikada bir
  yazdıkları için masaüstü telefonu çoğu zaman "yok" sayıp kendisi konuşuyordu.
- **Görev her yerden:** bilgisayar işi bilgisayara, ekran/link işi TV'ye gider
  (mevcut gelen kutusu); her cihaz yapabildiklerini kalp atışına yazar.
- **Yeni cihaz anında:** ilk kalp atışında bilgisayar ve diğer cihazlar onu görür,
  sesli yanıt veren cihaz "Yeni cihaz bağlandı: … yapabildikleri: …" der.
- **Cihaz denetimi:** Sistem Denetimi'nde **BAĞLI CİHAZLAR** grubu her cihazı türüne
  ve yeteneklerine göre dener; açık cihazlardan canlı öz-denetim ister (mikrofon
  izni, anahtar, ortak hafıza, yapay zekâ bağlantısı…). Sayfa açıkken yeni bir
  cihaz bağlanırsa hemen listeye eklenip denetlenir.

## Etkileşim efektleri

- **Tıklama nabzı** (`gui/click_fx.py`): uygulamaya bir kez kurulan olay
  süzgeci, her düğmeye basıldığında iki halka ve kıvılcımlar çizer; düğmenin
  davranışını değiştirmez. Devre dışı düğmede çıkmaz.
- **Hologram açılışı**: orta alanda sayfa değişince (çalışma alanı, harita,
  denetim…) köşe çerçeveleri merkezden açılır ve bir tarama ışığı geçer.
- **Telefon / web** (`web/stark.js`, `friday-theme.css`): aynı nabız her
  dokunuşta, `.sheet` paneller açılırken hologram açılışı.
  `prefers-reduced-motion` açıksa efektler kapanır.

## HUD kartları

FRIDAY bir iş yaparken HUD'un sağında küçük hologram kartlar çıkar
(`core/hud_cards.py` neyin kart olacağını seçer, `gui/hud_cards.py` çizer):

- **İşlem kartı** — web araması, uygulama açma, mesaj, YouTube, tarayıcı,
  dosyalar, kod ajanı, görsel üretimi, rota, akıllı ev, cihaza gönderme…
  Çalışırken dönen halka, bitince ✓ / ✕; arka planda sürüyorsa "…".
- **Gösterge** — ses ve parlaklık ayarlandığında (değer bilgisayardan geri
  okunur), pil düzeyi.
- **Bilgi kartı** — hava durumu (sıcaklık + durum), kurulan ve çalan
  hatırlatma, bağlanan / ayrılan cihaz.

Bellek kaydı, iç kontroller gibi altyapı işleri kart göstermez. En fazla dört
kart görünür; tıklanan kart kapanır. Tek giriş noktası `main._execute_tool`:
her araç çağrısı başta ve sonda `core.hud_cards.card_for` ile değerlendirilir;
ekranda bir hata hiçbir zaman aracın sonucunu etkilemez.

### Sistem olayları ve telefon

- **Günlükten HUD'a** (`core/hud_cards.log_cards`, `FridayUI.write_log`):
  bağlantı yeniden kuruluyor / hazır / kurulamadı, mikrofon sustu / geri geldi,
  hoparlör, sessiz mod, yeni sürüm, telefon bağlandı, sabah brifingi, "siz
  yokken" özeti, arka plan görevleri (başladı / bitti / hata / kota bekliyor) ve
  işlemci, RAM, sıcaklık, ekran kartı uyarıları (kırmızı gösterge). Bu satırları
  yazan onlarca yer değişmedi; kartlar tek noktada okunur.
- **Geri sayım kartı** (`timer`): odak modu başlayınca kalan süreyi gösteren
  boşalan halka; son %15'te turuncu. Hareket yokken saniyede bir çizilir.
- **Telefon** (`web/stark.js` → `window.FRIDAY_HUD.card`, `web/app.js`
  `hudCard`): telefonda çalışan araçlar (bilgisayara komut, bağlantı, uygulama,
  kamera, görsel, cihaza gönderme, harita, arka plan görevi, döviz,
  projeksiyon…) aynı kartlarla; hava durumu ve hatırlatma bilgi kartı olarak.
