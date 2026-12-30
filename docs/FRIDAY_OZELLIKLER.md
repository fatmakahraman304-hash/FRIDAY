# FRIDAY — A'dan Z'ye bütün özellikler

467 özellik, 30 bölüm. Her satır sistem denetiminde ayrı denenir (SİSTEM DENETİMİ → ÖZELLİK KATALOĞU).

## A. Yapay zekâ beyni
- Doğal dilde konuşma (Türkçe / İngilizce)
- Kendini dinleme: robot gibi alışkanlığını gerçek cevaplarından ölçüp düzeltir (telefonda da)
- Bütün cihazlarda laptoptaki çekirdek, laptopun gerçek yüküyle
- Asistan gibi konuşma: 'patron', doğal cümleler, bir adım önde
- Görev mi sohbet mi ayırma
- Soru sorunca araç bakıp cevap verir, hiçbir şeyi değiştirmez
- Günü, saati, sayıyı, ölçüyü ve adı söylendiği gibi anlama (bilgisayarda ve telefonda)
- Olmayan bir adım söylenince hiçbir iş başlamaz
- Beyinler: ücretsiz servisler senin sıranla; biri yanıt vermezse sıradaki (Ayarlar → Zekâ)
- Modellerin durumu: kim ne kadar sürede cevap veriyor, kim ne zamana kadar dinleniyor; açılışta yeniden denemez — `model_check/status`
- Yeni çıkan modeli kendi bulma; zekâ sınavıyla en iyisini öne alma — `model_check/test, model_check/news`
- Ne yapabildiğini anlatma — `capabilities, assistant_help`

## B. Sesli asistan ve konuşma
- Gerçek zamanlı sesli konuşma (Gemini Live)
- 'Hey FRIDAY' uyandırma kelimesi
- Bas-konuş kısayolu (Ctrl+Space)
- Ses giriş / çıkış cihazı seçme, mikrofon ve hoparlör testi
- Kulak sınavı: altı cümleni bütün canlı modellere dinletir, seni en iyi anlayana geçer — `hearing/test`
- Hızlı cevap: sustuğun an cevaba başlar, yarım kalan cümlede bekler, senin duraklamana alışır
- Bağlantı koparsa yarım kalan sözünü yenisine iletme
- Kısık mikrofonu kendiliğinden yükseltme; mikrofonun nasıl geldiğini söyleme — `hearing/mic`
- Özel adları öğretme (proje, yer, kişi): doğru anlar, doğru yazar — `hearing/word, hearing/words, hearing/forget_word`
- Ses seviyesi, gece modu — `voice_volume/night_on`
- Kendi sesini yeniden duymama (yankı)
- Yalnız FRIDAY, JARVIS ve ULTRON sesleri
- Sözü kesilince hemen kısılıp susma
- Kaç kez başlatılırsa başlatılsın tek FRIDAY: ikincisi açık olanı öne getirir; takılıp kalan kapatılır
- Tek soruya tek cevap: üst üste gelen bilgiler, yinelenen soru, kopan hattan sonrakiler bir kerede söylenir
- FRIDAY'in her şeyi tek klasörde (kullanıcı klasöründeki FRIDAY); eski yerlerdekileri kendisi toplar, hiçbir dosya kaybolmaz
- Kapatınca bütün sesler aynı anda susar: konuşma, video, tartışma, WhatsApp araması
- Bir iş sürerken de duyar; vazgeçilen iş iki kez yapılmaz
- Yeniden açılınca ilk cümlede de sözünün kesilebilmesi (odanın yankısını hatırlar)
- Sözden sonuca kadar: araç, soru, sözlü evet ya da hayır, ne olduğunun söylenmesi
- 'Yok, öbürü' deyince diğer seçeneği anlama

## C. Bilgisayarın tamamını kontrol
- Fare: tıklama, çift / sağ tık, sürükleme, kaydırma — `computer_control/double_click, computer_control/scroll`
- Klavye: yazma, tuş, kısayol — `computer_control/hotkey, computer_control/type`
- Pencere öne getirme, kapatma — `computer_control/focus_window, computer_control/close_app`
- Uygulama açma — `open_app`
- Ses, parlaklık, medya tuşları — `computer_settings/volume_set, computer_settings/brightness_set`
- Wi-Fi ve Bluetooth'u açma, kapama, durumunu söyleme (yönetici izni istemez; olduğunu Windows'tan okur) — `computer_settings/toggle_wifi, computer_settings/toggle_bluetooth`
- Wi-Fi, güç, kapatma / yeniden başlatma — `computer_settings/wifi_connect, computer_settings/shutdown, windows_power/status`
- Dikte: söylediğini imlecin olduğu programa yazma — `dictation/start, dictation/stop`
- Toplantı notu: özet, karar, iş ve tarih; her madde sözüyle — `meeting_notes/start, meeting_notes/stop, meeting_notes/last, meeting_notes/add_tasks, meeting_notes/discard`
- Eski toplantılarda arama: hangi gün, ne konuşulmuş — `meeting_notes/find`
- MCP bağlantıları: başka programların araçları, ekranda onayla — `mcp_servers/add, mcp_servers/list, mcp_servers/call, mcp_servers/trust, mcp_servers/remove`
- Pencere ve işlem listesi, pano — `computer_settings/list_windows, computer_control/busiest, computer_control/copy`
- Masaüstü düzenleme, duvar kâğıdı — `desktop_control/organize, desktop_control/wallpaper`
- Son işlemi geri alma — `undo`
- Kayıt noktaları: birkaç işi birden ve yeniden açıldıktan sonra da geri alma — `undo`
- Masaüstü otomasyon paketleri

## D. Ekranı görme ve görsel analiz
- Ekran görüntüsünü yapay zekâya gösterme — `screen_process`
- Kamera görüntüsünü inceleme, kamerayı kapatma — `close_camera`
- Kitap / nesne tarayıp web'de araştırma — `scan_research, camera_scan`
- Ekrandaki yazıyı okuma (OCR) — `file_processor/ocr`
- Açılmayan dosyada nedenini söyleme (boş, yarım inmiş, parolalı, uzantısı yanlış)
- Gönderilen fotoğraf her modele ulaşıyor (REST, Live, sağlayıcı) — `file_processor/describe`
- Gerçekten siyah fotoğrafı ölçerek söyleme

