# WhatsApp asistanı

FRIDAY, WhatsApp Web'i senin Chrome'unda arka planda kullanır (FRIDAY Köprüsü 1.9.2).

| Söyle | Ne olur |
|---|---|
| "WhatsApp'ı takip et" | Biri yazınca kim olduğunu söyler. Sohbeti açmaz, mesaj okundu görünmez. Bir grubu en çok 10 dakikada bir söyler. |
| "WhatsApp rehberimi al" | Ad ve numaraları okur, sayar, listeler. Olmazsa: "rehberi şu dosyadan al" (.vcf / Google Kişiler .csv). |
| "Tamam, Ahmet'le sen ilgilen" | O kişi için yalnız ilk seferinde onay ister, sonra Ahmet ne yazarsa cevap verir. |
| "Ahmet'e 5'in uygun olduğunu söyle" | Süren yazışmaya kararını iletir. |
| "Ahmet'le yazışmayı bırak" / "hepsini bırak" | Durur. |
| "Ahmet için verdiğim izni geri al" | Durur; bir dahaki sefere yeniden onay ister. |

Sınırlar (kodda): ilk mesajda yapay zekâ asistanı olduğunu söyler; bilmediğini, para ve söz verme işlerini sana sorar;
senin vermediğin bağlantı ya da uzun numarayı göndermez; birebir sohbete sen yazarsan çekilir; grupta yalnız ona ya da
sana seslenilince yazar; 3 dakikada 15
cevabı geçerse durur; iki gün sessizlikte işi kapatır.

Gizlilik: rehber ve yazışma durumu yalnız `config/` içinde bu bilgisayarda durur, git'e girmez. Cevap yazılırken o
sohbetin son 30 mesajı, seçili yapay zekâ sağlayıcısına (Gemini / FreeLLMAPI) gider.

Bilinen sınır: laptop, Chrome ve FRIDAY açık olmalı. WhatsApp sayfasını değiştirirse `browser_bridge/background.js`
içindeki `opWa` güncellenir. Kişisel hesapta otomasyon WhatsApp kurallarına aykırı sayılabilir; az kişiyle kullan.

# WhatsApp aramaları

Arama, Chrome'daki WhatsApp Web'in kendi aramasıdır. FRIDAY Köprüsü (1.12.0) düğmelerine basar ve sesi taşır:
karşının sesi FRIDAY'e, FRIDAY'in sesi mikrofon yerine aramaya gider. Sanal ses kablosu gerekmez.

| Söyle | Ne olur |
|---|---|
| "WhatsApp aramalarına sen bak" | Bir kez onay. Sen 10 saniyede açmazsan FRIDAY açar ve konuşur. |
| "Aramayı sen aç" | Çalan aramayı hemen açar. |
| "Ahmet'i WhatsApp'tan ara, yarın 3'e randevu al" | Kişi başına bir kez onay, sonra arar ve konuşur. |
| "Aile grubundaki aramaya katıl" / "aramaya katıl" | Başlamış grup aramasına sonradan girer. |
| "5 olur de" | Süren aramada kararını iletir. |
| "Aramayı dinleyeyim" / "aramayı kulaklıkla dinleyeyim" | İki tarafı da laptoptan canlı duyarsın; sonraki aramalarda da sürer. Hoparlörde FRIDAY odayı dinlemez, ona yazarsın; kulaklıkta konuşabilirsin. |
| "Aramayı dinlemeyi bırak" | Laptoptaki sesi kapatır, arama sürer. |
| "Aramayı bana ver" | Senin mikrofonun ve hoparlörün aynı aramaya geçer. |
| "Aramayı kapat" / "WhatsApp aramalarına bakma" | Bitirir / cevap vermeyi kapatır. |

Sınırlar (kodda): ilk cümlede yapay zekâ asistanı olduğunu söyler; kamerayı hiç açmaz; grup aramasında yalnız adı ya da
senin adın geçince (ve ona cevap verilirken) sesi duyulur; para, söz ve özel bilgide
sana sorar; en çok 15 dakika; 45 saniye sessizlikte sorar, sonra kapatır. Konuşmanın yazısı ekranda gösterilir, diske yazılmaz.
Aramanın sesi konuşma için Gemini'ye gider.

# Diğer mesaj uygulamaları

Telegram, WhatsApp yazışmasıyla aynı motoru kullanır (`core/telegram_web.py`, sayfa kodu `opTg`). "Telegram'ı takip et",
"Telegram'da Ahmet'le sen ilgilen", "Telegram'da yazışmayı bırak". Kişi başına bir onay ayrıca sorulur. Haber verirken grup ve
kanallar söylenmez. Telegram aramaları henüz yok.

Instagram ve Messenger (facebook.com/messages): sayfaları henüz bilinmiyor. "Instagram sayfasını öğren" açık sayfanın iskeletini
masaüstüne kaydeder; isimler ve mesajlar `x` ile gizlenir. Discord yok: kişisel hesabın otomasyonu yasak.
