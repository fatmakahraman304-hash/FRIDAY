# WhatsApp asistanı

FRIDAY, WhatsApp Web'i senin Chrome'unda arka planda kullanır (FRIDAY Köprüsü 1.9.0).

| Söyle | Ne olur |
|---|---|
| "WhatsApp'ı takip et" | Biri yazınca kim olduğunu söyler. Sohbeti açmaz, mesaj okundu görünmez. Gruplar söylenmez. |
| "WhatsApp rehberimi al" | Ad ve numaraları okur, sayar, listeler. Olmazsa: "rehberi şu dosyadan al" (.vcf / Google Kişiler .csv). |
| "Tamam, Ahmet'le sen ilgilen" | O kişi için yalnız ilk seferinde onay ister, sonra Ahmet ne yazarsa cevap verir. |
| "Ahmet'e 5'in uygun olduğunu söyle" | Süren yazışmaya kararını iletir. |
| "Ahmet'le yazışmayı bırak" / "hepsini bırak" | Durur. |
| "Ahmet için verdiğim izni geri al" | Durur; bir dahaki sefere yeniden onay ister. |

Sınırlar (kodda): ilk mesajda yapay zekâ asistanı olduğunu söyler; bilmediğini, para ve söz verme işlerini sana sorar;
senin vermediğin bağlantı ya da uzun numarayı göndermez; sohbete sen yazarsan çekilir; gruplara yazmaz; 3 dakikada 15
cevabı geçerse durur; iki gün sessizlikte işi kapatır.

Gizlilik: rehber ve yazışma durumu yalnız `config/` içinde bu bilgisayarda durur, git'e girmez. Cevap yazılırken o
sohbetin son 30 mesajı, seçili yapay zekâ sağlayıcısına (Gemini / FreeLLMAPI) gider.

Bilinen sınır: laptop, Chrome ve FRIDAY açık olmalı. WhatsApp sayfasını değiştirirse `browser_bridge/background.js`
içindeki `opWa` güncellenir. Kişisel hesapta otomasyon WhatsApp kurallarına aykırı sayılabilir; az kişiyle kullan.
