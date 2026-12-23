# FRIDAY'ın baştan sona HUD analizi

Bu belge FRIDAY'ın **her aracı ve her ekranı** için "HUD'da gösterilmeli mi,
nasıl?" kararını ve gerekçesini kayıt altına alır. Araç tablosu, kaynak
koddaki 80 aracın tamamından üretildi; kararsız araç kalmadı
(`tests/test_hud_cards.py::Coverage` bunu her çalıştırmada denetler).

## İlke

HUD, **bir şey olurken** onu görünür yapar: süren bir iş, değişen bir seviye,
gelen bir olay. Cevabı zaten metin olan sorular (yardım, raporlar, arşiv
araması) içerik panelinde kalır — aynı şeyi bir de kartta göstermek gürültüdür.
Altyapı (hafıza kaydı, ayar okuma) hiç görünmez.

## Ekranlar ve yüzeyler

| Yüzey | Durum | Ne yapıldı |
|---|---|---|
| Masaüstü HUD (merkez) | HUD | Reaktör, durum çipi; sağda **HUD kartları** (işlem / gösterge / bilgi / geri sayım); kod yazarken **kodlama hologramı** |
| Masaüstü düğmeleri | HUD | Her tıklamada halka + kıvılcım nabzı (`gui/click_fx.py`) |
| Sayfa geçişleri (çalışma alanı, harita, denetim, satranç…) | HUD | Köşelerden açılan çerçeve + tarama ışığı |
| Açılır pencereler (ilk kurulum, ses cihazları, eklentiler, eklenti ayarları, hafıza, sağlayıcılar, uzaktan erişim, özelleştirme) | HUD | Ortak `HudFramed` hologram çerçevesi |
| Onay penceresi (yeniden başlat / kapat / Wi-Fi) | HUD | Turuncu, uyarı şeritli, nabız atan hologram |
| İçerik paneli (araştırma, raporlar) | Zaten HUD | İnce çerçeve, başlık, saat — değişmedi |
| Ayarlar sayfası | Kalıyor | Uzun form; kart/hologram okumayı zorlaştırır |
| Etkinlik günlüğü | Kalıyor + kaynak | Sistem olayları buradan okunup karta dönüşür (`log_cards`) |
| **AR HUD** (`gui/ar_view.py`, `plugins/ar_hud.py`) | HUD | "Haberler" deyince bütün pencere kameraya döner, haber kartları camın üstünde süzülür; **el sağa savrulunca ileri, sola geri**. Hava (şimdi + 7 gün), yapılacaklar, sistem, **kitaplık tarama** (kitap sırtları etiketlenir; parmakla gösterip beklemek, çimdiklemek ya da dokunmak künye + özeti açar; kamera kıpırdarsa "yeniden tara" uyarısı) ve herhangi bir liste aynı görünümde. Altta çipler: haber · hava · görevler · sistem · kitaplık · oda. Kamera yoksa ← → ve sürükleme. |
| **Tartışma Odası** (`gui/debate_room.py`, `core/debate.py`, `plugins/debate_room.py`) | Kendi ekranı | JARVIS (NVIDIA ücretsiz: Kimi/Nemotron/GLM) ve FRIDAY (Gemini) iki ayrı beyinle kullanıcıyla tartışır. Sol: iki ışık küresi ve altlarında model adı; sağ: konuşma dökümü; üstte uzlaşma çubuğu; altta yaz/konuş, Devam, Özetle, Dur, Ses. Sesli modda iki farklı ses; oda konuşurken mikrofon kendi sesini duymaz. |
| **Yeni yetenek öğrenme** (`plugins/learn_new_skill.py`) | Kod hologramı | FRIDAY'ın yapamadığı bir istek kod ajanına gider; ajan yeni aracı yazarken kod hologramı açılır. Araç derlenip yüklenince FRIDAY "Az önce dediğiniz şeyi yapamıyordum ama şimdi yapabiliyorum" der ve işi yapar. |
| **Ekran ajanı** (`plugins/screen_agent.py`, `core/screen_agent.py`, `gui/agent_overlay.py`) | Masaüstü katmanı + adım kartı | FRIDAY bilgisayarı kendisi kullanır: önce plan yapar, bir bakışta birkaç hamle zincirler (tıkla, yaz, enter), adrese gider, pencere değiştirir, sürükler; her hamleden sonra ekranın değişip değişmediğine bakar. Ekranın üstünde "FRIDAY · 2/4 · …" yazısı ve tıkladığı yerde halka; katman fareyi engellemez, her bakış ve hamle öncesi gizlenir. Başardığı işi tarif olarak saklar, benzer işte kullanır; "devam" ile kaldığı yerden sürer. Gönderme/satın alma/silme/kurma öncesi HUD onayı (pencere onay için geri gelir); şifre yazmaz; fare oynatılınca bırakır. |
| **Web ajanı** (`plugins/web_agent.py`) | Tarayıcının kendisi + günlük | FRIDAY tarayıcıda işi kendi başına adım adım yapar (aç, ara, tıkla, yaz, kaydır, oku). Satın alma/gönderme/silme adımlarında HUD'da onay ister; şifre ve kart bilgisini asla yazmaz. |
| Telefon web uygulaması (`web/`) | HUD | Aynı kartlar (`FRIDAY_HUD`), dokunuş nabzı, panel açılışında hologram |
| Telefon uzaktan kumandası (`dashboard/static/app.html`) | HUD | Masaüstünün kartları telefona da yansır (`type: "hud"` mesajı) |
| TV sayfası (`tv.html`) | Kalıyor | Tam ekran içerik gösterir; üstüne kart konmaz |
| Çalışma alanı (QWebEngine) | HUD | Gece Moru teması + dokunuş nabzı; görev ayrıntısı yenilenirken yerinde kalır |
| Sistem denetimi (`denetim.html`, denetim sayfası) | Zaten HUD | Puan halkası, gruplu satırlar |

