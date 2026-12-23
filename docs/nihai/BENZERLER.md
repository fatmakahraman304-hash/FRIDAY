# Benzer asistanlar — ne yapıyorlar, FRIDAY'da ne var

2026-12-23'te kendi sayfalarından okundu. Kimsenin kodu alınmadı; yalnız fikirler karşılaştırıldı. Bütün GitHub taranmadı: en bilinen ve en yakın olanlara bakıldı.

| Proje | Öne çıkan yanı | FRIDAY'da |
|---|---|---|
| OpenClaw | Kendiliğinden uyanıp bakma, beceriler, mesajlaşma uygulamaları | Rutinler, bekçi ve ev izleme vardı; **sayfa takibi eklendi** |
| Hermes Agent | Tekrarlanan işten beceri çıkarma, geçmiş oturumlarda arama | Araç yazma ve geçmişte arama var; düzeltmeden öğrenme PR #389'da |
| Khoj, AnythingLLM | Kendi belgelerine soru sorma | Yoktu; **eklendi**, dizin yalnız bu bilgisayarda |
| PersonalJarvis | Başka programlara dikte, izin sınıfları, görev ekibi | **Dikte eklendi**; onay ve arka plan görevleri vardı |
| Mark-L | Kaynak denetimli araştırma, yerel model, geri alma | Var |
| adirangel/JARVIS | Çalışırken beceri yazma, satın alma onayı | Var |
| RustamovAkrom/JARVIS | MCP sunucuları, Telegram'dan uzaktan kullanma | Uzaktan kullanma telefonla var; **MCP eklendi** |
| lamja F.R.I.D.A.Y. | Ses tanıma ile kişi ayırma, telefon santrali | Yok. Ses taklit edilebilir, güvenlik yerine geçmez |
| OpenJarvis | Tamamı bilgisayarda çalışan modeller | Yerel model seçeneği var, asıl beyin Gemini |
| Bonsai, MCP4IFC, ifcMCP | IFC modelini konuşarak okuma | Yalnız yazıyordu; **gelen modeli okuma ve karşılaştırma eklendi** |
| vierisid/jarvis | Acil duraklatma, telefon/Telegram kanalı, görsel iş akışı | **Acil dur eklendi**; telefon var; görsel akış çizimi yok |
| ankitjha67/JARVIS | 300'den çok araç, belge sürümü karşılaştırma, günlük özet | **Belge karşılaştırma eklendi**; özet var |
| isair/jarvis | Odadaki konuşmaya katılma, dikte, yerel çalışma | Dikte var. Odayı sürekli yazıya dökme bilerek yok: başkalarının sözü kaydedilir |
| mins-bot | Ekranı izleyip kendiliğinden iş yapma, pano geçmişi | Kendiliğinden ekranda iş yapma bilerek yok; pano geçmişi Windows'ta hazır (Win+V) |
| BenzoXdev/MyJarvis | Kişi başına not, ajanda, sesli makro | Var (hafıza, ajanda, protokoller) |
| PanPenek/JarvisAi | Geri sayım, ekranda yazı bulma, tamamen yerel model | **Geri sayım ve kronometre eklendi**; ekran okuma var |
| Finvo, TaxHacker, OwnPilot | Konuşarak gider yazma, fiş okuma | **Gider defteri eklendi**; fişten okunan tutar önce söylenir |
| homeclaw | Kişiler ve önemli günler | **Doğum günü / yıldönümü hatırlatma eklendi** |
| angeloasante/Jarvis (adı FRIDAY) | PDF birleştirme, bölme, döndürme | **PDF araçları eklendi**; yükleme sınırına göre küçültme de var. Parola koyma yok: parola konuşmaya girerdi |
| Likhithsai2580/JARVIS | Konudan sunum üretme | Yalnız okuyordu; **sunum hazırlama eklendi** (kendi maddelerin, klasördeki resimler ya da bir belge) |
| (benzerlerden değil, senin işinden çıktı) | Proje klasörünün kaybolması, karışan fotoğraf adları | **Günlük klasör yedeği, aynı dosyaları bulma ve toplu ad değiştirme eklendi** |
| CraftBot (Luolinglo, Habit Tracker) | Bilgi kartları, alışkanlık çizelgesi | **Tekrar kartları ve alışkanlık takibi eklendi** |
| (benzerlerden değil, senin işinden çıktı) | Ödev ve tez kaynakçası | **Kaynakça eklendi** (APA 7; DOI, ISBN, sayfa) |
| ankitjha67/JARVIS | Gizlilik bekçisi, sızmış parola sorgusu, hava kalitesi | **Bilgisayar güvenliği ve hava kalitesi eklendi**; parola modele hiç gitmez |
| Open Ultron | Anında komutlar, yalnız senin sesine cevap | Ses tanıma bilerek yok: taklit edilebilir |

## Sırada
- MCP yapıldı (core/mcp_client.py). Eksiği: giriş (OAuth) isteyen internet sunucuları. Program ayrı bir kum havuzunda değil, senin yetkinle çalışır; koruma onay, anahtar vermeme ve sabitlenen araç listesidir.
- (Toplantı notu yapıldı: core/meeting.py)

## Birleştirme

- En kolayı: yalnız en son açılan `benzerler/…` PR'ı. #389'dan sonrakilerin hepsi bunun içinde, çakışmaları çözülmüş. Tek PR almak yeter.
- #389 tek başına birleştirilemez: main'in yeni hâliyle çakışıyor. Çözerken sıkı kural seçildi: sesle "evet" para ve gizli bilgide geçmez.