## E. Otonom bilgisayar kullanımı
- Ekran ajanı: bak, tıkla, yaz, kontrol et, devam et — `screen_agent/start, screen_agent/resume`
- Kullanıcı fareyi oynatınca kontrolü bırakma
- Önemli adımda onay, parola yazmama
- Göstererek öğretme: 'izle ve öğren'; tuşları ve parolayı kaydetmez, sonra kendisi yapar — `show_me/start, show_me/stop, show_me/list, show_me/show, show_me/forget, show_me/run`
- Öğrendiği iş tariflerini hatırlama
- Skydive: sen konuşurken yapar; cümlenin biten parçasına beklemeden başlar, yeni sözle yön değiştirir — `skydive/start, skydive/stop`
- Skydive: sesini yazıyla birlikte modele dinletir: yanlış yazılan kelimeyi düzeltir, yarım cümleyi bekler
- Skydive: basit emri nasıl söylersen söyle modele sormadan yapar (“krom'u açar mısın”, “kaydediver”, “üç kere geri al”); sohbete ekrana bakmadan hemen yazar
- Skydive: Groq bağlıysa basit işleri Gemini'yi beklemeden yapar; yanlış cevabı kendisi eler
- Skydive: nasıl yapıldığını ekranda daire, ok ve notla gösterir; kendisi basmaz
- Skydive: “bunu özetle, açıkla, çevir” deyince boş bir kart açılır, cevap içine yazılır; kopyalar, imlecin yerine yazar
- Skydive: kartı Word dosyası olarak kaydetme, önceki karta dönme
- Skydive: fareyle çizer ve boyar, resim yapıp yapıştırır, FRIDAY'in öteki araçlarını kullanır
- Skydive sınavı: on altı işi gerçek bir sayfada yapar; kararı sayfa verir, süresiyle — `skydive/exam`
- Skydive: ödeme, silme, gönderme, kurma ve sistem ayarında bir kez onay ister, söylemediğine dokunmaz; “onay sorma” deyince yalnız ödemeyi sorar — `skydive/approval`
- Skydive: ekranı canlı izler: açılan ve kapanan pencereler, yüklemenin yüzdesi, hareket; “bitince” deyince modele sormadan bekler — `skydive/eyes`
- Skydive: ekranın boş yerine konuşma balonu yazar, söz yazılırken görünür; “ekrana … yaz”, “balonları sarı yap”, ekran üstüne çizim
- Skydive: “ben oynarken yorum yap” deyince izler ve ekrana yazarak eşlik eder; “söylediklerimi İngilizce altyazı yap”
- Skydive: cümle biterken cevabı hazırdır; susan modelin yanına ikincisi girer; boştayken küçülen panel ve ayar penceresi
- Skydive: hızlı oyun oynar: model planı yazar, yerel refleks saniyede onlarca bakışla tuşa ve fareye basar; model izleyip planı düzeltir
- Skydive: ekranda bir şey hareket ediyorsa modele tek kare yerine son iki saniyenin film karelerini verir
- Skydive: iki karakterli platform oyunu (Ateş ve Su gibi): ikisini aynı anda kendi tuşlarıyla yürütür, zıplatır, birbirini bekletir; takılan adımı yeniden dener
- Skydive: üç boyutlu tek kişilik oyunda görüşü hedefe çevirir ve ateş eder; görüş alanından çıkanı arar
- Skydive: istediğin kadar tuşa aynı anda ya da sırayla basar
- Skydive: her oyunda en iyi giden planı saklar, bir dahaki sefere onunla başlar
- Skydive: mimari programları adıyla açar, kurulu değilse hemen söyler; AutoCAD türü programda komut satırıyla gözünün önünde çizer
- Skydive: anlattığı cismin parçalarına ayrılmış resmini kartta özetin üstüne koyar; bulamazsa çizer ve çizim olduğunu yazar
- Skydive: “şakacı ol” ve “ciddi ol” ile üslup değiştirir, istediğin emojiyi kullanır
- Skydive: “satranç oyna” deyince bilgisayara karşı oyun açar ve kendisi oynar; hiçbir modele sormaz, kota harcamaz
- Skydive: daha önce iyi giden oyunu modele sormadan yeniden oynar
- Skydive: Gemini'nin kotası bitince bağlı öbür servislerle, kontrol listesine bakarak sürer
- Skydive: “yaptığını geri al”: alan, kutu, liste, yazı ve çizim eski haline döner; geri alınamayanı söyler — `skydive/undo`
- Skydive: şifre, kart numarası ve doğrulama kodu modele gitmez: listeden çıkar, görüntüde karartılır; kart numarasını yazmaz
- Skydive: internet kesilince işi saklar, gelince sürdürür; kapanıp açılınca “devam et” ile sürer
- Skydive: kontrol göstermeyen pencerede yazıyı bu bilgisayar kendisi okur, yerini bilir
- Skydive: bu bilgisayardaki modelle (Ollama) çalışma; model sayısı, gecikme, kare hızı, işlemci ve bellek ölçümü — `skydive/brain`
- Skydive: hız, kalıcı istekler, iki Esc ile durma, fareyi alınca bekleme — `skydive/speed, skydive/rule, skydive/forget_rule`

## F. İnternet ve tarayıcı
- Siteye gitme, arama, tıklama, yazma, form doldurma — `browser_control/go_to, browser_control/fill_form`
- Sekme yönetimi — `browser_control/new_tab, browser_control/close_tab`
- Web sayfasını okuma: Türkçe harfleri, tablosu, yazarı ve tarihiyle; menü, reklam ve yorumlar ayrılır, duyuru listesi eksiksiz
- Web araması, haber, fiyat, karşılaştırma — `web_search/news, web_search/price, web_search/compare`
- Sonuçların sayfalarını açıp okuma, araştırmada birkaç açıdan arama, söylenen adresi ya da siteyi okuma — `web_search/read`
- Çok adımlı web ajanı — `web_agent/start`
- Her iş senin kendi Chrome'unda, açık oturumlarınla (FRIDAY Köprüsü): sayfa, tıklama, Gemini, YouTube kanalı; FRIDAY'in ayrı bir Chrome'u yok — `chrome_bridge/status`
- Chrome köprüsü eşleştirmesi: iki yönlü doğrulama, sahte bağlantı reddi
- YouTube'da arama ve oynatma — `youtube_video/play`
- YouTube videosunu altyazısından özetleme — `youtube_video/summarize`
- Videoda bir şeyin ne zaman anlatıldığını bulma; o saniyenin bağlantısıyla — `youtube_video/find`
- Pencere açmadan sayfa çizme motoru (site denemesi, ekran görüntüsü)

## G. Derin araştırma ve arka plan ajanları
- Planlı, kaynaklı araştırma raporu — `web_search/research`
- Sayfa takibi: değişince ya da fiyat düşünce haber verme — `page_watch/add, page_watch/check, page_watch/remove, page_watch/list`
- İzlenen fiyatın geçmişi: ilk, en düşük, şimdi — `page_watch/list`
- Kaynakça: DOI, ISBN ya da sayfadan APA 7 künye, metin içi gösterim, Word (bilgi uydurmaz) — `sources/add, sources/find, sources/list, sources/word, sources/remove`
- Alıntıyı kaynağın gerçek metniyle doğrulama
- Arka plan görevi: başlat, durum, yönlendir, bitir, iptal — `background_tasks/start, background_tasks/steer, background_tasks/finish, background_tasks/cancel`
- Yeniden başlatınca kaldığı adımdan devam
- Uzman ajanlar (araştırma, mimar, tanılama, haftalık plan, güç) — `background_tasks/agents`

## H. Hafıza ve kişisel asistan
- Hafızaya yalnız sen isteyince kaydetme, isteyince unutma; konuşmaların saklanmaz — `save_memory`
- Hafızada arama, geri çağırma — `recall_memory`
- Hafızanın günlük yedeği: dünkü hâline dönme, yanlış düzeltmeyi geri alma, çelişenleri bulma, yanlış yazılan adı yine bulma — `memory_care/copies`
- Türkçe soruyla İngilizce notu bulma; değişen bilginin eskisini tarihiyle bilme
- Yarım kalan işleri yeniden açılınca hatırlama
- Hafızanın Ayarlar'da görünmesi
- Proje hafızası: kararlar, nedenleri, ölçüler, teslim — `project_memory/ask, project_memory/deadline`
- İki kez düzeltilen şeyi kural olarak öğrenme — `learned_rules/list, learned_rules/forget`

## I. Görev, proje ve planlama
- Yapılacaklar listesi — `todo_list/add, todo_list/done`
- Yapılacağa gün ve önem: önemli ve günü yakın olan üstte (telefonda da) — `todo_list/mark`
- Adı olan ayrı listeler (alışveriş, okul…): işlere karışmaz, telefonda da aynı — `todo_list/clear`
- Teslim takvimi: kaç gün kaldı, geriye doğru plan, önceden uyarı (telefonda da) — `deadlines/add, deadlines/plan, deadlines/done`
- Teslimi erteleme, öne alma, listeden çıkarma (telefonda da) — `deadlines/move, deadlines/remove`
- Bir cihazda söylenen hepsinde geçerli: talimatların, kaydettiğin yerler, teslimler
- Seni düşünme: saat, teslim, sıradaki iş ve son konuşma her oturuma gider
- Ajanda: gün, hafta, erteleme — `background_tasks/agenda_day, background_tasks/agenda_reschedule`
- Kritik yol, bağımlılık sırası, gecikme payı — `studio_utilities/task_schedule`
- Öncelik matrisi, ağırlıklı seçenek karşılaştırma — `studio_utilities/priority_matrix, studio_utilities/weighted_options`
- Bütçe özeti, birikim planı, eğilim, veri kalitesi — `studio_utilities/budget_summary, studio_utilities/savings_plan`
- Kapasite simülasyonu — `capacity_simulation`
- Plan ve bilişsel iş akışı — `background_tasks/cognitive_start`

## J. Hatırlatıcılar ve rutinler
- Geri sayım ve kronometre: yeniden açılınca da sürer, süre dolunca çalar — `timers/start, timers/list, timers/cancel, timers/watch_start`
- Sayacı duraklatma, sürdürme, uzatma; kronometrede tur — `timers/pause, timers/resume, timers/extend, timers/watch_lap`
- Resmî tatil, bayram ve iş günü hesabı (Türkiye ve KKTC) — `calendar_days/when, calendar_days/list, calendar_days/count, calendar_days/add`
- Önemli günler: doğum günü, yıldönümü; bir hafta, bir gün önce ve o gün — `special_days/add, special_days/list, special_days/remove`
- Gider defteri: kategori, proje, aylık sınır, Excel (yalnız bu bilgisayarda) — `expenses/add, expenses/summary, expenses/list, expenses/remove, expenses/limit, expenses/excel`
- Her ay gelen gideri (kira, abonelik) günü gelince kendisi yazma; geçen ayla karşılaştırma — `expenses/monthly`
- Tekrar kartları: belgeden ya da konudan soru kartı, unutmadan önce yeniden sorma — `flashcards/make, flashcards/add, flashcards/review, flashcards/mark, flashcards/list, flashcards/remove`
- Kartları sesli sorma: ekrana bakmadan çalışma — `flashcards/aloud`
- Alışkanlık takibi: her gün ya da haftada kaç gün, üst üste sayısı — `habits/add, habits/done, habits/undo, habits/list, habits/remove`
- Alışkanlığın son otuz günü ve en uzun serisi — `habits/list`
- Tek seferlik hatırlatma — `reminder`
- Hatırlatmaları listeleme, sözle her yerden iptal etme — `reminder/list, reminder/cancel`
- Hatırlatmayı başka saate alma ya da erteleme; yenisi kurulmadan eskisi kalkmaz — `reminder/move`
- Günlük / haftalık / aylık rutin, şimdi çalıştır — `routines/add, routines/run_now`
- Başka aralıklarla tekrar: iki günde bir, iki haftada bir salı, ayın ilk pazartesisi, üç ayda bir, her yıl
- Sessiz saatler — `routines/quiet_hours, quiet_mode/on`
- Hava kalitesi, çöl tozu ve UV — `weather_report`
- Hava saat saat ('yarın öğlen'); beton, boya, vinç ve çatı için uygun gün ve saatler — `weather_report`
- Sabah özeti, hava durumu, haber — `weather_report, day_report, web_search`
- Yokken olanlar raporu — `while_away/report`
- Teslim yaklaşınca eksikleri kendiliğinden söyleme

## K. Dosya ve belge yönetimi
- Dosyayı ve klasörü adıyla bulma; Masaüstü OneDrive'da olsa da
- Dosya bul, oku, yaz, taşı, adlandır, kopyala — `file_controller/find, file_controller/move, file_controller/rename`
- Zamanıyla dosya bulma: dün indirilen, son kaydedilen, bu hafta çalışılan — `file_controller/recent`
- Geri dönüşüm kutusuna silme — `file_controller/delete`
- Silinen dosyayı 'geri al' ile kutudan yerine getirme, yeniden açıldıktan sonra da
- PDF: metin, özet, Word'e çevirme — `file_processor/to_word`
- PDF okuma: iki sütunlu sayfa sırasıyla, formda doldurulanlar ve sayfaya eklenen notlarla
- PDF'teki tablolar: Excel'e sayı olarak, Word'e tablo olarak (sayfayı aşan ve çizgisiz tablolar dahil) — `file_processor/to_excel`
- Word okuma ve düzenleme
- Belge karşılaştırma: iki sürümde eklenen, çıkan, sözü ve rakamı değişen cümleler; Word'de kırmızı / mavi — `doc_compare/compare, doc_compare/word`
- PDF birleştirme, sayfa ayırma, döndürme, resimden PDF, yükleme sınırına göre küçültme (asıl dosya değişmez) — `pdf_tools/merge, pdf_tools/extract, pdf_tools/drop, pdf_tools/rotate, pdf_tools/compress`
- PDF'e sayfa numarası, filigran, kaşe ya da imza; parola koyma ve kaldırma; sayfaları resim ya da ayrı dosya yapma — `pdf_tools/number, pdf_tools/watermark, pdf_tools/stamp, pdf_tools/lock, pdf_tools/unlock, pdf_tools/pictures, pdf_tools/split`
- Taranmış PDF okuma: internetsiz, Windows'un kendi yazı tanımasıyla
- Dosya olarak saklanan e-posta (.eml, Outlook .msg): kimden, ne zaman, yazı, ekler; şüpheli yerini söyler, programı kaydetmez — `file_processor/extract`
- Takvim dosyası: gelen daveti okuma; teslimleri, iş programını, tatilleri telefonun takvimine verme (hesap gerekmez) — `work_plan/calendar, deadlines/calendar`
- E-kitap (.epub): bölümleri, özeti, içinde arama; kilitli kitabı söyler
- Açamadığı dosyayı tanıma: Revit, SketchUp, ArchiCAD, DWG… sürümü, içindeki küçük resim ve gönderenden ne isteneceği; uydurmaz
- Belgelerine sorma: içerikte arama, dosya adı ve sayfasıyla — `my_documents/search, my_documents/add_folder, my_documents/remove_folder, my_documents/status, my_documents/refresh`
- Klasör yedeği: o günkü hâli, her gün kendiliğinden, geri okunup doğrulanır; geri getirme üstüne yazmaz — `folder_backup/now, folder_backup/daily, folder_backup/daily_off, folder_backup/list, folder_backup/restore`
- Yedeğe göre klasörde ne değişti: değişen, yeni, silinen dosya — `folder_backup/changes`
- Aynı dosyaları bulma (onayla geri dönüşüm kutusuna) ve toplu ad değiştirme (önce gösterir, geri alınır) — `file_tidy/find, file_tidy/clean, file_tidy/preview, file_tidy/rename`
- Excel / CSV analiz, filtre, sıralama — `file_processor/analyze`
- Arşivler: zip, tar, 7z, rar — Türkçe dosya adları, parola, kendi klasörüne; dışarı kaçmak isteyen açılmaz — `file_processor/extract`
- Eski ve yabancı Office dosyaları: .doc .xls .ppt, .odt .ods .odp, .rtf — Office kurulu olmadan
- Word'de otomatik madde numarası, dipnot, yorum ve metin kutusu; sunumda grafik sayıları ve konuşmacı notu
- Tabloyu göründüğü gibi okuma: üstündeki başlık, toplam satırı, öbür sayfalar; sonucu dosyada olmayan formülleri hesaplama
- Sunum hazırlama: söylediğin maddeler, klasördeki resimler ya da bir belgeden PowerPoint; konuşmacı notlu — `presentation`
- PowerPoint okuma
- Görsel: boyutlandırma, sıkıştırma, dönüştürme — `file_processor/resize`
- Fotoğraf ve taramalar: yan çekilen dik durur, renkleri ve ölçeği korunur, ne zaman ve nerede çekildiği okunur; yarım resim ve HEIC söylenir
- Ses / video kırpma ve dönüştürme
- Videoyu söylenen boyuta sığdırma (“WhatsApp'a sığsın”), tam söylenen yerden kesme, GIF, kareden resim
- Toplantı ve ders kaydını yazıya dökme: uzunsa parça parça, saatiyle; dökülemeyen bölüm söylenir — `file_processor`

## L. Mesajlaşma, e-posta, uygulamalar
- WhatsApp / Telegram mesajı ve okundu kontrolü — `send_message`
- WhatsApp'ta asistan gibi yazışma: her cevaba cevap, kararı sana sorma — `whatsapp/take_over, whatsapp/tell`
- WhatsApp aramasını açıp konuşma, birini arayıp konuşma, sonunda özet — `whatsapp_call/call, whatsapp_call/answer`
- Telegram'da asistan gibi yazışma ve kim yazdı haber verme — `message_assistant/take_over, message_assistant/watch_on`
- WhatsApp'ta kim yazdı haber verme — `whatsapp/watch_on`
- Kim yazmış (sohbeti açmadan); bir sohbette ne konuşulduğunu anlatma (Telegram'da da) — `whatsapp/unread, whatsapp/catch_up, message_assistant/unread, message_assistant/catch_up`
- WhatsApp rehberi: ad, numara, analiz (yalnız bu bilgisayarda) — `whatsapp/sync_contacts, whatsapp/find`
- Composio: 1.000+ uygulama (Gmail, Takvim, Drive, Notion…) — `apps/connect, apps/run`
- Birden çok hesapta doğru hesabı seçme — `apps/account`
- ChatGPT, Claude, Copilot, Grok, Le Chat, Perplexity ile yazışma (kendi Chrome'unda) — `ai_chat/ask, ai_chat/continue`
- Başka yapay zekâyla birkaç tur konuşup geliştirme — `ai_chat/develop`
- Claude'a kod yazdırma, kodu dosyalara kaydetme — `ai_chat/code`
- Sohbet sitesinin limiti dolunca işi başka yapay zekâya devretme — `ai_chat/status`

## M. Akıllı ev
- Home Assistant: ışık, priz, klima, perde, sahne — `smart_home/scene, smart_home/set`
- Evden çıkarken ve yatarken kontrol: açık kalan, kilitsiz, cevap vermeyen — `smart_home/check`
- Zamanlanmış cihaz işlemleri — `smart_home/timers, smart_home/cancel_timers`
- WiZ ampuller — `wiz_light/discover`
- WiZ ampule ad verme, renk, azar azar kısıp açma, geri alma — `wiz_light/name, wiz_light/color, wiz_light/dimmer`
- Ampulün kendi sahneleri: şömine, gün batımı, mum, parti — `wiz_light/scene`
- Ev uyarıları — `home_alerts/on`
- Cihaz hesabı

## N. Telefon, tablet, TV, projeksiyon
- Kurulum bağlantısı onaysız hiçbir şey değiştirmez (hesap adı gösterilir)
- Cihazlar arası komut: kayıp yok, çift çalışma yok, 'aldı' yalnız kanıtla
- Ortak hafıza cihazda şifrelenir (AES-256-GCM); yanlış anahtar veriyi silmez; kurtarma kodu — `friday_everywhere/encrypt`
- Web sayfası: yalnız kendi betikleri çalışır; dışarıdan gelen ad ve mesaj betik çalıştıramaz
- Anahtar ve şifreler günlük, rapor, geçmiş ve alt programlara yazılmaz
- FRIDAY Everywhere: QR ile cihaz bağlama, güncelleme — `friday_everywhere/setup, friday_everywhere/link`
- Ortak beyin ve hafıza senkronu
- Cihaza içerik / dosya gönderme — `send_to_device/file`
- Panoyu cihazdan alma — `send_to_device/clipboard`

## O. Projeksiyon ve Android TV (HY320)
- Ağda bulma, eşleştirme, uygulama açma, kumanda tuşları — `android_device`
- Dokunma, kaydırma, yazı, ekran görüntüsü
- Çok adımlı projeksiyon görevleri
- TV ekranında video / görsel / yazı — `send_to_device/video, send_to_device/image, send_to_device/screen`
- Alıcı uygulaması sürüm kontrolü

## P. Hologram ve 3D masa
- Holo Masa aç / kapat / nesne / sıfırla — `holo_desk/open, holo_desk/object, holo_desk/reset`
- Ne istenirse masaya: açık kütüphanelerden gerçek model, yapay zekâ üretimi, parça parça çizim — `holo_desk/show, holo_desk/next`
- Olmayan bir şeyi sözle tasarlama: tarif et, çizilsin; konuşa konuşa değiştir, geri al — `holo_desk/make, holo_desk/change, holo_desk/undo`
- Elle ayar: sürgüyle boy, renk, malzeme, yer; resme bakıp çizme; beyaz maket ve ölçü çizgileri — `holo_desk/dims`
- Tek parça modelin gerçek parçalarını yapay zekâyla bulma ve adlandırma; baştan parçalı üretme — `holo_desk/find_parts, holo_desk/name_parts`
- Ücretsiz 3D motorları listesi: seçme, kalite, aynısını başka motorla deneme; yüzey yenileme; birkaç fotoğraftan model — `holo_desk/engines, holo_desk/again, holo_desk/dress`
- Yol haritası: masadakinin nasıl yapılacağı; parçalar, malzeme ve alet listesi, adım adım yapılış, her adım modelin üstünde — `holo_desk/howto, holo_desk/replan, holo_desk/detail, holo_desk/step, holo_desk/plan, holo_desk/print`
- Bir parçanın içini ayrı model olarak en küçük parçalarına kadar açma ve bütününe dönme — `holo_desk/inside, holo_desk/outside`
- Masadakini dosya olarak kaydetme (GLB, 3D yazıcı için STL) ve Blender'a gönderme — `holo_desk/save`
- Masadakini inceleme: parçala / birleştir, parça seç, kesit, ölç, röntgen, çalıştır — `holo_desk/explode, holo_desk/section, holo_desk/isolate, holo_desk/explain`
- Kendi dosyan masada: GLB, OBJ, STL, FBX, Blender, DXF plan, resim — `holo_desk/file, holo_desk/blender`
- Kameradaki nesneden 3D model — `holo_desk/scan3d`
- OBJ aç
- El hareketleri (MediaPipe)

## Q. Dünya ve harita
- Küre: hologram, uydu, sokak haritası; yer arama ve kayıtlı yerler — `normal_map/open, normal_map/place`
- İki yer arasındaki yol: kaç km, kaç saat; araba, yürüyüş, bisiklet — `normal_map/route`
- Yakındaki eczane, benzinci, nalbur, ATM… uzaklığı, saati, telefonuyla; arsanın rakımı ve eğim yönü — `normal_map/near, normal_map/ground`
- Yolculuk planı: uğrak yerleri, kaçta çıkmalı, yakıt — `normal_map/route`
- Depremler, uçaklar, yangın ve fırtınalar canlı — `normal_map/quakes, normal_map/planes, normal_map/events`

## R. Görsel üretme ve düzenleme
- Sıfırdan resim, logo, düzenleme, indirme — `generate_image/new, generate_image/edit, generate_image/download`
- Render ve fotoğraf rötuşu: ışık, renk, ufuk, kırpma, yazı; renderları tek paftaya dizme — `photo_touch/touch, photo_touch/sheet`
- Gemini hesapları arasında geçiş (7 hesap) — `gemini_accounts/status`
- Galeri ve görsel arama — `gallery/list, image_search`

## S. Video ve medya
- Yapay zekâyla video / animasyon (Remotion) — `video_studio/create`
- Kendi resimlerinden video: yavaş kamera, yumuşak geçiş, başlık; yatay, dik ya da kare — `video_studio/slides`
- YouTube stüdyosu: çizgi film, anlatım, liste, bilmece, belgesel; kendi senaryosu, sesi, müziği ve kapağıyla — `youtube_studio/create, youtube_studio/templates, youtube_studio/ideas`
- YouTube ekranı: konuyu yaz, adımları izle, filmi seyret, değiştir, beğenirsen yükle; kütüphane, analiz, kurulum — `youtube_studio/open, youtube_studio/change, youtube_studio/analyze, youtube_studio/engine`
- YouTube videosu analizi: bağlantıyı izler, transkriptini ve görüntülerini çıkarır, neden işe yaradığını anlatır — `youtube_studio/watch`
- En çok izlenen Shorts'ları kendisi bulup izler, yapılış tarzını öğrenir, fikir getirir, isterse filmini de yapar — `youtube_studio/learn`
- Videolarda bütün sesler: her karaktere kendi sesi ve duygusu, anlatıcıyı dinleyip seçme, bilgisayarda sınırsız konuşan sesler — `youtube_studio/voices, youtube_studio/voice, youtube_studio/local_voices`
- Konuya özel el çizimi sahneler: çizer, bakar, düzeltir, kütüphanesine koyar — `youtube_studio/create`
- Gerçek görüntülü video: ücretsiz stok ya da kendi klasörün; kendi metnini okuma; aynı konuda birkaç video — `youtube_studio/create`
- Çocuk kanalı: aynı karakterli özgün dizi, oyunla öğrenme, bölüm bölüm uzun senaryo, yarım kalana devam — `youtube_studio/series, youtube_studio/resume`
- YouTube kanalına yükleme, her gün kendiliğinden video — `youtube_studio/connect, youtube_studio/upload, youtube_studio/daily`
- YouTube takibi: izlenme, abone, yorumlar, yoruma cevap — `youtube_studio/stats, youtube_studio/comments, youtube_studio/reply`
- Yeni YouTube kanalı açma: konuyu ve adı bulur, profil resmi, banner ve hakkında yazısını hazırlar, tek onayla, senin kendi hesabına dokunmadan açar — `youtube_studio/new_channel, youtube_studio/accounts, youtube_studio/brand`
- YouTube'un bütün sayıları: abone, izlenme, süre, gelir, ülkeler, yaşlar, kaynaklar, aramalar, izleyicinin bıraktığı yer — `youtube_studio/report`
- Birden çok YouTube kanalı: hepsi bağlı kalır, her birinin kendi günlük videosu olur — `youtube_studio/channels, youtube_studio/use_channel`
- YouTube kanalını yönetme: başlık ve açıklama düzeltme, zamanlı yayın, oynatma listesi, yeni kapak, silme, alan araştırması — `youtube_studio/edit, youtube_studio/playlist, youtube_studio/cover, youtube_studio/delete, youtube_studio/research`
- Her alanda YouTube videosu: haber, bilim, tarih, para, yemek, seyahat, spor, oyun, sağlık, tanıtım, podcast, uzun belgesel; önce webde araştırır — `youtube_studio/create`
- Uzun videodan Shorts: kaydını dinler, en iyi anları seçer, altyazılı dik videolara böler — `youtube_studio/clips`
- Boyama ve 3B tarzında YouTube videosu: çizgi adam boyama dünyada, kesitli çizgi, 3B bilim kesiti, oyuncak dünya, kâğıt kesme — `youtube_studio/create`
- Ülkeler haritada konuşuyor: gerçek harita, bayraklı ülke topları, şehir iğneleri, kendi dillerinde cümleler, ülke karşılaştırması — `youtube_studio/create`
- Kanal yarışı: her kanalda başka konu dener, hangisinin tuttuğunu sayılarla söyler, onunla devam eder — `youtube_studio/race, youtube_studio/race_end`
- Klip kanalı: izinli uzun videoların en iyi anlarını her gün bulup Shorts yapar; kampanya ya da kendi yorumumuzla — `youtube_studio/clip_channel, youtube_studio/clip_next, youtube_studio/clip_links, youtube_studio/clip_off`
- Video oynatıcı: oynat, duraklat, sar, sessiz — `video_player/pause, video_player/seek_to`
- Videonun hızını değiştirme — `video_player/speed`

## T. Blender ile 3D
- Yeni proje, düzenleme, betik, önizleme, render — `blender_studio/new, blender_studio/edit, blender_studio/render`
- Gölge çalışması: istenen gün ve saatte, o şehrin güneşiyle, arsanın kuzeyine göre — `blender_studio/shadows`
- Blender'da canlı kurulum: zemin, duvarlar, çatı, pencereler, eşyalar gözünün önünde sırayla gelir; değişiklikte yalnız değişen
- Plan paftası gözünün önünde çizgi çizgi çizilir: akslar, duvarlar, kapılar, yazılar, ölçüler
- Geri al / yinele, canlı Blender — `blender_studio/undo, blender_studio/redo`
- Blender kılavuzunu öğrenme, öğrendiğini anlatma — `blender_studio/learn_all, blender_studio/lessons`
- GLB dışa aktarma, animasyon — `blender_studio/glb, blender_studio/animation`
- Modern villa: konsol, çerçeve, ahşap kaplama, jaluzi
- Havuz, teras, şezlong, ağaç, çit, saksı, yol
- Gerçekçi ışık: fiziksel gökyüzü, gün / akşam, iç mekân kamerası
- “Salonu içeriden göster”, “kuş bakışı”, “akşam ışığında”: bina değişmeden istenen görünüş
- Blender betik koruması: izin listesi, dosya yolu sınırı, sırsız ortam
- Blender programı

## U. Mimari proje ve çizimler
- Kat planı, mobilya, tavan, elektrik / aydınlatma planı — `architect/design`
- Kesit, görünüş, çatı planı, alan tablosu, vaziyet
- DXF (2D / 3D), ölçekli PDF pafta
- Ofisin kendi çizim standardı: her proje senin ruhsat paftaların gibi (aks, kolon, zincir, kod, kot, antet, MO1 / M:2…) — `architect/rules`
- IFC4 BIM, SketchUp Ruby, OBJ
- Döndürme, aynalama, girişi yöne / yola çevirme (ölçüler korunur)
- Yalnız söyleneni değiştirme (gerisi aynen kalır)
- İç kapılar: köşeye, merdivenden uzağa; “banyo kapısı sürgülü olsun” ile değişir
- Oda geçişleri: yalnız başka odadan girilen, kapısız kalan oda söylenir — `architect/check`
- Model cevap vermezse planı sözden kurma: ölçü, kat, oda sayısı
- Modern ev tasarımı: L, U / avlulu, konsollu; garaj, 8 üslup; yapılamayan söylenir — `architect/design`
- Saçak, kaplama, lamel, pergola, baca, güneş paneli, ışıklık, bahçe duvarı: her paftada ve her 3B dosyada aynı
- Bodrum kat: planı, kesitte perde ve radyesi, kuranglezi, merdiveni; tek katlı evde ve apartmanda da — `architect/design`
- Asansör: her katta aynı kuyu, döşeme boşlukları, 1/20 kuyu detayı — `architect/details`
- Galeri boşluğu / asma kat: salonun üstü açık döşeme, cam korkuluk, alandan düşülmüş
- “Asansör ekle”, “bodrum kat ekle”, “galeri boşluğu ekle”: model beklemeden — `architect/edit`
- Dolu tefriş: TV köşesi, 8 kişilik masa, sinema, spor, hobi, teknik oda, giyinme
- “10 güneş paneli koy”, “pergolayı kaldır”, “çatıyı tek eğimli yap”: model beklemeden — `architect/edit`
- Blok apartman ve site: birden çok blok, site içi yol, numaralı otopark, oyun alanı, vaziyet planı, site tablosu — `architect/design`
- “Bir blok daha ekle”, “B blok 8 katlı olsun”, “bloklar arası 15 m”, “A bloğu sola kaydır”: model beklemeden — `architect/edit`
- Perspektif çizimi: ön, arka, kuşbakışı, izometrik, mobilyalı 3B kat planı, kesit ve oda içi; AutoCAD'de düzenlenen çizgi — `architect/perspective`
- AutoCAD 3B modeli: her malzeme kendi katmanında, aynı bloklar tek AutoCAD bloğu, kayıtlı perspektif görünüşler — `autocad_live/model3d, autocad_live/view3d`
- Mobilya her 3B dosyada gerçek biçiminde; sandalye ve koltuk hep masaya, sehpaya bakar
- Blender'da sonradan söylenen aynı projenin üstüne yapılır; elle değiştirdiğin durur
- Aynı istek için tasarım seçenekleri, seçileni projeye çevirme — `architect/options, architect/pick`
- 1/20 detaylar: sistem kesiti, merdiven, ıslak hacim açılımı — `architect/details`
- A1 sunum paftası ve yaklaşık maliyet — `architect/board, architect/cost`
- Render seti: cephe, bahçe, kuş bakışı, akşam, iç mekânlar — `architect/renders`
- Krokiden ve ödev metninden tasarım — `architect/sketch, architect/brief`
- Arsayı yazıldığı gibi okuma: kenar, çekme, TAKS, KAKS, yükseklik; modelin yanlış okuduğunu düzeltme
- Başkasının DXF çizimi: parsel köşeleri, alanlar, ölçüler, yazılar, resmi; arsasına tasarım — `architect/brief`
- Tapu parselini haritadan alma: TKGM ya da Google Earth dosyasından (KML, GeoJSON) metre olarak alan, kenar, köşe; DXF'i ve arsasına tasarım — `architect/brief, file_processor/convert`
- Şantiye hesapları: merdiven, imar, metraj, eğim, ölçek (telefonda da) — `site_tools/stairs, site_tools/zoning, site_tools/takeoff, site_tools/slope, site_tools/scale`
- Gelen IFC modeli: ne var, ne eksik, iki sürümde ne değişti, Excel listesi — `ifc_model/report, ifc_model/excel, ifc_model/compare`
- Gelen modelde duvar ve kapıların yangın dayanımı, dış / iç, taşıyıcı ve U değeri; tesisat, donatı ve profil sayısı — `ifc_model/report`
- Rölöve: telefonda ölçü, laptopta metraj Excel'i, DXF ve plan tarifi — `survey/add, survey/list, survey/excel, survey/dxf, survey/brief, survey/remove`
- Ölçülen mekânların boyası, zemin kaplaması ve süpürgeliği (telefonda da) — `survey/materials`
- Şantiye defteri: telefonda not, laptopta Word raporu — `site_diary/add, site_diary/list, site_diary/report, site_diary/undo`
- Şantiye raporunda her günün ölçülmüş havası — `site_diary/report`
- İş programı: tatilleri atlayan günler, hangi gecikme bitişi kaydırır, Excel çubuk çizelgesi — `work_plan/make, work_plan/delay, work_plan/excel`
- Güneş analizi: cephelerin güneş saati, gölge boyu — `site_tools/sun`
- Engelli rampası, gereken otopark, duvarın U değeri ve yalıtım kalınlığı, çatı, gün ışığı, havuz (rampa telefonda da) — `site_tools/ramp, site_tools/parking, site_tools/insulation, site_tools/roof, site_tools/daylight, site_tools/pool`
- Telefonda su terazisi
- Kurallar, sürümler, kontrol — `architect/rules, architect/versions, architect/check`
- Kapı-pencere listesi, mahal listesi ve ön metraj: çizimden sayılır, Excel'i formüllü — `architect/schedule`
- Mimari eleştirmen: ışık, baş yüksekliği, sirkülasyon; bilerek yapılanı susturma — `architect/accept`
- Çizdiğini istekle karşılaştırma, uymuyorsa düzeltme

## V. AutoCAD
- Aç, 2D plan, 3D katı model, komut, geri al, kaydet — `autocad_live/open, autocad_live/plan2d, autocad_live/model3d, autocad_live/save`
- Açık çizimde alan, boy ve blok sayımı: seçilen yer ya da bütün çizim — `autocad_live/measure`
- Çizimi temizleme; ölçekli PDF basma — `autocad_live/clean, autocad_live/pdf`
- AutoCAD programı

## W. Photoshop
- Görsel gönder, düzenle, geri al, kaydet, kısayollar — `photoshop/edit, photoshop/undo, photoshop/save, photoshop/shortcuts`
- Katmanı adıyla gizleme, gösterme, soldurma, adlandırma; belgeye dokunmadan web kopyası — `photoshop/layers, photoshop/copy`
- Photoshop programı

## X. Yazılım geliştirme
- Kod Ajanı: bütün kodlama tek ekranda, Claude gibi yazışarak — `dev_agent/open`
- Kod Ajanı: sesle iş verme, durum, durdurma, devam — `dev_agent/improve, dev_agent/build, dev_agent/status, dev_agent/stop, dev_agent/resume, dev_agent/run`
- Kod Ajanı: neyi değiştirdiğini söyleme, son işini sesle geri alma — `dev_agent/changes, dev_agent/undo`
- Kod Ajanı: resim ve dosya ekleme
- Kod Ajanı: eklentiler (SKILL.md) ve bağlantılar (MCP, uygulamalar)
- Kod Ajanı: tasarımı yanında canlı gösterme, beğendim / değiştir / baştan yap
- Kod Ajanı: dosya ve projeyi indirme; Word, Excel, sunum, PDF
- Kod Ajanı: internette arama, resim çizme, uygulamayı açık tutma, seçenekli soru
- Kod Ajanı: dosya ağacı, sekmeli kod editörü, projede arama
- Kod Ajanı: gerçek terminal (PowerShell, cmd, bash)
- Kod Ajanı: değişiklikleri dosya dosya, parça parça kabul ya da reddetme
- Kod Ajanı: proje haritası, işlev bulma, kullanılmayan ve riskli kod
- Kod Ajanı: projenin kendi testleriyle denetim, hatanın yerini gösterme
- Kod Ajanı: proje proje kalıcı hafıza
- Kod Ajanı: aynı anda çalışan uzman ajanlar
- Kod Ajanı: sayfayı tıklayarak ve form doldurarak deneme
- Kod Ajanı: / komutları, # not, ! kendi komutun, Claude Code kısayolları
- Kod Ajanı: izin kuralları, kancalar, projenin kendi uzman ajanları
- Kod Ajanı: eski mesaja dönme, dal açma, sohbeti özetleme, yan soru
- Kod Ajanı: arka plan işleri, hedefe ulaşana kadar sürdürme, aralıklarla yineleme
- Kod Ajanı: penceresiz çalışma (python -m code_chat -p)
- Kod Ajanı: PowerShell, CMD ve bash komutu, soru soran konsol programını deneme
- Kod Ajanı: ekrana bakma, fare ve klavyeyle uygulama ve site deneme
- Kod Ajanı: yazdığını bitti demeden kendisi dener, hatayı düzeltip yeniden dener
- Kod Ajanı: sonucu gündelik Türkçeyle anlatır, denenmeyeni açıkça yazar
- Kod Ajanı: belli saatlerde kendiliğinden başlayan kod işleri (/schedule)
- Kod Ajanı: günün ücretsiz kod modellerini kendi bulma (OpenRouter, Mistral, NVIDIA, Gemini)
- Kod Ajanı: başka bir klasörü okumaya açma (/add-dir), kendi kısayolların, yenilikler
- Kod Ajanı: iş yarım kalmaz; hatada, dolu modelde ve kesilen yanıtta sürdürür
- Kod Ajanı: çalışan kodu silen ya da üstüne yazan değişikliği durdurur
- Kod Ajanı: aynı işi birkaç modele yaptırıp en iyisini seçme (/race)
- Kod Ajanı: projenin ayrı kopyasında çalışma (/worktree)
- Kod Ajanı: yazılan dosyaya anında bakma ve projenin biçimlendiricisi
- Kod Ajanı: koda yazılan AI! notlarını yapma (/watch)
- Kod Ajanı: siteyi GitHub Pages'te yayınlama
- Kod Ajanı: isteği açık yazma ve konuşarak yazdırma
- Kod Ajanı: tasarım ve oyun kodu altında canlı; bir yeri göster ve söyle
- Kod Ajanı onayı: komut, gönderme ve bağlantıdan önce sorar
- GitHub: hazırla, geliştir, test, yayınla, birleştir — `github_develop/develop, github_develop/test, github_develop/merge`
- Web sitesi / oyun tasarlama (Arena) — `web_studio/create, web_studio/edit`
- Siteyi yayına hazırlama: kopuk bağlantı, eksik resim, unutulmuş örnek bilgi; yüklenecek paket — `web_studio/check, web_studio/pack`
- Web sitesi Arena'da; Gemini'ye yalnız 'Gemini ile yap' denince — `web_studio/create`
- Kod Ajanı: Arena'nın iki tasarımı yan yana; kodu projeye iner, seçilen değiştirilir
- Kod Ajanı: Git ekranı (dal, kaydet, getir, gönder)
- Kod Ajanı: GitHub'dan eklenti kurma
- Kod Ajanı: her işin sonunda gerçekten ne denendiği
- Kod Ajanı: ayarlar (modeller, limitler, bağlam, izinler, hafıza, veri)
- Kod Ajanı: GitHub hesabı, depo açma, gönderme

## Y. Yeni yetenek öğrenme ve eklentiler
- Yapamadığını öğrenip yeni araç yazma — `learn_new_skill`
- Eklenti inceleme ve onay — `plugin_review`
- Uygulamayı kullanmayı öğrenme — `application_learning/learn`
- Paket kurma — `install_package`

## Z. Sistem izleme, sağlık ve güvenlik
- CPU / RAM / GPU / disk / pil — `system_status, laptop_battery/status`
- Diski neyin doldurduğu ve pilin ne kadar yıprandığı — `disk_cleanup/where, laptop_battery/health`
- Ağ kontrolü, disk temizliği — `network_check, disk_cleanup/scan`
- İnternet hızını ölçme (indirme, yükleme) ve Wi-Fi çekimi — `network_check`
- Hata kaydı ve sistem denetimi — `self_check/full, native_diagnostics`
- İmzalı güncelleme — `self_update/check`
- Testler yeşil olmadan imza yok (Windows + güvenlik + bağımlılık kilidi)
- Yarıda kesilen güncellemeyi kendiliğinden toparlama (düzenlediğin dosyaya dokunmaz)
- Bozuk sürüm açılmazsa önceki sürüme kendiliğinden dönme; sesle önceki sürüme dönme, güncelleme geçmişi, güvenli açılış — `self_update/history`
- Tam Yetki ve onay sistemi — `full_authority/status`
- Okuduğu metnin isteğini senin isteğinden ayırma: sayfa ya da mail Tam Yetki'yi kullanamaz, kalıcı hafızaya talimat yazamaz (telefonda da); okunan adrese senin bilgini taşımadan önce sorma
- Dışarıdan gelen her sözü işaretleme: belge, sayfa, haber, yazışma, toplantı dökümü, video başlığı, dosya adı… içine gizlenmiş emir senin emrin sayılmaz
- Ekranda ya da kameranın önünde yazan emri ve adresi senin sözün saymama; bunu anlamak için yazıyı bu bilgisayar kendisi okur
- Disk dolunca ya da yazarken kapanınca eski dosya yerinde kalır (kendi dosyaların, projeler, hafıza)
- Bozuk ya da eski biçimdeki kayıtta sağlam satırları okuma; bir cihazın bozuk satırı ötekilerin komutunu durdurmaz
- Yapılamayan işe yeşil tik koymama, ondan yanlış ders çıkarmama
- Ortak risk kararı: para, gizli bilgi, silme, gönderme, sistem (bütün ajanlar)
- Bilgisayar güvenliği: virüs koruması, güvenlik duvarı, açılış programları, ağa açık programlar; sızmış parola sorgusu ve yeni parola (parola modele gitmez) — `pc_security/status, pc_security/password_check, pc_security/password_new`
- Dosya ve bağlantı denetimi (açmadan, gitmeden); son bakıştan beri açılışa ya da ağa eklenen programlar — `pc_security/file_check, pc_security/link_check`
- Acil dur: tek sözle her şeyi durdurma, sen açana dek hiçbir iş başlamaz — `job_control/hold`
- Onay penceresi: geç gelen 'evet' iptal sanılmaz (bekliyor/onaylandı/reddedildi/süresi doldu)
- Silme, gönderme ve ödev tesliminde önce tek cümleyle onay
- Sistem uyarıları, ekran süresi — `system_alerts/status, screen_time/report`
- Tek programın süresi, önceki haftayla karşılaştırma, günlük sınır (dolunca söyler, kapatmaz) — `screen_time/limit`

## AA. Medya ve eğlence
- Tartışma odası (JARVIS + ULTRON) — `debate_room/open, debate_room/summary`
- Tartışma odası üç sütun: JARVIS, sen, ULTRON; söz söylendikçe aydınlanır, birine söz verme, birini haklı bulma
- Akıcı ekran: çekirdek ve yüz ayrı süreçte çizilir, sayfa açıkken durur, takılma olursa yeri yazılır
- Tartışma masası: plan, resim, belge koyma; iddiayı kaynağıyla araştırma; eski tartışmaya dönme — `debate_room/show, debate_room/proof, debate_room/last`
- Odak modu, gece vardiyası — `focus_mode/start, night_shift/schedule`
- Haftanın odak süresi, işlere göre — `focus_mode/stats`

## AB. Diğer araçlar
- Uçuş arama — `flight_finder`
- Döviz — `currency`
- Gram altın, çeyrek, gümüş; bir kurun haftada, ayda, yılda ne kadar değiştiği — `currency`
- Oyun güncelleme — `game_updater/update`
- Wake-on-LAN — `wake_lan/wake`
- Protokoller (kayıtlı komut zincirleri) — `protocol/run`
- İş durumu, durum raporu, kontrol merkezi — `work_status, status_report, control_center/open`
- Pencere yanıp sönen uygulamalar — `window_flash`

## AC. Kendiliğinden çalışan parçalar
- Kendiliğinden fark etme: takılan bellek, şarj, kesilen internet, inen dosya — `awareness/recent`
- Konu takibi: istediğin konuda yeni haber çıkınca bir kez söyler — `manage_monitor`
- Mola ve geç saat hatırlatması: bir kez, istersen kapalı — `care_notes/set`
- İki ekrana pencere yerleştirme, oyun modu — `workspace_mode`
- Pencereyi sola, sağa, öbür ekrana koyma; düzeni adıyla saklayıp geri getirme — `workspace_mode/place, workspace_mode/save, workspace_mode/restore`
- Kendini toparlama: ölen mikrofon, takılan araç, yanlışından ders
- Uyku: “uyu” deyince dinlemez, parmak şıklatınca uyanır (toplantıda iki kez); yanında yazı yazmak ve konuşmak uyandırmaz
- Modelsiz de anlaşılan sözler: kapan, uyu, takibi kapat, aramaya bak
- Şifre ve anahtar saklama, iki programın aynı anda yazması, yabancı araç dosyası
- Bilgisayarın bilgisi (işlemci, bellek) izinsiz modele gitmez
- Bilgisayardaki tasarım programlarını tanıma

## AD. Telefon sayfası, pencereler ve ayarlar
- Telefon sayfası: 40 aracın her biri, bilgisayara ve TV'ye giden komutlar
- Telefonda da: saat saat hava, şantiye günleri, altın, kurun değişimi, yakındaki yerler, rampa
- Telefonda söylediğin onay sorulmadan yapılır; laptopta da (para, şifre ve okunan yazının isteği dışında)
- Laptopu telefondan kullanma: ekranı canlı görme, dokunma, sürükleme, yazma, tuşlar; doğrudan şifreli hatla, hat kurulamazsa yavaş yoldan
- Kod Ajanı ve YouTube stüdyosu telefonda: istek yazma, tasarımı canlı deneme, videoyu izleyip yükleme
- Telefon laptopun kamerası olur: canlı görüntü, tarama ve holo masa telefondan görür
- Telefonla gösterilen odanın planı: fotoğraftan tahminle ya da köşeleri ölçerek; ofis standardında DXF, PDF, tefriş önerisi
- Resim, site ve oyun telefondan istenir, laptopta arka planda yapılır, bitince telefonda öne gelir
- Laptop kapalıyken telefonun kendi atölyesi: site, oyun, kod, fotoğraftan plan ve AutoCAD dosyası, YouTube senaryosu; resmi yalnız Gemini çizer
- iPhone'da bütün pencerelerin çarpısı saat çubuğunun altında, kaydırınca da yerinde
- Telefondan fotoğraf, PDF, ödev, DWG verme: FRIDAY okur ya da laptopa gönderir
- Sayfa her cihazda: telefon, tablet, TV, projeksiyon, saat
- İnternet yokken telefon sayfası
- Çekim zayıfken telefon sayfası birkaç saniyede açılır; yeni sürüm ancak tamamı gelince gösterilir
- Cevap gelmeyen istekte telefonun beklemede kalmaması, bozuk ya da dolu depoyla da açılması
- Telefonda da tek soruya tek cevap; sayfa iki sekmede açıksa yalnız konuşan sekme bağlı kalır
- Kapalı telefona şifreli bildirim
- Penceredeki bütün düğmeler ve sayfalar: açılır, hata vermez, kapanır
- FRIDAY'in gösterebildiği her şey: metin, resim, harita, soru, inceleme, kamera, web
- İş kartları: başladı, bitti, olmadı
- Hologram yüz ve konuşan ağız
- Üç çekirdek: Kor, Fırtına, Kristal; seçilenin rengi pencereye, holograma ve telefona geçer
- Açılış: “FRIDAY açılıyor”; bir tıklama geçer, ayardan kapanır
- Çizimler paneli: çizilen projeler, son sürümün paftaları, PDF ve AutoCAD dosyaları
- Çizime ya da gösterilen resme tıklayınca bütün ekranda büyür; tekerlekle yaklaşır, oklarla sayfa değişir
- Ayarlar → Paneller: açılabilen her şey tek listede
- Sohbette yalnız insan dili (program satırı görünmez)
- Ayarlar: her biri değişir, kalır, geri alınır
- Denetimin kapsamı: hangi araç işlemi ve kod dosyası gerçekten denendi
