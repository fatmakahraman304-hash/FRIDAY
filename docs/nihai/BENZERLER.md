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

## Sırada
- MCP yapıldı (core/mcp_client.py). Eksiği: giriş (OAuth) isteyen internet sunucuları. Program ayrı bir kum havuzunda değil, senin yetkinle çalışır; koruma onay, anahtar vermeme ve sabitlenen araç listesidir.
- (Toplantı notu yapıldı: core/meeting.py)

## Birleştirme

- En kolayı: yalnız `benzerler/ifc-okuma`. #394 (içinde #389–#393) ve #395 bunun içinde, çakışmaları çözülmüş. Tek PR almak yeter.
- #389 tek başına birleştirilemez: main'in yeni hâliyle çakışıyor. Çözerken sıkı kural seçildi: sesle "evet" para ve gizli bilgide geçmez.
