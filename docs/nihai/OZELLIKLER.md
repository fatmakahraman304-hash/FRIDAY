# Özellikler — ne denendi, ne kanıtlandı

2026-12-22, Linux. **Gerçekten denendi:** özellik çalıştırıldı, sonucuna bakıldı. **Sahte servisle denendi:** FRIDAY'ın kendi kodu çalıştı ama
karşısındaki cihaz, hesap ya da model taklitti. **Laptopta denenecek:** yalnız sizin bilgisayarınızda, sistem denetiminde denenebilir.
*Bozunca yakalandı:* o özelliğin kaç parçası bilerek bozulunca testler ya da denetim fark etti.

**sahte servisle denendi** 89 · **gerçekten denendi** 82 · **cihaz/hesap/program gerekli** 6 · **laptopta denenecek** 1

| Bölüm | Özellik | Durum | Görülen | Bozunca yakalandı | Laptoptaki deneme |
|---|---|---|---|---|---|
| A | Doğal dilde konuşma (Türkçe / İngilizce) | sahte servisle denendi | soru modele ulaştı, cevap ve JSON veri geri geldi; oturum 103 araçla kuruldu; hatırladı, unuttu, geri aldı, durumu okudu, ekranı gösterdi, kamerayı kapattı (sahte model, sahte pencere, ses yok) | 2/2 |  |
| A | Kendini dinleme: robot gibi alışkanlığını gerçek cevaplarından ölçüp düzeltir (telefonda da) | gerçekten denendi | robot gibi cevaplar bulundu ve oturuma söylendi; doğal konuşmada uyarı yok | 3/4 |  |
| A | Bütün cihazlarda laptoptaki çekirdek, laptopun gerçek yüküyle | gerçekten denendi | halkalar, dilimler ve çubuklar aynı; şu an işlemci %42, bellek %9 | 1/2 |  |
| A | Asistan gibi konuşma: 'patron', doğal cümleler, bir adım önde | gerçekten denendi | mola, toplantı ve alarm sözleri 'patron' ile; 'efendim' yok; tarif insan gibi konuşmayı istiyor | 3/3 |  |
| A | Konuşma bağlamını koruma, kısa cevabı önceki soruya bağlama | gerçekten denendi | 6 kısa cevap bağlandı, 4 yeni istek ayrı tutuldu | 1/1 |  |
| A | Görev mi sohbet mi ayırma | gerçekten denendi | bağlı ve hazır · denendi: 'Chrome'u aç' → task, 'nasılsın bugün' → chat | 1/1 |  |
| A | 30 çekirdek çalışma alanı arasında yönlendirme | gerçekten denendi | kod isteği ile çizim isteği farklı alanlara gitti | 1/1 |  |
| A | 1.000 maddelik yetenek kataloğunda arama | gerçekten denendi | katalogda konuya göre bulundu; anlamsız sözde sonuç yok | 2/2 |  |
| A | Bir mesajdaki birden çok isteği ayırma, plan ve kabul kriteri | gerçekten denendi | kod isteği ile çizim isteği farklı alanlara gitti; kılavuz, kamera, iş taslağı, pil, ekran süresi, güç planı, teşhis, denetim ve kurulum adımları cevap verdi | 1/1 |  |
| A | Ücretsiz model merdiveni (FreeLLMAPI, yedek sağlayıcılar) | sahte servisle denendi | soru modele ulaştı, cevap ve JSON veri geri geldi (sahte model) | 2/2 |  |
| A | Ne yapabildiğini anlatma | gerçekten denendi | Şu an 100 yeteneğim var:; kılavuz, kamera, iş taslağı, pil, ekran süresi, güç planı, teşhis, denetim ve kurulum adımları cevap verdi | 2/2 |  |
| B | Gerçek zamanlı sesli konuşma (Gemini Live) | sahte servisle denendi | 96 araç Gemini Live biçimine çevrildi; oturum 103 araçla kuruldu; hatırladı, unuttu, geri aldı, durumu okudu, ekranı gösterdi, kamerayı kapattı (sahte Gemini Live, sahte pencere, ses yok) | 1/1 | Ses oturumu bağlı |
| B | 'Hey FRIDAY' uyandırma kelimesi | sahte servisle denendi | 'Hey FRIDAY' bir kez uyandırdı, başka söz uyandırmadı (sahte konuşma tanıyıcı) | 1/1 |  |
| B | Bas-konuş kısayolu (Ctrl+Space) | sahte servisle denendi | basınca dinledi, bırakınca sustu, kapanınca açık kalmadı (sahte tuş) | 1/1 |  |
| B | Ses giriş / çıkış cihazı seçme, mikrofon ve hoparlör testi | sahte servisle denendi | aygıtlar listelendi; çıkarılan kulaklıkta sistem aygıtına döndü; ses gelince ölçtü; gelmeyince mikrofon kapalı olabilir dedi (sahte mikrofon, sahte ses aygıtları) | 2/2 |  |
| B | Ses seviyesi, gece modu | gerçekten denendi | %100 → %80, gece modu açıldı ve kapandı | 1/1 |  |
| B | Kendi sesini yeniden duymama (yankı) | sahte servisle denendi | kendi sesi 60/60 yok sayıldı, araya giren ses duyuldu (üretilmiş ses) | 1/1 |  |
| B | İnternetsiz konuşma tanıma (Whisper) | sahte servisle denendi | ses yazıya döküldü, dil Türkçe olarak iletildi (sahte ses modeli) | 1/1 |  |
| B | Ses motorları: Piper, Kokoro, ElevenLabs, sistem sesi | sahte servisle denendi | Piper, ElevenLabs, sistem sesi: cümle sese dönüştü; cümle gitti, gelen ses eksiksiz hoparlöre hazır (sahte Kokoro sunucusu, sahte ses motorları) | 4/4 |  |
| B | Yalnız iki ses: FRIDAY ve JARVIS | sahte servisle denendi | JARVIS ve FRIDAY sırayla konuştu, özet istendi; ücretsiz modelle konuştu, dolunca ikinciye, hiç yoksa yedeğe geçti (sahte model, sahte modeller) | 1/1 |  |
| C | Fare: tıklama, çift / sağ tık, sürükleme, kaydırma | sahte servisle denendi | tek/çift/sağ tık, sürükle, kaydır; pencere dışı ve 'hayır' engellendi (sahte fare) | 2/2 |  |
| C | Klavye: yazma, tuş, kısayol | sahte servisle denendi | Türkçe metin eksiksiz yazıldı, Enter ve Ctrl+S gönderildi (sahte klavye) | 2/2 |  |
| C | Pencere öne getirme, kapatma | sahte servisle denendi | doğru pencere öne geldi, olmayan pencere için söylendi, FRIDAY kendini kapatmadı (sahte program) | 2/2 |  |
| C | Uygulama açma | sahte servisle denendi | kapalıysa açtı ve açıldığını gördü; açıksa öne getirdi (sahte program) | 1/1 |  |
| C | Ses, parlaklık, medya tuşları | sahte servisle denendi | ses 60, parlaklık 25 oldu; geri alınca 35 ve 60'a döndü; medya tuşu gitti (sahte ses ve ekran) | 2/2 |  |
| C | Wi-Fi, güç, kapatma / yeniden başlatma | sahte servisle denendi | ağ durumu, liste, bağlanma; kapatma ancak onayla ve 10 dakika sonraya kuruldu; kılavuz, kamera, iş taslağı, pil, ekran süresi, güç planı, teşhis, denetim ve kurulum adıml (sahte Windows komutu, sahte pencere) | 3/3 |  |
| C | Pencere ve işlem listesi, pano | sahte servisle denendi | pencere listesi, öne getirme, pano ve işlem listesi; sistem işlemi korundu (sahte pencereler) | 3/3 |  |
| C | Masaüstü düzenleme, duvar kâğıdı | gerçekten denendi | Desktop organized (by_type): 4 files moved. Hiçbir dosya kaybolmadı; duvar kâğıdı değişti. | 2/2 |  |
| C | Son işlemi geri alma | gerçekten denendi | iki işlem sondan başa geri alındı; oturum 103 araçla kuruldu; hatırladı, unuttu, geri aldı, durumu okudu, ekranı gösterdi, kamerayı kapattı | 2/2 |  |
| C | Masaüstü otomasyon paketleri | sahte servisle denendi | tek/çift/sağ tık, sürükle, kaydır; pencere dışı ve 'hayır' engellendi (sahte fare) | — |  |
| D | Ekran görüntüsünü yapay zekâya gösterme | sahte servisle denendi | ekran görüntüsü doğru boyut ve renkte; oturum 103 araçla kuruldu; hatırladı, unuttu, geri aldı, durumu okudu, ekranı gösterdi, kamerayı kapattı (sahte ekran, sahte pencere, ses yok) | 2/2 |  |
| D | Kamera görüntüsünü inceleme, kamerayı kapatma | sahte servisle denendi | oturum 103 araçla kuruldu; hatırladı, unuttu, geri aldı, durumu okudu, ekranı gösterdi, kamerayı kapattı (sahte pencere, ses yok) | 1/1 | Kamerayla tarama |
| D | Kitap / nesne tarayıp web'de araştırma | sahte servisle denendi | kitap tarama penceresi doğru konuyla istendi; kılavuz, kamera, iş taslağı, pil, ekran süresi, güç planı, teşhis, denetim ve kurulum adımları cevap verdi (sahte pencere) | 2/2 | Taranan nesneyi araştırma |
| D | Ekrandaki yazıyı okuma (OCR) | sahte servisle denendi | resim modele ulaştı, okunan Türkçe yazı aynen döndü (sahte model) | 1/1 |  |
| D | Gönderilen fotoğraf her modele ulaşıyor (REST, Live, sağlayıcı) | gerçekten denendi | bağlı ve hazır (file_processor/describe) · denendi: fotoğraf REST, Live ve sağlayıcı yoluna ulaşıyor | 2/2 |  |
| D | Gerçekten siyah fotoğrafı ölçerek söyleme | sahte servisle denendi | simsiyah fotoğraf ölçüyle ayırt edildi (sahte model) | 1/1 |  |
| E | Ekran ajanı: bak, tıkla, yaz, kontrol et, devam et | sahte servisle denendi | fare oynayınca ve 'dur' denince bıraktı; tarif hatırlandı; ekran işi başladı, durdu, kaldığı yerden sürdü; web işi bitince sonucu söyledi (sahte ekran ve model, sahte ekran, sayfa ve model) | 3/3 |  |
| E | Kullanıcı fareyi oynatınca kontrolü bırakma | sahte servisle denendi | fare oynayınca ve 'dur' denince bıraktı; tarif hatırlandı (sahte ekran ve model) | 1/1 |  |
| E | Önemli adımda onay, parola yazmama | sahte servisle denendi | iki adımda bitirdi; satın almada durdu; şifreyi yazmadı; evet gelmeden hiçbir şey yapılmadı; hayır denince durdu; para Tam Yetki'de de soruldu (sahte pencere, sahte sayfa ve model) | 2/2 |  |
| E | Öğrendiği iş tariflerini hatırlama | sahte servisle denendi | fare oynayınca ve 'dur' denince bıraktı; tarif hatırlandı (sahte ekran ve model) | 1/1 |  |
| F | Siteye gitme, arama, tıklama, yazma, form doldurma | sahte servisle denendi | gitme, arama, sekme aç/kapat, form ve tıklama; ödeme adımı 'para' diye soruldu ve yapılmadı (sahte tarayıcı penceresi) | 2/2 |  |
| F | Sekme yönetimi | sahte servisle denendi | gitme, arama, sekme aç/kapat, form ve tıklama; ödeme adımı 'para' diye soruldu ve yapılmadı (sahte tarayıcı penceresi) | 2/2 |  |
| F | Web araması, haber, fiyat, karşılaştırma | sahte servisle denendi | arama, haber, fiyat, karşılaştırma kaynaklı döndü; sonuç yokken 'yok' dedi (örnek arama sonuçları) | 3/3 |  |
| F | Çok adımlı web ajanı | sahte servisle denendi | iki adımda bitirdi; satın almada durdu; şifreyi yazmadı; ekran işi başladı, durdu, kaldığı yerden sürdü; web işi bitince sonucu söyledi (sahte ekran, sayfa ve model, sahte sayfa ve model) | 1/1 |  |
| F | Kullanıcının kendi Chrome'u (eklenti köprüsü) | sahte servisle denendi | FRIDAY Köprüsü henüz başlatılmadı (FRIDAY açılırken başlar). (eklenti bağlı değil) | 1/2 |  |
| F | Chrome köprüsü eşleştirmesi: iki yönlü doğrulama, sahte bağlantı reddi | gerçekten denendi | bağlı ve hazır · denendi: doğru sır bağlandı ve FRIDAY kendini kanıtladı; yanlış sır kapatıldı, çalışan bağlantı düşmedi | 1/1 |  |
| F | YouTube'da arama ve oynatma | sahte servisle denendi | video açıldı; bulunamayınca arama sayfası açıldı ve öyle söylendi (sahte YouTube) | 1/1 |  |
| F | Tarayıcı motoru | sahte servisle denendi | gitme, arama, sekme aç/kapat, form ve tıklama; ödeme adımı 'para' diye soruldu ve yapılmadı (sahte tarayıcı penceresi) | — |  |
| G | Planlı, kaynaklı araştırma raporu | sahte servisle denendi | kaynak numaraları doğrulandı, uydurma kaynak silindi; planladı, iki sayfa okudu, bulguları doğruladı, kaynaklı raporu yazdı; uydurma kaynak numarasını attı (sahte kaynaklar ve model, sahte sayfalar ve model) | 2/2 |  |
| G | Alıntıyı kaynağın gerçek metniyle doğrulama | gerçekten denendi | gerçek alıntı kabul, uydurma ret | 1/1 |  |
| G | Arka plan görevi: başlat, durum, yönlendir, bitir, iptal | sahte servisle denendi | başlatıldı, yönlendirildi, iptal edildi; yeniden açılınca duruyor (sahte model) | 4/4 |  |
| G | Yeniden başlatınca kaldığı adımdan devam | gerçekten denendi | görev t1222200625 şifreli kaydedildi ve doğrulandı; başlatıldı, yönlendirildi, iptal edildi; yeniden açılınca duruyor | 1/1 |  |
| G | Uzman ajanlar (araştırma, mimar, tanılama, haftalık plan, güç) | gerçekten denendi | 6 uzman ajan yüklendi | 1/1 |  |
| H | Kalıcı hafızaya kaydetme / unutma | gerçekten denendi | kaydetti, buldu, listeledi, unuttu; oturum 103 araçla kuruldu; hatırladı, unuttu, geri aldı, durumu okudu, ekranı gösterdi, kamerayı kapattı | 2/2 |  |
| H | Hafızada arama, geri çağırma | gerçekten denendi | kaydetti, buldu, listeledi, unuttu; oturum 103 araçla kuruldu; hatırladı, unuttu, geri aldı, durumu okudu, ekranı gösterdi, kamerayı kapattı | 1/1 |  |
| H | Oturumlar arası özet ve devamlılık | gerçekten denendi | son konuşma ve yarım kalan iş yeni oturuma taşınıyor | 0/1 |  |
| H | Konuşma geçmişinde arama | sahte servisle denendi | geçmişteki cümle bulundu (sahte ortak hafıza) | 1/1 |  |
| H | Hafızanın Ayarlar'da görünmesi | sahte servisle denendi | hafıza Ayarlar listesine geliyor (ekransız pencere) | 0/1 |  |
| I | Yapılacaklar listesi | gerçekten denendi | ekledi, büyük/küçük harf bakmadan buldu, yalnız biteni çıkardı | 2/2 |  |
| I | Teslim takvimi: kaç gün kaldı, geriye doğru plan, önceden uyarı (telefonda da) | gerçekten denendi | yazdı, tarihi düzeltti, sıraladı, geriye plan çıkardı, bir kez uyardı, bitince sildi | 4/5 |  |
| I | Bir cihazda söylenen hepsinde geçerli: talimatların, kaydettiğin yerler, teslimler | sahte servisle denendi | talimat iki yöne gitti, telefonun kaydettiği yer haritada açıldı, teslim gün raporunda (sahte harita penceresi) | 2/2 |  |
| I | Seni düşünme: saat, teslim, sıradaki iş ve son konuşma her oturuma gider | gerçekten denendi | saat, teslim, liste, hatırlatma ve çalışma süresi oturuma gitti; bilinmeyen yazılmadı | 1/2 |  |
| I | Ajanda: gün, hafta, erteleme | gerçekten denendi | eklendi, gösterildi, yarına ertelendi | 2/2 |  |
| I | Kritik yol, bağımlılık sırası, gecikme payı | gerçekten denendi | bütçeden 28.000 kaldı, ayda 7.500 birikim, iş 180 dakika ve bahçenin 90 dakika payı var | 1/1 |  |
| I | Öncelik matrisi, ağırlıklı seçenek karşılaştırma | gerçekten denendi | öncelik matrisi ve ağırlıklı karşılaştırma hesaplandı | 2/2 |  |
| I | Bütçe özeti, birikim planı, eğilim, veri kalitesi | gerçekten denendi | bütçeden 28.000 kaldı, ayda 7.500 birikim, iş 180 dakika ve bahçenin 90 dakika payı var | 2/2 |  |
| I | Kapasite simülasyonu | gerçekten denendi | 100 iş/gün %10 büyüyünce 150 kapasite 6. günde doluyor | 1/1 |  |
| I | Plan ve bilişsel iş akışı | sahte servisle denendi | iki adımlı plan ve birbirine bağlı iş akışı kuruldu (sahte model) | 2/2 |  |
| J | Tek seferlik hatırlatma | sahte servisle denendi | iki saat sonrasına kuruldu; geçmiş tarih reddedildi (sahte zamanlayıcı) | 1/1 |  |
| J | Günlük / haftalık / aylık rutin, şimdi çalıştır | gerçekten denendi | günlük, haftalık, aylık kuruldu; hemen çalıştı; sessiz saatler ayarlandı | 2/2 |  |
| J | Sessiz saatler | gerçekten denendi | 30 dakikalığına açıldı, süresinde biter, elle kapanır; günlük, haftalık, aylık kuruldu; hemen çalıştı; sessiz saatler ayarlandı | 2/2 |  |
| J | Sabah özeti, hava durumu, haber | gerçekten denendi | yapılacaklar ve ekran süresi rapora girdi; şu an, yarın ve yağış ihtimali okundu; başlık ve kaynak ayrıldı, tekrar eden haber atıldı | 3/3 |  |
| J | Yokken olanlar raporu | gerçekten denendi | olan biten bir kez anlatıldı | 1/1 |  |
| K | Dosya bul, oku, yaz, taşı, adlandır, kopyala | gerçekten denendi | yazdı, buldu, kopyaladı, adını değiştirdi, taşıdı; silmeden önce sordu | 3/3 |  |
| K | Geri dönüşüm kutusuna silme | gerçekten denendi | yazdı, buldu, kopyaladı, adını değiştirdi, taşıdı; silmeden önce sordu | 1/1 |  |
| K | PDF: metin, özet, Word'e çevirme | gerçekten denendi | PDF okundu, Word'e çevrildi, Word yeniden açıldı | 1/1 |  |
| K | Word okuma ve düzenleme | gerçekten denendi | başlık ve metin Türkçe harfleriyle okundu | — |  |
| K | Excel / CSV analiz, filtre, sıralama | gerçekten denendi | toplam, sıralama, süzme, CSV; Türkçe Excel'in CSV'si doğru okundu; asıl dosya aynı kaldı | 1/1 |  |
| K | PowerPoint okuma | gerçekten denendi | slayt başlığı okundu | — |  |
| K | Görsel: boyutlandırma, sıkıştırma, dönüştürme | gerçekten denendi | 400×300'e küçüldü, JPG oldu, sıkıştı; asıl resim aynı kaldı | 1/1 |  |
| K | Ses / video kırpma ve dönüştürme | gerçekten denendi | ses 2 saniyeye kırpıldı, MP3 oldu; bozuk dosyada 'olmadı' dendi | — |  |
| L | WhatsApp / Telegram mesajı ve okundu kontrolü | sahte servisle denendi | kişi ve mesaj onayda gösterildi; 'hayır' denince gönderilmedi; yeni mesajın tikini okudu; eski mesajı ve başka sohbeti saymadı (sahte WhatsApp penceresi) | 2/2 |  |
| L | Composio: 1.000+ uygulama (Gmail, Takvim, Drive, Notion…) | gerçekten denendi | bağlanma sayfası açıldı; gönderim ancak onaydan sonra ve aynen yapıldı; iş doğru gönderildi, hata hata olarak döndü, bağlanma sayfası verildi | 3/3 |  |
| L | Birden çok hesapta doğru hesabı seçme | sahte servisle denendi | seçilen Gmail hesabı hatırlandı (sahte Composio) | 2/2 |  |
| L | ChatGPT, Claude, Copilot, Grok, Le Chat, Perplexity ile yazışma (kendi Chrome'unda) | sahte servisle denendi | sordu, kodu kaydetti, iki tur geliştirdi; limit dolunca başka siteye devretti; cevabı bekledi, aynı sohbette sürdürdü; limit dolunca başka yapay zekâ yanıtladı (sahte sohbet sitesi) | 3/4 |  |
| L | Başka yapay zekâyla birkaç tur konuşup geliştirme | sahte servisle denendi | sordu, kodu kaydetti, iki tur geliştirdi; limit dolunca başka siteye devretti (sahte sohbet sitesi) | 1/1 |  |
| L | Claude'a kod yazdırma, kodu dosyalara kaydetme | sahte servisle denendi | sordu, kodu kaydetti, iki tur geliştirdi; limit dolunca başka siteye devretti (sahte sohbet sitesi) | 2/2 |  |
| L | Sohbet sitesinin limiti dolunca işi başka yapay zekâya devretme | sahte servisle denendi | sordu, kodu kaydetti, iki tur geliştirdi; limit dolunca başka siteye devretti; cevabı bekledi, aynı sohbette sürdürdü; limit dolunca başka yapay zekâ yanıtladı (sahte sohbet sitesi) | 3/3 |  |
| M | Home Assistant: ışık, priz, klima, perde, sahne | sahte servisle denendi | ışık, parlaklık, klima, priz, perde, sahne yapıldı ve cihazdan okundu; tepkisiz cihaz söylendi (sahte Home Assistant) | 2/2 |  |
| M | Zamanlanmış cihaz işlemleri | sahte servisle denendi | ışık, parlaklık, klima, priz, perde, sahne yapıldı ve cihazdan okundu; tepkisiz cihaz söylendi (sahte Home Assistant) | 2/2 |  |
| M | WiZ ampuller | sahte servisle denendi | ampul bulundu, %30'a ayarlandı ve geri okundu; ev dışı adres reddedildi (sahte WiZ ampul) | 1/1 |  |
| M | Tuya / Smart Life | cihaz/hesap/program gerekli | bağlı ve hazır | — |  |
| M | Ev uyarıları | gerçekten denendi | duman algılayıcı değişince alarm verdi; kapı uyarısı ayrı kapanıyor | 1/1 |  |
| M | Cihaz hesabı | cihaz/hesap/program gerekli | Akıllı ev cihazın henüz yok; Home Assistant adresi ve anahtarı girilince çalışır | — |  |
| N | Kurulum bağlantısı onaysız hiçbir şey değiştirmez (hesap adı gösterilir) | gerçekten denendi | bağlı ve hazır · denendi: iptal: hiçbir ayar değişmedi, istek gitmedi · ilk kurulum tek onayla | 1/1 |  |
| N | Cihazlar arası komut: kayıp yok, çift çalışma yok, 'aldı' yalnız kanıtla | gerçekten denendi | bağlı ve hazır · denendi: 40 eşzamanlı komut: kayıp 0, çift çalışma 0, artık dosya 0 | 1/1 |  |
| N | Ortak hafıza cihazda şifrelenir (AES-256-GCM); yanlış anahtar veriyi silmez; kurtarma kodu | gerçekten denendi | sordu, yedekledi, şifreli kopyaya geçti; gidenlerde not okunmuyor, eskisi duruyor | 2/2 |  |
| N | Web sayfası: yalnız kendi betikleri çalışır; dışarıdan gelen ad ve mesaj betik çalıştıramaz | gerçekten denendi | bağlı ve hazır · denendi: politika sıkı, satır içi betik yok, dış değerler kaçırılıyor, betikler tam | 0/1 |  |
| N | Telefon paneli: herkesi tek seferde çıkarma; açık bağlantı, TV ve karekod dahil | gerçekten denendi | bağlı ve hazır (friday_everywhere/revoke_panel) · denendi: diğer telefon, mikrofon ve TV hemen kapandı; eski karekod geçersiz; basan telefon açık kaldı | 2/2 |  |
| N | Anahtar ve şifreler günlük, rapor, geçmiş ve alt programlara yazılmaz | gerçekten denendi | bağlı ve hazır · denendi: deneme anahtarları gizlendi, sıradan yazı değişmedi, alt programa anahtar geçmedi | 1/1 |  |
| N | FRIDAY Everywhere: QR ile cihaz bağlama, güncelleme | sahte servisle denendi | durum ve cihaz bağlama karekodu hazır; anahtar konuşmaya geçmedi; kılavuz, kamera, iş taslağı, pil, ekran süresi, güç planı, teşhis, denetim ve kurulum adımları cevap ver (sahte GitHub, sahte pencere) | 2/2 |  |
| N | Ortak beyin ve hafıza senkronu | sahte servisle denendi | yeni olan kazandı, silinen geri gelmedi, hiçbir not kaybolmadı; doğru cihaza kondu, kapalı olduğunu söyledi; olmayan cihazda bilinenleri saydı (sahte ikinci cihaz) | 2/2 |  |
| N | Cihaza içerik / dosya gönderme | sahte servisle denendi | bağlantı, dosya ve pano telefona gitti; bilinmeyen cihaz ve zararlı adres reddedildi (sahte telefon) | 2/2 |  |
| N | Panoyu cihazdan alma | sahte servisle denendi | bağlantı, dosya ve pano telefona gitti; bilinmeyen cihaz ve zararlı adres reddedildi (sahte telefon) | 1/1 |  |
| N | Uzaktan kontrol paneli | sahte servisle denendi | telefondan ses tuşu geldi; bilinmeyen komut çalışmadı (sahte tuşlar) | 1/1 |  |
| O | Ağda bulma, eşleştirme, uygulama açma, kumanda tuşları | sahte servisle denendi | kumanda tuşu, dokunma, kaydırma ve yazı doğru komuta çevrildi; üç yoldan bulunan cihazlar ayrıldı; eski alıcı güncellendi, günceline dokunulmadı (sahte projeksiyon) | 3/3 |  |
| O | Dokunma, kaydırma, yazı, ekran görüntüsü | sahte servisle denendi | kumanda tuşu, dokunma, kaydırma ve yazı doğru komuta çevrildi (sahte projeksiyon) | 3/3 |  |
| O | Çok adımlı projeksiyon görevleri | sahte servisle denendi | ekrana baktı, dokundu, bitince durdu (sahte projeksiyon ve model) | 1/1 |  |
| O | TV ekranında video / görsel / yazı | sahte servisle denendi | yazı, resim ve video TV'ye doğru gitti (sahte TV) | 3/3 |  |
| O | Alıcı uygulaması sürüm kontrolü | gerçekten denendi | alıcı sürüm kodu 48; üç yoldan bulunan cihazlar ayrıldı; eski alıcı güncellendi, günceline dokunulmadı | 1/1 |  |
| P | Holo Masa aç / kapat / nesne / sıfırla | sahte servisle denendi | aç, nesne, sıfırla, kapat, tara komutları doğru gitti; döndürme geometrisi doğru (sahte pencere) | 3/3 |  |
| P | Kameradaki nesneden 3D model | sahte servisle denendi | ilk servis veremeyince ikincisi verdi; model dosyası geri okundu; kameradaki nesne istendi; kamera kapalıyken nedenini söyledi (sahte 3D servisi, sahte pencere) | 2/2 |  |
| P | OBJ aç / kaydet | gerçekten denendi | bağlı ve hazır · denendi: OBJ okundu (3 köşe) | 1/1 |  |
| P | El hareketleri (MediaPipe) | gerçekten denendi | parmağı 0,8 saniye tutunca bir kez seçti | 1/1 |  |
| P | AR HUD kartları | sahte servisle denendi | kartlar hazırlandı, sayfa değişti (sahte pencere) | 1/1 |  |
| Q | 2D / 3D harita, rota, katmanlar | sahte servisle denendi | yer bulundu, bozuk koordinat atıldı, 453 km rota çizildi (sahte harita sunucusu) | 2/3 |  |
| R | Sıfırdan resim, logo, düzenleme, indirme | sahte servisle denendi | çizdi, son resmi düzenledi, İndirilenler'e kaydetti (sahte çizim servisi) | 4/4 |  |
| R | Gemini hesapları arasında geçiş (7 hesap) | gerçekten denendi | Gemini web açık · hesap 1: hazır (sıradaki); seçili hesaptan başladı, dinleneni atladı, süresi dolunca geri aldı | 2/2 |  |
| R | Galeri ve görsel arama | sahte servisle denendi | galeri en yeniden sıralı; aranan 6 fotoğraf tek sayfada, kaynaklarıyla (sahte galeri) | 2/2 |  |
| R | Normal map üretme | sahte servisle denendi | yer bulundu, bozuk koordinat atıldı, 453 km rota çizildi (sahte harita sunucusu) | 1/1 |  |
| S | Yapay zekâyla video / animasyon (Remotion) | sahte servisle denendi | ilk sahne hatalıydı, düzeltip dik 5 saniyelik videoyu çıkardı; sahne işlendi, bozuk sahnede hatayı söyledi; biten video ekranda açıldı (sahte video motoru) | 2/2 |  |
| S | Video oynatıcı: oynat, duraklat, sar, sessiz | sahte servisle denendi | durdu, sürdü, 1:10'a gitti, 20 sn geri sardı, sustu; her biri oynatıcıdan okundu (sahte oynatıcı) | 2/2 |  |
| T | Yeni proje, düzenleme, betik, önizleme, render | laptopta denenecek | bağlı ve hazır (blender_studio/new, blender_studio/edit, blender_studio/render) · bu bilgisayarda “Blender'da mobilyalı bina ve arsa” satırında gerçekten deneniyor | 3/3 | Blender'da mobilyalı bina ve arsa |
| T | Geri al / yinele, canlı Blender | sahte servisle denendi | geri al ve yinele doğru gitti; Blender: /home/claude/shim/blender (sahte Blender) | 2/3 |  |
| T | Blender kılavuzunu öğrenme, öğrendiğini anlatma | sahte servisle denendi | geri al ve yinele doğru gitti; Blender: /home/claude/shim/blender; GLB ve animasyon istendi, kılavuz öğrenildi; her birinin sonucu söylendi (sahte Blender, sahte Blender programı) | 2/2 |  |
| T | GLB dışa aktarma, animasyon | gerçekten denendi | gerçek Blender GLB çıkardı (1 KB); GLB ve animasyon istendi, kılavuz öğrenildi; her birinin sonucu söylendi | 2/2 |  |
| T | Modern villa: konsol, çerçeve, ahşap kaplama, jaluzi | gerçekten denendi | gerçek Blender'da 229 parça; gündüz bahçeden, akşam salondan; istenen her parça yerinde | 4/4 |  |
| T | Havuz, teras, şezlong, ağaç, çit, saksı, yol | gerçekten denendi | gerçek Blender'da 229 parça; gündüz bahçeden, akşam salondan; istenen her parça yerinde | 2/2 | Sesle istenen villa (gerçek yol: istek → plan → Blender) |
| T | Gerçekçi ışık: fiziksel gökyüzü, gün / akşam, iç mekân kamerası | gerçekten denendi | gerçek Blender'da 229 parça; gündüz bahçeden, akşam salondan; istenen her parça yerinde | 4/4 | Sesle istenen villa (gerçek yol: istek → plan → Blender) |
| T | Blender betik koruması: izin listesi, dosya yolu sınırı, sırsız ortam | gerçekten denendi | bağlı ve hazır · denendi: 5 kaçış yolu reddedildi, sıradan modelleme geçiyor, Blender anahtarsız başlıyor | 3/3 |  |
| T | Blender programı | cihaz/hesap/program gerekli | bağlı ve hazır | — |  |
| U | Kat planı, mobilya, tavan, elektrik / aydınlatma planı | gerçekten denendi | mobilya, elektrik, tavan, kesit, görünüş, çatı, vaziyet çizildi; toplam 280 m²; tariften, krokiden ve ödevden proje çizdi; varsayımını söyledi; kural, kontrol ve sürümler | 3/3 |  |
| U | Kesit, görünüş, çatı planı, alan tablosu, vaziyet | gerçekten denendi | mobilya, elektrik, tavan, kesit, görünüş, çatı, vaziyet çizildi; toplam 280 m² | 4/4 |  |
| U | DXF (2D / 3D), A3 PDF pafta | gerçekten denendi | bağlı ve hazır · denendi: 16 pafta çizildi, DXF 582 KB | 2/2 |  |
| U | IFC4 BIM, SketchUp Ruby, OBJ | gerçekten denendi | bağlı ve hazır · denendi: IFC 177 KB, OBJ 198 KB | 2/2 |  |
| U | Döndürme, aynalama, girişi yöne / yola çevirme (ölçüler korunur) | gerçekten denendi | bağlı ve hazır · denendi: 4 dönüş + aynalama: 63 kapı, pencere ve eşya hesaplanan yerinde, ölçüler aynı | 1/1 |  |
| U | Yalnız söyleneni değiştirme (gerisi aynen kalır) | gerçekten denendi | bağlı ve hazır · denendi: “balkonu kaldır”: yalnız balkon değişti | 1/1 |  |
| U | Krokiden ve ödev metninden tasarım | sahte servisle denendi | çekme mesafeleri, TAKS ve KAKS metinden okundu; proje klasörü oluştu; tariften, krokiden ve ödevden proje çizdi; varsayımını söyledi; kural, kontrol ve sürümler okundu (sahte model) | 2/2 |  |
| U | Şantiye hesapları: merdiven, imar, metraj, eğim, ölçek (telefonda da) | gerçekten denendi | merdiven, imar, metraj, eğim, ölçek ve güneş elle hesaplanan değerlerle aynı | 5/6 |  |
| U | Rölöve: telefonda ölçü, laptopta metraj Excel'i, DXF ve plan tarifi | gerçekten denendi | ölçü yazıldı ve düzeltildi; metraj Excel'i, DXF ve plan tarifi aynı ölçüleri taşıdı; dosyalar açılıp okundu | 8/9 |  |
| U | Şantiye defteri: telefonda not, laptopta Word raporu | gerçekten denendi | not yazıldı, geri alındı, projeye göre ayrıldı; Word dosyası açılıp okundu | 5/6 |  |
| U | Güneş analizi: cephelerin güneş saati, gölge boyu | gerçekten denendi | merdiven, imar, metraj, eğim, ölçek ve güneş elle hesaplanan değerlerle aynı | 2/2 |  |
| U | Telefonda su terazisi | cihaz/hesap/program gerekli | Telefonun eğim algılayıcısı gerekir; telefonda Modüller → Şantiye | 0/1 |  |
| U | Kurallar, sürümler, kontrol | gerçekten denendi | kural hatırlandı, değişiklik yeni sürüm oldu, küçük oda yakalandı; tariften, krokiden ve ödevden proje çizdi; varsayımını söyledi; kural, kontrol ve sürümler okundu | 3/3 |  |
| V | Aç, 2D plan, 3D katı model, komut, geri al, kaydet | sahte servisle denendi | 2B sete 2801 nesne, 3B modele 98 parça çizildi; geri aldı, kaydetti (sahte AutoCAD) | 4/4 |  |
| V | AutoCAD programı | cihaz/hesap/program gerekli | AutoCAD henüz bilgisayarında kurulu değil; kurulunca canlı çalışır (Windows COM) | — |  |
| W | Görsel gönder, düzenle, geri al, kaydet, kısayollar | sahte servisle denendi | geri al ve kaydet doğru komuta çevrildi; dosya adı komut olarak çalışamadı (sahte Photoshop) | 4/4 |  |
| W | Photoshop programı | cihaz/hesap/program gerekli | Photoshop henüz bilgisayarında kurulu değil; kurulunca canlı çalışır | — |  |
| X | Kod yazma, açıklama, çalıştırma | sahte servisle denendi | limit dolunca sıradaki modele geçiş hazır; yazılan kod çalıştı ve çıktısı okundu (sahte model) | 2/2 |  |
| X | Kodlama ajanı: proje geliştir, durum, devam | sahte servisle denendi | klasörü aldı, dosyayı değiştirdi, durumunu anlattı; tarifsiz projeye başlamadı; limit dolunca sıradaki modele geçiş hazır; yazılan kod çalıştı ve çıktısı okundu (sahte kodlama modeli, sahte model) | 2/2 | Kod ajanıyla proje yazma |
| X | Kod ajanı onayı: klasör + komut + paket + dosya özeti (SHA-256) | gerçekten denendi | bağlı ve hazır · denendi: aynı komut tekrar sorulmadı; farklı komut, yeni paket ve değişen dosya yeniden soruldu | 1/1 |  |
| X | GitHub: hazırla, geliştir, test, yayınla, birleştir | sahte servisle denendi | yayın ve birleştirme onaysız yapılmadı; main geliştirme dalı sayılmıyor (sahte GitHub) | 3/3 |  |
| X | Web sitesi / oyun tasarlama (Arena) | gerçekten denendi | siteler listelendi ve gösterildi; sürüm yokken geri almadı | 2/2 |  |
| X | Web sitesi Arena'da; Gemini'ye yalnız 'Gemini ile yap' denince | sahte servisle denendi | Arena yokken nedenini söyledi; Gemini'ye yalnız kullanıcı seçince geçti; söylenmeyince Arena, 'Gemini ile yap' denince Gemini; oyun oyun olarak gitti (Chrome bağlı değil, sahte tasarım sitesi) | 3/3 |  |
| X | Kodlama modeli ayarı (NVIDIA vb.) | sahte servisle denendi | limit dolunca sıradaki modele geçiş hazır; yazılan kod çalıştı ve çıktısı okundu; kılavuz, kamera, iş taslağı, pil, ekran süresi, güç planı, teşhis, denetim ve kurulum ad (sahte model, sahte pencere) | 1/1 |  |
| Y | Yapamadığını öğrenip yeni araç yazma | sahte servisle denendi | bu bilgisayarda yalıtım yok (bubblewrap (bwrap) kurulu değil: 'sudo apt install bubblewra); yeni araç yazmayı reddetti (sahte kod ajanı) | 1/2 |  |
| Y | Eklenti inceleme ve onay | gerçekten denendi | incelendi, onaylandı; sonradan değiştirilince reddedildi | 2/2 |  |
| Y | Uygulamayı kullanmayı öğrenme | sahte servisle denendi | öğrenme başladı; main'e yayın onaysız yapılmadı (sahte kod ajanı) | 1/1 |  |
| Y | Paket kurma | sahte servisle denendi | listedeki paket onayla kuruldu; tanınmayan paket reddedildi (sahte pip) | 1/1 |  |
| Z | CPU / RAM / GPU / disk / pil | gerçekten denendi | Linux 6.18.44-fc-v4990, işlemci x86_64 (2 çekirdek, şu an %0), bellek 0.7/7.8 GB, disk 19/; oturum 103 araçla kuruldu; hatırladı, unuttu, geri aldı, durumu okudu, ekranı  | 2/2 |  |
| Z | Ağ kontrolü, disk temizliği | sahte servisle denendi | bağlantı doğru yorumlandı; yalnız eski geçici dosya, onaydan sonra silindi (örnek ölçümler) | 2/2 |  |
| Z | Hata kaydı ve sistem denetimi | gerçekten denendi | hata kaydı ve denetim durumu okundu; kılavuz, kamera, iş taslağı, pil, ekran süresi, güç planı, teşhis, denetim ve kurulum adımları cevap verdi | 2/2 |  |
| Z | İmzalı güncelleme | gerçekten denendi | doğru imza geçti; yabancı imza ve değiştirilmiş sürüm reddedildi; güncelleme penceresi açıldı; bağlantı yokken 'kontrol edemedim' dedi; doğru sürüm geçti; eski, yabancı,  | 2/2 |  |
| Z | Testler yeşil olmadan imza yok (Windows + güvenlik + bağımlılık kilidi) | gerçekten denendi | bağlı ve hazır · denendi: imza, aynı commit'in Windows, güvenlik ve kilit testlerini ve senin onayını bekliyor | 1/1 |  |
| Z | Tam Yetki ve onay sistemi | gerçekten denendi | sıradan işte sormadı; para ve şifrede sordu; sesle açılmadı | 2/2 |  |
| Z | Ortak risk kararı: para, gizli bilgi, silme, gönderme, sistem (bütün ajanlar) | gerçekten denendi | bağlı ve hazır · denendi: 30 para hamlesi Tam Yetki açıkken bile soruluyor; yanlış alarm yok | 1/1 |  |
| Z | Onay penceresi: geç gelen 'evet' iptal sanılmaz (bekliyor/onaylandı/reddedildi/süresi doldu) | gerçekten denendi | bağlı ve hazır · denendi: 50 gecikmeli onay/ret: yanlış sonuç 0 | 1/1 |  |
| Z | Sistem uyarıları, ekran süresi | gerçekten denendi | işlemci dolunca hangi programın yaptığını bir kez söyledi; ekran süresi raporlandı; kılavuz, kamera, iş taslağı, pil, ekran süresi, güç planı, teşhis, denetim ve kurulum  | 2/2 |  |
| AA | Satranç: oyna, ipucu, öğret | gerçekten denendi | oynadı, ipucu verdi, kural dışı hamleyi reddetti, bir hamlede matı buldu; kılavuz, kamera, iş taslağı, pil, ekran süresi, güç planı, teşhis, denetim ve kurulum adımları c | 2/2 |  |
| AA | Tartışma odası (FRIDAY + JARVIS) | sahte servisle denendi | JARVIS ve FRIDAY sırayla konuştu, özet istendi (sahte modeller) | 2/2 |  |
| AA | Odak modu, gece vardiyası | sahte servisle denendi | 25+5 dakika iki tur kuruldu; gece işi 02:30, sabah brifingi 08:15 (sahte zamanlayıcı) | 2/2 |  |
| AB | Uçuş arama | sahte servisle denendi | 100 USD = 4.321,50 TRY; uçuş araması istenen şehir ve tarihle açılıyor (örnek kur ve uçuş verisi) | 1/1 |  |
| AB | Döviz | sahte servisle denendi | 100 USD = 4.321,50 TRY; uçuş araması istenen şehir ve tarihle açılıyor (örnek kur ve uçuş verisi) | 1/1 |  |
| AB | Oyun güncelleme | sahte servisle denendi | uyandırma sinyali, eksik oyunun güncellenmesi ve kayıtlı komut zinciri çalıştı (sahte ağ ve oyun mağazası) | 1/1 |  |
| AB | Wake-on-LAN | sahte servisle denendi | uyandırma sinyali, eksik oyunun güncellenmesi ve kayıtlı komut zinciri çalıştı (sahte ağ ve oyun mağazası) | 1/1 |  |
| AB | Protokoller (kayıtlı komut zincirleri) | sahte servisle denendi | uyandırma sinyali, eksik oyunun güncellenmesi ve kayıtlı komut zinciri çalıştı (sahte ağ ve oyun mağazası) | 1/1 |  |
| AB | İş durumu, durum raporu, kontrol merkezi | gerçekten denendi | yapılan iş, kontrol merkezi ve anlık pencere kaydı okundu; doğru cihaza kondu, kapalı olduğunu söyledi; olmayan cihazda bilinenleri saydı | 3/3 |  |
| AB | Pencere yanıp sönen uygulamalar | gerçekten denendi | yapılan iş, kontrol merkezi ve anlık pencere kaydı okundu | 1/1 |  |