## Sistem olayları (günlükten karta)

Bağlantı (yeniden kuruluyor / hazır / kurulamadı) · mikrofon sustu / geri geldi ·
hoparlör · sessiz mod · yeni sürüm · telefon bağlandı · sabah brifingi ·
"siz yokken" · arka plan görevi (başladı / bitti / hata / kota / iptal) ·
işlemci, RAM, sıcaklık, ekran kartı uyarıları (kırmızı gösterge) · yeni /
ayrılan cihaz · çalan hatırlatma.

## Araçlar

| Araç | Karar |
|---|---|
| `background_tasks` | ✓ İşlem kartı «ARKA PLAN GÖREVİ» |
| `browser_control` | ✓ İşlem kartı «TARAYICI» |
| `code_helper` | ✓ İşlem kartı «KOD YARDIMCISI» |
| `computer_control` | ✓ İşlem kartı «BİLGİSAYAR KONTROLÜ» |
| `computer_settings` | ✓ Gösterge (ses / parlaklık, değer bilgisayardan okunur) |
| `desktop_control` | ✓ İşlem kartı «MASAÜSTÜ» |
| `dev_agent` | ✓ İşlem kartı «KOD AJANI» |
| `file_controller` | ✓ İşlem kartı «DOSYALAR» |
| `file_processor` | ✓ İşlem kartı «DOSYA İŞLENİYOR» |
| `flight_finder` | ✓ İşlem kartı «UÇUŞ ARAMASI» |
| `game_updater` | ✓ İşlem kartı «OYUN GÜNCELLEME» |
| `native_diagnostics` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `open_app` | ✓ İşlem kartı «UYGULAMA AÇILIYOR» |
| `reminder` | ✓ Bilgi kartı (kuruldu) + çaldığında ayrıca kart |
| `routines` | — Bir ayarı açıp kapatır; asıl OLAYLAR (USB takıldı, kapı açıldı, sistem uyarısı, hatırlatma) günlük üzerinden zaten kart olur. |
| `send_message` | ✓ İşlem kartı «MESAJ GÖNDERİLİYOR» |
| `video_player` | ✓ İşlem kartı «VİDEO» |
| `weather_report` | ✓ Bilgi kartı (sıcaklık + durum) |
| `web_search` | ✓ İşlem kartı «WEB ARAMASI» |
| `windows_power` | ✓ İşlem kartı «GÜÇ» |
| `youtube_video` | ✓ İşlem kartı «YOUTUBE» |
| `friday_everywhere` | — Ayar / kurulum / teşhis; sonucu konuşarak ve panelde verir. |
| `android_device` | ✓ İşlem kartı «PROJEKSİYON / TV» |
| `application_learning` | ✓ İşlem kartı «UYGULAMA ÖĞRENİLİYOR» |
| `apps` | ✓ İşlem kartı «UYGULAMA BAĞLANTISI» |
| `assistant_help` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `awareness` | — Bir ayarı açıp kapatır; asıl OLAYLAR (USB takıldı, kapı açıldı, sistem uyarısı, hatırlatma) günlük üzerinden zaten kart olur. |
| `blender_studio` | ✓ İşlem kartı «BLENDER» |
| `camera_scan` | ✓ İşlem kartı «KAMERA TARAMASI» |
| `capabilities` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `survey` | ✓ İşlem kartı «RÖLÖVE» |
| `site_diary` | ✓ İşlem kartı «ŞANTİYE DEFTERİ» |
| `deadlines` | ✓ İşlem kartı «TESLİM TAKVİMİ» |
| `my_documents` | ✓ İşlem kartı «BELGELERİNDE ARANIYOR» |
| `page_watch` | ✓ İşlem kartı «SAYFA TAKİBİ» |
| `dictation` | ✓ İşlem kartı «DİKTE» |
| `meeting_notes` | ✓ İşlem kartı «TOPLANTI NOTU» |
| `mcp_servers` | ✓ İşlem kartı «MCP BAĞLANTISI» |
| `ifc_model` | ✓ İşlem kartı «IFC MODELİ» |
| `doc_compare` | ✓ İşlem kartı «BELGE FARKI» |
| `timers` | ✓ İşlem kartı «SAYAÇ» |
| `special_days` | ✓ İşlem kartı «ÖNEMLİ GÜN» |
| `expenses` | ✓ İşlem kartı «GİDER» |
| `pdf_tools` | ✓ İşlem kartı «PDF» |
| `presentation` | ✓ İşlem kartı «SUNUM» |
| `folder_backup` | ✓ İşlem kartı «KLASÖR YEDEĞİ» |
| `file_tidy` | ✓ İşlem kartı «DOSYA DÜZENİ» |
| `flashcards` | ✓ İşlem kartı «TEKRAR KARTLARI» |
| `sources` | ✓ İşlem kartı «KAYNAKÇA» |
| `habits` | ✓ İşlem kartı «ALIŞKANLIK» |
| `pc_security` | ✓ İşlem kartı «GÜVENLİK» |
| `show_me` | ✓ İşlem kartı «İZLEYEREK ÖĞREN» |
| `site_tools` | ✓ İşlem kartı «ŞANTİYE HESABI» |
| `capacity_simulation` | ✓ İşlem kartı «KAPASİTE SİMÜLASYONU» |
| `care_notes` | — Bir ayarı açıp kapatır; asıl OLAYLAR (USB takıldı, kapı açıldı, sistem uyarısı, hatırlatma) günlük üzerinden zaten kart olur. |
| `chess` | — Kendi tam ekranını açar; açılışta hologram açılış efekti oynar. |
| `clipboard_bridge` | ✓ İşlem kartı «PANO GÖNDERİLİYOR» |
| `coding_setup` | — Ayar / kurulum / teşhis; sonucu konuşarak ve panelde verir. |
| `control_center` | — Kendi tam ekranını açar; açılışta hologram açılış efekti oynar. |
| `core_modes` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `currency` | ✓ İşlem kartı «DÖVİZ» |
| `day_report` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `disk_cleanup` | ✓ İşlem kartı «DİSK TEMİZLİĞİ» |
| `file_to_device` | ✓ İşlem kartı «CİHAZA GÖNDERİLİYOR» |
| `focus_mode` | ✓ Geri sayım halkası |
| `gallery` | ✓ İşlem kartı «GALERİ» |
| `generate_image` | ✓ İşlem kartı «GÖRSEL ÜRETİLİYOR» |
| `github_develop` | ✓ İşlem kartı «GITHUB GELİŞTİRME» |
| `holo_desk` | — Kendi tam ekranını açar; açılışta hologram açılış efekti oynar. |
| `home_alerts` | — Bir ayarı açıp kapatır; asıl OLAYLAR (USB takıldı, kapı açıldı, sistem uyarısı, hatırlatma) günlük üzerinden zaten kart olur. |
| `install_package` | ✓ İşlem kartı «PAKET KURULUYOR» |
| `job_control` | — Ayar / kurulum / teşhis; sonucu konuşarak ve panelde verir. |
| `laptop_battery` | ✓ Gösterge (pil %) |
| `map_route` | ✓ İşlem kartı «ROTA» |
| `network_check` | ✓ İşlem kartı «AĞ KONTROLÜ» |
| `night_shift` | ✓ İşlem kartı «GECE MESAİSİ» |
| `normal_map` | ✓ İşlem kartı «HARİTA» |
| `pc_extra` | ✓ İşlem kartı «BİLGİSAYAR» |
| `plugin_review` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `protocol` | ✓ İşlem kartı «PROTOKOL» |
| `quiet_mode` | ✓ Bilgi kartı (açık / kapalı) |
| `scan_research` | ✓ İşlem kartı «NESNE ARAŞTIRMASI» |
| `screen_time` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `search_history` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `self_check` | ✓ İşlem kartı «SİSTEM DENETİMİ» |
| `self_update` | ✓ İşlem kartı «GÜNCELLEME» |
| `send_to_device` | ✓ İşlem kartı «CİHAZA GÖNDERİLİYOR» |
| `smart_home` | ✓ İşlem kartı «AKILLI EV» |
| `status_report` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `studio_utilities` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `system_alerts` | — Bir ayarı açıp kapatır; asıl OLAYLAR (USB takıldı, kapı açıldı, sistem uyarısı, hatırlatma) günlük üzerinden zaten kart olur. |
| `thinking_studio` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `todo_list` | ✓ Bilgi kartı (eklendi / tamamlandı) |
| `tv_screen` | ✓ İşlem kartı «TV» |
| `voice_volume` | ✓ Gösterge (FRIDAY'ın kendi sesi) |
| `wake_lan` | ✓ İşlem kartı «CİHAZ UYANDIRILIYOR» |
| `while_away` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `window_flash` | — Ayar / kurulum / teşhis; sonucu konuşarak ve panelde verir. |
| `wiz_light` | ✓ İşlem kartı «IŞIK» |
| `work_status` | — Cevap bir metin; içerik panelinde ve sesle veriliyor. Kart aynı şeyi tekrar eder. |
| `workspace_mode` | ✓ İşlem kartı «ÇALIŞMA DÜZENİ» |