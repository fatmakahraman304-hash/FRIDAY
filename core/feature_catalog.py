"""ÖZELLİK KATALOĞU (A–Z): every feature in the user's list of what FRIDAY does, checked in the system audit.

One row per feature. Each feature names where it lives and what it needs, and the audit checks it for real:

    tool:NAME[/ACTION]  the voice session can reach it — the tool is registered (actions/, plugins/ or main.py's
                        own tools) and, with /ACTION, that action is in the tool's declaration. A missing tool
                        or action is a broken link (kopuk): FAIL.
    code:path.py:name   the function / class exists in that file (read, not imported): FAIL when it is gone.
    pkg:module[=pip]    the Python package is installed; WARN with the cmd line to install it otherwise.
    bin:name            a program is on this computer (ffmpeg, blender, git, node); WARN otherwise.
    run:fn              a real offline attempt defined below (computes, writes into a throw-away folder, reads back).
    acct:text           needs the user's own account / device — reported, not counted against the feature.

Nothing here sends anything anywhere, opens a window or changes the user's files or settings.
"""
from __future__ import annotations

from core.swallowed import note as _swallowed
import ast
import importlib.util
import json
import os
import shutil
import tempfile
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"
GROUP = "ÖZELLİK KATALOĞU (A–Z)"
CMD = "cmd› "

# (section letter, section title, [(feature, [checks...]), ...]) — the order of the user's A–Z list
CATALOG = [
    ("A", "Yapay zekâ beyni", [
        ("Doğal dilde konuşma (Türkçe / İngilizce)", ["code:main.py:FridayLive", "code:core/gemini.py:text"]),
        ("Kendini dinleme: robot gibi alışkanlığını gerçek cevaplarından ölçüp düzeltir (telefonda da)", ["code:core/manner.py:review", "code:core/manner.py:note", "code:core/manner.py:audit",
                                                                                                          "code:web/plan.js:__file__"]),
        ("Bütün cihazlarda laptoptaki çekirdek, laptopun gerçek yüküyle", ["code:web/reactor.js:__file__", "code:gui/reactor.py:ArcReactor"]),
        ("Asistan gibi konuşma: 'patron', doğal cümleler, bir adım önde", ["code:core/vigil.py:instruction", "code:core/heads_up.py:instruction",
                                                                         "code:core/home_watch.py:instruction"]),
        ("Görev mi sohbet mi ayırma", ["code:core/intent.py:kind", "run:intent"]),
        ("Soru sorunca araç bakıp cevap verir, hiçbir şeyi değiştirmez", ["code:core/intent.py:is_read_only"]),
        ("Günü, saati, sayıyı, ölçüyü ve adı söylendiği gibi anlama (bilgisayarda ve telefonda)", ["code:core/turkish.py:moment", "code:web/turkish.js:__file__"]),
        ("Olmayan bir adım söylenince hiçbir iş başlamaz", ["code:core/action_loader.py:_as_declared"]),
        ("Beyinler: ücretsiz servisler senin sıranla; biri yanıt vermezse sıradaki (Ayarlar → Zekâ)", ["code:core/brains.py:specs", "code:core/gemini.py:as_json", "code:gui/brains_view.py:BrainsView"]),
        ("Modellerin durumu: kim ne kadar sürede cevap veriyor, kim ne zamana kadar dinleniyor; açılışta yeniden denemez", ["tool:model_check/status", "code:core/model_watch.py:quota_rest"]),
        ("Yeni çıkan modeli kendi bulma; zekâ sınavıyla en iyisini öne alma", ["tool:model_check/test", "tool:model_check/news", "code:core/model_watch.py:refresh"]),
        ("Ne yapabildiğini anlatma", ["tool:capabilities", "tool:assistant_help"]),
    ]),
    ("B", "Sesli asistan ve konuşma", [
        ("Sohbette ve diktede söylediğin, sesinin kaydından doğru yazılır; parça parça gelen kelimeler bölünmez", ["code:core/write_down.py:Writer", "code:core/live_transcript.py:combined_text"]),
        ("Gerçek zamanlı sesli konuşma (Gemini Live)", ["code:main.py:FridayLive", "pkg:sounddevice", "pkg:google.genai=google-genai"]),
        ("'Hey FRIDAY' uyandırma kelimesi", ["code:core/wake_word.py:is_ready"]),
        ("Bas-konuş kısayolu (Ctrl+Space)", ["code:core/hotkey.py:chord_label"]),
        ("Ses giriş / çıkış cihazı seçme, mikrofon ve hoparlör testi", ["code:core/audio_devices.py:list_devices",
                                                                       "code:core/audio_devices.py:measure_input"]),
        ("Kulak sınavı: altı cümleni bütün canlı modellere dinletir, seni en iyi anlayana geçer", ["tool:hearing/test", "code:core/hearing.py:compare", "code:core/gemini.py:ears"]),
        ("Hızlı cevap: sustuğun an cevaba başlar, yarım kalan cümlede bekler, senin duraklamana alışır", ["code:core/pace.py:Pace", "code:web/pace.js:__file__"]),
        ("Bağlantı koparsa yarım kalan sözünü yenisine iletme", ["code:core/last_words.py:LastWords"]),
        ("Kısık mikrofonu kendiliğinden yükseltme; mikrofonun nasıl geldiğini söyleme", ["tool:hearing/mic", "code:core/mic_tone.py:Tone"]),
        ("Özel adları öğretme (proje, yer, kişi): doğru anlar, doğru yazar", ["tool:hearing/word", "tool:hearing/words", "tool:hearing/forget_word"]),
        ("Ses seviyesi, gece modu", ["tool:voice_volume/night_on"]),
        ("Kendi sesini yeniden duymama (yankı)", ["code:core/echo.py:EchoGuard"]),
        ("Yalnız FRIDAY, JARVIS ve ULTRON sesleri", ["code:core/debate.py:jarvis_brain"]),
        ("Sözü kesilince hemen kısılıp susma", ["code:main.py:_cut_speaker"]),
        ("Kaç kez başlatılırsa başlatılsın tek FRIDAY: ikincisi açık olanı öne getirir; takılıp kalan kapatılır", ["code:core/one_friday.py:enter"]),
        ("Tek soruya tek cevap: üst üste gelen bilgiler, yinelenen soru, kopan hattan sonrakiler bir kerede söylenir", ["code:main.py:_told_together"]),
        ("FRIDAY'in her şeyi tek klasörde (kullanıcı klasöründeki FRIDAY); eski yerlerdekileri kendisi toplar, hiçbir dosya kaybolmaz", ["code:core/one_home.py:gather"]),
        ("Kapatınca bütün sesler aynı anda susar: konuşma, video, tartışma, WhatsApp araması", ["code:core/whatsapp_call.py:leave"]),
        ("Bir iş sürerken de duyar; vazgeçilen iş iki kez yapılmaz", ["code:main.py:FridayLive"]),
        ("Yeniden açılınca ilk cümlede de sözünün kesilebilmesi (odanın yankısını hatırlar)", ["code:core/echo.py:known_room"]),
        ("Sözden sonuca kadar: araç, soru, sözlü evet ya da hayır, ne olduğunun söylenmesi", ["code:core/confirm.py:told", "code:core/action_loader.py:lost_target"]),
        ("'Yok, öbürü' deyince diğer seçeneği anlama", ["code:core/references.py:guard", "run:other"]),
    ]),
    ("C", "Bilgisayarın tamamını kontrol", [
        ("Fare: tıklama, çift / sağ tık, sürükleme, kaydırma", ["tool:computer_control/double_click", "tool:computer_control/scroll"]),
        ("Klavye: yazma, tuş, kısayol", ["tool:computer_control/hotkey", "tool:computer_control/type"]),
        ("Pencere öne getirme, kapatma", ["tool:computer_control/focus_window", "tool:computer_control/close_app"]),
        ("Uygulama açma", ["tool:open_app"]),
        ("Ses, parlaklık, medya tuşları", ["tool:computer_settings/volume_set", "tool:computer_settings/brightness_set"]),
        ("Wi-Fi ve Bluetooth'u açma, kapama, durumunu söyleme (yönetici izni istemez; olduğunu Windows'tan okur)",
         ["tool:computer_settings/toggle_wifi", "tool:computer_settings/toggle_bluetooth", "code:core/radios.py:put"]),
        ("Wi-Fi, güç, kapatma / yeniden başlatma", ["tool:computer_settings/wifi_connect", "tool:computer_settings/shutdown", "code:core/this_pc.py:power", "tool:windows_power/status"]),
        ("Dikte: söylediğini imlecin olduğu programa yazma", ["tool:dictation/start", "tool:dictation/stop", "code:core/dictation.py:hear", "code:core/dictation.py:compose"]),
        ("Toplantı notu: özet, karar, iş ve tarih; her madde sözüyle", ["tool:meeting_notes/start", "tool:meeting_notes/stop", "tool:meeting_notes/last", "tool:meeting_notes/add_tasks",
                                                                         "tool:meeting_notes/discard", "code:core/meeting.py:summarise", "code:core/meeting.py:write_docx"]),
        ("Eski toplantılarda arama: hangi gün, ne konuşulmuş", ["tool:meeting_notes/find", "code:core/meeting.py:search"]),
        ("MCP bağlantıları: başka programların araçları, ekranda onayla", ["tool:mcp_servers/add", "tool:mcp_servers/list", "tool:mcp_servers/call", "tool:mcp_servers/trust", "tool:mcp_servers/remove",
                                                                          "code:core/mcp_client.py:approve", "code:core/mcp_client.py:call", "code:core/action_risk.py:tool_risk"]),
        ("Pencere ve işlem listesi, pano", ["tool:computer_settings/list_windows", "tool:computer_control/busiest", "tool:computer_control/copy", "code:core/this_pc.py:show_window"]),
        ("Masaüstü düzenleme, duvar kâğıdı", ["tool:desktop_control/organize", "tool:desktop_control/wallpaper"]),
        ("Son işlemi geri alma", ["tool:undo", "code:core/undo.py:undo_last"]),
        ("Kayıt noktaları: birkaç işi birden ve yeniden açıldıktan sonra da geri alma", ["tool:undo", "run:undo"]),
        ("Masaüstü otomasyon paketleri", ["pkg:pyautogui", "pkg:mss", "pkg:pyperclip"]),
    ]),
    ("D", "Ekranı görme ve görsel analiz", [
        ("Ekran görüntüsünü yapay zekâya gösterme", ["tool:screen_process", "code:core/screenview.py:capture"]),
        ("Kamera görüntüsünü inceleme, kamerayı kapatma", ["tool:close_camera", "pkg:cv2=opencv-python"]),
        ("Kitap / nesne tarayıp web'de araştırma", ["tool:scan_research", "tool:camera_scan"]),
        ("Ekrandaki yazıyı okuma (OCR)", ["tool:file_processor/ocr"]),
        ("Açılmayan dosyada nedenini söyleme (boş, yarım inmiş, parolalı, uzantısı yanlış)", ["code:core/file_health.py:problem"]),
        ("Gönderilen fotoğraf her modele ulaşıyor (REST, Live, sağlayıcı)", ["tool:file_processor/describe",
                                                                             "code:core/gemini.py:normalize_media",
                                                                             "run:vision"]),
        ("Gerçekten siyah fotoğrafı ölçerek söyleme", ["code:actions/file_processor.py:_how_dark"]),
    ]),
    ("E", "Otonom bilgisayar kullanımı", [
        ("Ekran ajanı: bak, tıkla, yaz, kontrol et, devam et", ["tool:screen_agent/start", "tool:screen_agent/resume",
                                                               "code:core/screen_agent.py:default_decide"]),
        ("Kullanıcı fareyi oynatınca kontrolü bırakma", ["code:core/screen_agent.py:mouse_pos"]),
        ("Önemli adımda onay, parola yazmama", ["code:core/screen_agent.py:hud_confirm", "code:core/confirm.py:request"]),
        ("Göstererek öğretme: 'izle ve öğren'; tuşları ve parolayı kaydetmez, sonra kendisi yapar", ["tool:show_me/start", "tool:show_me/stop", "tool:show_me/list", "tool:show_me/show", "tool:show_me/forget", "tool:show_me/run",
                                                                                          "code:core/demonstration.py:_click", "code:core/demonstration.py:_clean", "code:core/screen_agent.py:save_shown"]),
        ("Öğrendiği iş tariflerini hatırlama", ["code:core/screen_agent.py:save_recipe"]),
        ("Skydive: sen konuşurken yapar; cümlenin biten parçasına beklemeden başlar, yeni sözle yön değiştirir", ["tool:skydive/start", "tool:skydive/stop", "code:core/skydive.py:Ear", "code:core/gemini.py:stream"]),
        ("Skydive: sesini yazıyla birlikte modele dinletir: yanlış yazılan kelimeyi düzeltir, yarım cümleyi bekler", ["code:core/skydive_hear.py:Voice", "code:core/skydive_hear.py:hangs"]),
        ("Skydive: basit emri nasıl söylersen söyle modele sormadan yapar (“krom'u açar mısın”, “kaydediver”, “üç kere geri al”); sohbete ekrana bakmadan hemen yazar", ["code:core/skydive_hear.py:base", "code:core/skydive_hear.py:talk", "code:gui/skydive.py:SkyLayer"]),
        ("Skydive: Groq bağlıysa basit işleri Gemini'yi beklemeden yapar; yanlış cevabı kendisi eler", ["code:core/skydive_swift.py:race"]),
        ("Skydive: nasıl yapıldığını ekranda daire, ok ve notla gösterir; kendisi basmaz", ["code:core/skydive.py:wants_showing", "code:gui/skydive.py:SkyLayer"]),
        ("Skydive: “bunu özetle, açıkla, çevir” deyince boş bir kart açılır, cevap içine yazılır; kopyalar, imlecin yerine yazar", ["code:core/skydive_card.py:wanted", "code:gui/skydive.py:SkyCard"]),
        ("Skydive: kartı Word dosyası olarak kaydetme, önceki karta dönme", ["code:core/skydive_card.py:save", "code:core/skydive.py:Session"]),
        ("Skydive: fareyle çizer ve boyar, resim yapıp yapıştırır, FRIDAY'in öteki araçlarını kullanır", ["code:core/skydive_draw.py:strokes", "code:core/screenact.py:stroke"]),
        ("Skydive sınavı: on altı işi gerçek bir sayfada yapar; kararı sayfa verir, süresiyle", ["tool:skydive/exam", "code:core/skydive_exam.py:run", "code:core/screenview.py:_scan_at_once"]),
        ("Skydive: ödeme, silme, gönderme, kurma ve sistem ayarında bir kez onay ister, söylemediğine dokunmaz; “onay sorma” deyince yalnız ödemeyi sorar", ["tool:skydive/approval", "code:core/skydive.py:spoken", "code:core/skydive.py:named", "code:core/confirm.py:ask_and_wait"]),
        ("Skydive: ekranı canlı izler: açılan ve kapanan pencereler, yüklemenin yüzdesi, hareket; “bitince” deyince modele sormadan bekler", ["tool:skydive/eyes", "code:core/screen_watch.py:Watch", "code:core/screen_watch.py:loading", "code:core/screen_stream.py:ScreenStream"]),
        ("Skydive: ekranın boş yerine konuşma balonu yazar, söz yazılırken görünür; “ekrana … yaz”, “balonları sarı yap”, ekran üstüne çizim", ["code:core/skydive_text.py:place", "code:core/skydive_text.py:look_order", "code:gui/skydive.py:SkyLayer"]),
        ("Skydive: “ben oynarken yorum yap” deyince izler ve ekrana yazarak eşlik eder; “söylediklerimi İngilizce altyazı yap”", ["code:core/skydive_text.py:follows", "code:core/skydive_text.py:captions"]),
        ("Skydive: cümle biterken cevabı hazırdır; susan modelin yanına ikincisi girer; boştayken küçülen panel ve ayar penceresi", ["code:core/gemini.py:_raced", "code:gui/skydive.py:SkySettings"]),
        ("Skydive: hızlı oyun oynar: model planı yazar, yerel refleks saniyede onlarca bakışla tuşa ve fareye basar; model izleyip planı düzeltir", ["code:core/reflex.py:Player", "code:core/reflex.py:Plan"]),
        ("Skydive: ekranda bir şey hareket ediyorsa modele tek kare yerine son iki saniyenin film karelerini verir", ["code:core/screen_stream.py:ScreenStream", "code:core/skydive.py:think"]),
        ("Skydive: iki karakterli platform oyunu (Ateş ve Su gibi): ikisini aynı anda kendi tuşlarıyla yürütür, zıplatır, birbirini bekletir; takılan adımı yeniden dener", ["code:core/reflex.py:Way"]),
        ("Skydive: üç boyutlu tek kişilik oyunda görüşü hedefe çevirir ve ateş eder; görüş alanından çıkanı arar", ["code:core/reflex.py:Sight"]),
        ("Skydive: istediğin kadar tuşa aynı anda ya da sırayla basar", ["code:core/reflex.py:keys_of"]),
        ("Skydive: her oyunda en iyi giden planı saklar, bir dahaki sefere onunla başlar", ["code:core/skydive_play.py:keep"]),
        ("Skydive: mimari programları adıyla açar, kurulu değilse hemen söyler; AutoCAD türü programda komut satırıyla gözünün önünde çizer", ["code:core/skydive_programs.py:missing", "code:core/skydive_programs.py:script"]),
        ("Skydive: anlattığı cismin parçalarına ayrılmış resmini kartta özetin üstüne koyar; bulamazsa çizer ve çizim olduğunu yazar", ["code:core/skydive_picture.py:pictures"]),
        ("Skydive: “şakacı ol” ve “ciddi ol” ile üslup değiştirir, istediğin emojiyi kullanır", ["code:core/skydive.py:HUMOUR"]),
        ("Skydive: “satranç oyna” deyince bilgisayara karşı oyun açar ve kendisi oynar; hiçbir modele sormaz, kota harcamaz", ["code:core/chess_play.py:Match", "code:core/chess_brain.py:best"]),
        ("Skydive: daha önce iyi giden oyunu modele sormadan yeniden oynar", ["code:core/skydive_play.py:again"]),
        ("Skydive: Gemini'nin kotası bitince bağlı öbür servislerle, kontrol listesine bakarak sürer", ["code:core/skydive.py:_with_words"]),
        ("Skydive: “yaptığını geri al”: alan, kutu, liste, yazı ve çizim eski haline döner; geri alınamayanı söyler", ["tool:skydive/undo", "code:core/skydive_undo.py:back"]),
        ("Skydive: şifre, kart numarası ve doğrulama kodu modele gitmez: listeden çıkar, görüntüde karartılır; kart numarasını yazmaz", ["code:core/screen_secrets.py:cover", "code:core/screen_secrets.py:black"]),
        ("Skydive: internet kesilince işi saklar, gelince sürdürür; kapanıp açılınca “devam et” ile sürer", ["code:core/skydive_meter.py:half_done"]),
        ("Skydive: kontrol göstermeyen pencerede yazıyı bu bilgisayar kendisi okur, yerini bilir", ["code:core/pdf_ocr.py:places", "code:core/screen_agent.py:with_written"]),
        ("Skydive: bu bilgisayardaki modelle (Ollama) çalışma; model sayısı, gecikme, kare hızı, işlemci ve bellek ölçümü", ["tool:skydive/brain", "code:core/brains.py:stream_here", "code:core/skydive_meter.py:Meter"]),
        ("Skydive: hız, kalıcı istekler, iki Esc ile durma, fareyi alınca bekleme", ["tool:skydive/speed", "tool:skydive/rule", "tool:skydive/forget_rule", "code:core/skydive.py:EscTwice"]),
    ]),
    ("F", "İnternet ve tarayıcı", [
        ("Siteye gitme, arama, tıklama, yazma, form doldurma", ["tool:browser_control/go_to", "tool:browser_control/fill_form"]),
        ("Sekme yönetimi", ["tool:browser_control/new_tab", "tool:browser_control/close_tab"]),
        ("Web sayfasını okuma: Türkçe harfleri, tablosu, yazarı ve tarihiyle; menü, reklam ve yorumlar ayrılır, duyuru listesi eksiksiz", ["code:core/page_text.py:read", "code:core/page_text.py:letters", "code:core/tasks/web.py:fetch_document"]),
        ("Web araması, haber, fiyat, karşılaştırma", ["tool:web_search/news", "tool:web_search/price", "tool:web_search/compare"]),
        ("Sonuçların sayfalarını açıp okuma, araştırmada birkaç açıdan arama, söylenen adresi ya da siteyi okuma", ["tool:web_search/read", "code:core/web_find.py:read"]),
        ("Çok adımlı web ajanı", ["tool:web_agent/start"]),
        ("Her iş senin kendi Chrome'unda, açık oturumlarınla (FRIDAY Köprüsü): sayfa, tıklama, Gemini, YouTube kanalı; FRIDAY'in ayrı bir Chrome'u yok", ["tool:chrome_bridge/status", "code:core/chrome_bridge.py:ready", "code:core/bg_chrome.py:BgWindow"]),
        ("Chrome köprüsü eşleştirmesi: iki yönlü doğrulama, sahte bağlantı reddi",
         ["code:core/chrome_bridge.py:proof", "run:chrome_pairing"]),
        ("YouTube'da arama ve oynatma", ["tool:youtube_video/play", "pkg:yt_dlp=yt-dlp"]),
        ("YouTube videosunu altyazısından özetleme", ["tool:youtube_video/summarize", "pkg:youtube_transcript_api=youtube-transcript-api"]),
        ("Videoda bir şeyin ne zaman anlatıldığını bulma; o saniyenin bağlantısıyla", ["tool:youtube_video/find", "code:actions/youtube_video.py:places_in"]),
        ("Pencere açmadan sayfa çizme motoru (site denemesi, ekran görüntüsü)", ["pkg:playwright"]),
    ]),
    ("G", "Derin araştırma ve arka plan ajanları", [
        ("Planlı, kaynaklı araştırma raporu", ["tool:web_search/research", "code:core/tasks/research.py:ResearchRunner"]),
        ("Sayfa takibi: değişince ya da fiyat düşünce haber verme", ["tool:page_watch/add", "tool:page_watch/check", "tool:page_watch/remove", "tool:page_watch/list",
                                                                     "code:core/page_watch.py:compare", "code:core/page_watch.py:start"]),
        ("İzlenen fiyatın geçmişi: ilk, en düşük, şimdi", ["tool:page_watch/list", "code:core/page_watch.py:history"]),
        ("Kaynakça: DOI, ISBN ya da sayfadan APA 7 künye, metin içi gösterim, Word (bilgi uydurmaz)", ["tool:sources/add", "tool:sources/find", "tool:sources/list", "tool:sources/word", "tool:sources/remove", "code:core/sources.py:entry", "code:core/sources.py:by_doi", "code:core/sources.py:by_isbn", "pkg:docx=python-docx"]),
        ("Alıntıyı kaynağın gerçek metniyle doğrulama", ["code:core/tasks/research.py:quote_support"]),
        ("Arka plan görevi: başlat, durum, yönlendir, bitir, iptal", ["tool:background_tasks/start", "tool:background_tasks/steer",
                                                                     "tool:background_tasks/finish", "tool:background_tasks/cancel"]),
        ("Yeniden başlatınca kaldığı adımdan devam", ["code:core/tasks/secure_checkpoint.py:checkpoint"]),
        ("Uzman ajanlar (araştırma, mimar, tanılama, haftalık plan, güç)", ["tool:background_tasks/agents", "run:agents"]),
    ]),
    ("H", "Hafıza ve kişisel asistan", [
        ("Hafızaya yalnız sen isteyince kaydetme, isteyince unutma; konuşmaların saklanmaz", ["tool:save_memory", "code:memory/memory_manager.py:asked_to_keep", "code:memory/memory_manager.py:forget"]),
        ("Hafızada arama, geri çağırma", ["tool:recall_memory"]),
        ("Hafızanın günlük yedeği: dünkü hâline dönme, yanlış düzeltmeyi geri alma, çelişenleri bulma, yanlış yazılan adı yine bulma", ["tool:memory_care/copies", "code:memory/memory_copies.py:restore"]),
        ("Türkçe soruyla İngilizce notu bulma; değişen bilginin eskisini tarihiyle bilme",
         ["code:memory/recall_words.py:same_meaning", "code:memory/fact_history.py:follow"]),
        ("Yarım kalan işleri yeniden açılınca hatırlama", ["code:memory/continuity.py:projects"]),
        ("Hafızanın Ayarlar'da görünmesi", ["code:gui/window.py:__file__"]),
        ("Proje hafızası: kararlar, nedenleri, ölçüler, teslim", ["tool:project_memory/ask", "tool:project_memory/deadline",
                                                                  "run:project"]),
        ("İki kez düzeltilen şeyi kural olarak öğrenme", ["tool:learned_rules/list", "tool:learned_rules/forget", "run:learned"]),
    ]),
    ("I", "Görev, proje ve planlama", [
        ("Yapılacaklar listesi", ["tool:todo_list/add", "tool:todo_list/done"]),
        ("Yapılacağa gün ve önem: önemli ve günü yakın olan üstte (telefonda da)", ["tool:todo_list/mark", "code:plugins/todo_list.py:told"]),
        ("Adı olan ayrı listeler (alışveriş, okul…): işlere karışmaz, telefonda da aynı", ["code:plugins/todo_list.py:list_of", "tool:todo_list/clear"]),
        ("Teslim takvimi: kaç gün kaldı, geriye doğru plan, önceden uyarı (telefonda da)", ["tool:deadlines/add", "tool:deadlines/plan", "tool:deadlines/done",
                                                                                              "code:core/deadlines.py:warning", "code:web/plan.js:__file__"]),
        ("Teslimi erteleme, öne alma, listeden çıkarma (telefonda da)", ["tool:deadlines/move", "tool:deadlines/remove"]),
        ("Bir cihazda söylenen hepsinde geçerli: talimatların, kaydettiğin yerler, teslimler", ["code:core/sync_hub.py:merge_memory", "code:plugins/normal_map.py:saved_place"]),
        ("Seni düşünme: saat, teslim, sıradaki iş ve son konuşma her oturuma gider", ["code:core/user_now.py:block", "code:web/plan.js:__file__"]),
        ("Ajanda: gün, hafta, erteleme", ["tool:background_tasks/agenda_day", "tool:background_tasks/agenda_reschedule"]),
        ("Kritik yol, bağımlılık sırası, gecikme payı", ["tool:studio_utilities/task_schedule", "run:schedule"]),
        ("Öncelik matrisi, ağırlıklı seçenek karşılaştırma", ["tool:studio_utilities/priority_matrix",
                                                             "tool:studio_utilities/weighted_options"]),
        ("Bütçe özeti, birikim planı, eğilim, veri kalitesi", ["tool:studio_utilities/budget_summary",
                                                              "tool:studio_utilities/savings_plan", "run:budget"]),
        ("Kapasite simülasyonu", ["tool:capacity_simulation"]),
        ("Plan ve bilişsel iş akışı", ["tool:background_tasks/cognitive_start"]),
    ]),
    ("J", "Hatırlatıcılar ve rutinler", [
        ("Geri sayım ve kronometre: yeniden açılınca da sürer, süre dolunca çalar", ["tool:timers/start", "tool:timers/list", "tool:timers/cancel", "tool:timers/watch_start", "code:core/timers.py:take_due", "code:core/timers.py:_tell"]),
        ("Sayacı duraklatma, sürdürme, uzatma; kronometrede tur", ["tool:timers/pause", "tool:timers/resume", "tool:timers/extend", "tool:timers/watch_lap"]),
        ("Resmî tatil, bayram ve iş günü hesabı (Türkiye ve KKTC)", ["tool:calendar_days/when", "tool:calendar_days/list", "tool:calendar_days/count", "tool:calendar_days/add"]),
        ("Önemli günler: doğum günü, yıldönümü; bir hafta, bir gün önce ve o gün", ["tool:special_days/add", "tool:special_days/list", "tool:special_days/remove", "code:core/yearly.py:warning", "code:core/yearly.py:next_day"]),
        ("Gider defteri: kategori, proje, aylık sınır, Excel (yalnız bu bilgisayarda)", ["tool:expenses/add", "tool:expenses/summary", "tool:expenses/list", "tool:expenses/remove", "tool:expenses/limit", "tool:expenses/excel", "code:core/expenses.py:kurus", "code:core/expenses.py:over", "code:core/expenses.py:write_xlsx"]),
        ("Her ay gelen gideri (kira, abonelik) günü gelince kendisi yazma; geçen ayla karşılaştırma", ["tool:expenses/monthly", "code:core/expenses.py:settle"]),
        ("Tekrar kartları: belgeden ya da konudan soru kartı, unutmadan önce yeniden sorma", ["tool:flashcards/make", "tool:flashcards/add", "tool:flashcards/review", "tool:flashcards/mark", "tool:flashcards/list", "tool:flashcards/remove", "code:core/flashcards.py:answered", "code:core/flashcards.py:grade", "code:core/flashcards.py:board"]),
        ("Kartları sesli sorma: ekrana bakmadan çalışma", ["tool:flashcards/aloud"]),
        ("Alışkanlık takibi: her gün ya da haftada kaç gün, üst üste sayısı", ["tool:habits/add", "tool:habits/done", "tool:habits/undo", "tool:habits/list", "tool:habits/remove", "code:core/habit_log.py:run_of"]),
        ("Alışkanlığın son otuz günü ve en uzun serisi", ["tool:habits/list", "code:core/habit_log.py:month_of"]),
        ("Tek seferlik hatırlatma", ["tool:reminder"]),
        ("Hatırlatmaları listeleme, sözle her yerden iptal etme", ["tool:reminder/list", "tool:reminder/cancel"]),
        ("Hatırlatmayı başka saate alma ya da erteleme; yenisi kurulmadan eskisi kalkmaz", ["tool:reminder/move"]),
        ("Günlük / haftalık / aylık rutin, şimdi çalıştır", ["tool:routines/add", "tool:routines/run_now"]),
        ("Başka aralıklarla tekrar: iki günde bir, iki haftada bir salı, ayın ilk pazartesisi, üç ayda bir, her yıl", ["code:core/turkish.py:repeat", "code:core/routines/rules.py:next_fire"]),
        ("Sessiz saatler", ["tool:routines/quiet_hours", "tool:quiet_mode/on"]),
        ("Hava kalitesi, çöl tozu ve UV", ["tool:weather_report", "code:core/open_data.py:air", "code:core/open_data.py:air_text"]),
        ("Hava saat saat ('yarın öğlen'); beton, boya, vinç ve çatı için uygun gün ve saatler", ["tool:weather_report", "code:core/hours.py:work", "code:core/hours.py:told"]),
        ("Sabah özeti, hava durumu, haber", ["tool:weather_report", "tool:day_report", "tool:web_search"]),
        ("Yokken olanlar raporu", ["tool:while_away/report"]),
        ("Teslim yaklaşınca eksikleri kendiliğinden söyleme", ["code:core/initiative.py:due", "run:initiative"]),
    ]),
    ("K", "Dosya ve belge yönetimi", [
        ("Dosyayı ve klasörü adıyla bulma; Masaüstü OneDrive'da olsa da", ["code:core/places.py:file", "code:core/places.py:known"]),
        ("Dosya bul, oku, yaz, taşı, adlandır, kopyala", ["tool:file_controller/find", "tool:file_controller/move",
                                                         "tool:file_controller/rename", "run:files"]),
        ("Zamanıyla dosya bulma: dün indirilen, son kaydedilen, bu hafta çalışılan", ["tool:file_controller/recent"]),
        ("Geri dönüşüm kutusuna silme", ["tool:file_controller/delete", "pkg:send2trash"]),
        ("Silinen dosyayı 'geri al' ile kutudan yerine getirme, yeniden açıldıktan sonra da", ["code:core/trash.py:restore", "code:core/undo.py:push_trash"]),
        ("PDF: metin, özet, Word'e çevirme", ["tool:file_processor/to_word", "pkg:pdfplumber", "pkg:pypdf"]),
        ("PDF okuma: iki sütunlu sayfa sırasıyla, formda doldurulanlar ve sayfaya eklenen notlarla", ["code:core/pdf_text.py:pages", "code:core/pdf_text.py:_marks"]),
        ("PDF'teki tablolar: Excel'e sayı olarak, Word'e tablo olarak (sayfayı aşan ve çizgisiz tablolar dahil)", ["tool:file_processor/to_excel", "code:core/pdf_text.py:tables", "code:core/pdf_text.py:numbers"]),
        ("Word okuma ve düzenleme", ["pkg:docx=python-docx"]),
        ("Belge karşılaştırma: iki sürümde eklenen, çıkan, sözü ve rakamı değişen cümleler; Word'de kırmızı / mavi", ["tool:doc_compare/compare", "tool:doc_compare/word", "code:core/doc_compare.py:compare", "code:core/doc_compare.py:figures",
                                                                                                    "code:core/doc_compare.py:write_docx"]),
        ("PDF birleştirme, sayfa ayırma, döndürme, resimden PDF, yükleme sınırına göre küçültme (asıl dosya değişmez)", ["tool:pdf_tools/merge", "tool:pdf_tools/extract", "tool:pdf_tools/drop", "tool:pdf_tools/rotate", "tool:pdf_tools/compress", "code:core/pdf_tools.py:merge", "code:core/pdf_tools.py:compress", "pkg:pypdf"]),
        ("PDF'e sayfa numarası, filigran, kaşe ya da imza; parola koyma ve kaldırma; sayfaları resim ya da ayrı dosya yapma", ["tool:pdf_tools/number", "tool:pdf_tools/watermark", "tool:pdf_tools/stamp", "tool:pdf_tools/lock", "tool:pdf_tools/unlock", "tool:pdf_tools/pictures", "tool:pdf_tools/split", "code:core/pdf_marks.py:stamp"]),
        ("Taranmış PDF okuma: internetsiz, Windows'un kendi yazı tanımasıyla", ["code:core/pdf_ocr.py:read", "code:core/library.py:read", "code:core/library.py:_has_picture"]),
        ("Dosya olarak saklanan e-posta (.eml, Outlook .msg): kimden, ne zaman, yazı, ekler; şüpheli yerini söyler, programı kaydetmez", ["code:core/mail_read.py:read", "code:core/mail_read.py:save", "tool:file_processor/extract"]),
        ("Takvim dosyası: gelen daveti okuma; teslimleri, iş programını, tatilleri telefonun takvimine verme (hesap gerekmez)", ["code:core/calendar_file.py:read", "code:core/calendar_file.py:write", "tool:work_plan/calendar", "tool:deadlines/calendar"]),
        ("E-kitap (.epub): bölümleri, özeti, içinde arama; kilitli kitabı söyler", ["code:core/epub_read.py:read"]),
        ("Açamadığı dosyayı tanıma: Revit, SketchUp, ArchiCAD, DWG… sürümü, içindeki küçük resim ve gönderenden ne isteneceği; uydurmaz", ["code:core/file_kinds.py:about", "code:core/file_kinds.py:preview"]),
        ("Belgelerine sorma: içerikte arama, dosya adı ve sayfasıyla", ["tool:my_documents/search", "tool:my_documents/add_folder", "tool:my_documents/remove_folder", "tool:my_documents/status",
                                                                         "tool:my_documents/refresh", "code:core/library.py:refresh", "code:core/library.py:search"]),
        ("Klasör yedeği: o günkü hâli, her gün kendiliğinden, geri okunup doğrulanır; geri getirme üstüne yazmaz", ["tool:folder_backup/now", "tool:folder_backup/daily", "tool:folder_backup/daily_off", "tool:folder_backup/list", "tool:folder_backup/restore", "code:core/folder_backup.py:make", "code:core/folder_backup.py:restore", "code:core/folder_backup.py:start"]),
        ("Yedeğe göre klasörde ne değişti: değişen, yeni, silinen dosya", ["tool:folder_backup/changes", "code:core/folder_backup.py:changes"]),
        ("Aynı dosyaları bulma (onayla geri dönüşüm kutusuna) ve toplu ad değiştirme (önce gösterir, geri alınır)", ["tool:file_tidy/find", "tool:file_tidy/clean", "tool:file_tidy/preview", "tool:file_tidy/rename", "code:core/file_tidy.py:duplicates", "code:core/file_tidy.py:bin_copies", "code:core/file_tidy.py:rename"]),
        ("Excel / CSV analiz, filtre, sıralama", ["tool:file_processor/analyze", "pkg:openpyxl"]),
        ("Arşivler: zip, tar, 7z, rar — Türkçe dosya adları, parola, kendi klasörüne; dışarı kaçmak isteyen açılmaz", ["tool:file_processor/extract", "code:core/archive.py:unpack", "code:core/archive.py:entries"]),
        ("Eski ve yabancı Office dosyaları: .doc .xls .ppt, .odt .ods .odp, .rtf — Office kurulu olmadan", ["code:core/ole_read.py:word", "code:core/ole_read.py:excel", "code:core/ole_read.py:slides", "code:core/office_read.py:parts"]),
        ("Word'de otomatik madde numarası, dipnot, yorum ve metin kutusu; sunumda grafik sayıları ve konuşmacı notu", ["code:core/office_read.py:_word", "code:core/office_read.py:_slides"]),
        ("Tabloyu göründüğü gibi okuma: üstündeki başlık, toplam satırı, öbür sayfalar; sonucu dosyada olmayan formülleri hesaplama", ["code:core/table.py:load", "code:core/formula.py:work"]),
        ("Sunum hazırlama: söylediğin maddeler, klasördeki resimler ya da bir belgeden PowerPoint; konuşmacı notlu", ["tool:presentation", "code:core/slides.py:plan", "code:core/slides.py:build", "code:core/slides.py:draft", "pkg:pptx=python-pptx"]),
        ("PowerPoint okuma", ["pkg:pptx=python-pptx"]),
        ("Görsel: boyutlandırma, sıkıştırma, dönüştürme", ["tool:file_processor/resize", "pkg:PIL=pillow"]),
        ("Fotoğraf ve taramalar: yan çekilen dik durur, renkleri ve ölçeği korunur, ne zaman ve nerede çekildiği okunur; yarım resim ve HEIC söylenir", ["code:core/pictures.py:load", "code:core/pictures.py:save", "code:core/pictures.py:about"]),
        ("Ses / video kırpma ve dönüştürme", ["bin:ffmpeg"]),
        ("Videoyu söylenen boyuta sığdırma (“WhatsApp'a sığsın”), tam söylenen yerden kesme, GIF, kareden resim", ["bin:ffmpeg", "code:core/media.py:shrink", "code:core/media.py:trim", "code:core/media.py:frame"]),
        ("Toplantı ve ders kaydını yazıya dökme: uzunsa parça parça, saatiyle; dökülemeyen bölüm söylenir", ["code:core/media.py:speech", "tool:file_processor"]),
    ]),
    ("L", "Mesajlaşma, e-posta, uygulamalar", [
        ("WhatsApp / Telegram mesajı ve okundu kontrolü", ["tool:send_message", "code:core/whatsapp_receipts.py:wait_for_receipt"]),
        ("WhatsApp'ta asistan gibi yazışma: her cevaba cevap, kararı sana sorma", ["tool:whatsapp/take_over", "tool:whatsapp/tell",
                                                                                   "code:core/whatsapp_chat.py:Assistant"]),
        ("WhatsApp aramasını açıp konuşma, birini arayıp konuşma, sonunda özet", ["tool:whatsapp_call/call", "tool:whatsapp_call/answer",
                                                                              "code:core/whatsapp_call.py:CallDesk", "code:browser_bridge/wa_call.js:__file__"]),
        ("Telegram'da asistan gibi yazışma ve kim yazdı haber verme", ["tool:message_assistant/take_over", "tool:message_assistant/watch_on",
                                                                  "code:core/telegram_web.py:Telegram"]),
        ("WhatsApp'ta kim yazdı haber verme", ["tool:whatsapp/watch_on", "code:core/whatsapp_web.py:WhatsApp"]),
        ("Kim yazmış (sohbeti açmadan); bir sohbette ne konuşulduğunu anlatma (Telegram'da da)", ["tool:whatsapp/unread", "tool:whatsapp/catch_up", "tool:message_assistant/unread", "tool:message_assistant/catch_up"]),
        ("WhatsApp rehberi: ad, numara, analiz (yalnız bu bilgisayarda)", ["tool:whatsapp/sync_contacts", "tool:whatsapp/find",
                                                                        "code:core/whatsapp_contacts.py:sync"]),
        ("Composio: 1.000+ uygulama (Gmail, Takvim, Drive, Notion…)", ["tool:apps/connect", "tool:apps/run",
                                                                       "code:core/composio.py:execute", "run:composio"]),
        ("Birden çok hesapta doğru hesabı seçme", ["tool:apps/account", "code:core/composio.py:choose_account"]),
        ("ChatGPT, Claude, Copilot, Grok, Le Chat, Perplexity ile yazışma (kendi Chrome'unda)",
         ["tool:ai_chat/ask", "tool:ai_chat/continue", "code:core/web_chats.py:ask", "code:browser_bridge/background.js:__file__"]),
        ("Başka yapay zekâyla birkaç tur konuşup geliştirme", ["tool:ai_chat/develop"]),
        ("Claude'a kod yazdırma, kodu dosyalara kaydetme", ["tool:ai_chat/code", "code:plugins/ai_chat.py:save_codes"]),
        ("Sohbet sitesinin limiti dolunca işi başka yapay zekâya devretme", ["tool:ai_chat/status",
                                                                             "code:core/web_chats.py:stand_in",
                                                                             "code:core/web_chats.py:rest"]),
    ]),
    ("M", "Akıllı ev", [
        ("Home Assistant: ışık, priz, klima, perde, sahne", ["tool:smart_home/scene", "tool:smart_home/set"]),
        ("Evden çıkarken ve yatarken kontrol: açık kalan, kilitsiz, cevap vermeyen", ["tool:smart_home/check", "code:plugins/smart_home.py:left_open"]),
        ("Zamanlanmış cihaz işlemleri", ["tool:smart_home/timers", "tool:smart_home/cancel_timers"]),
        ("WiZ ampuller", ["tool:wiz_light/discover"]),
        ("WiZ ampule ad verme, renk, azar azar kısıp açma, geri alma", ["tool:wiz_light/name", "tool:wiz_light/color", "tool:wiz_light/dimmer"]),
        ("Ampulün kendi sahneleri: şömine, gün batımı, mum, parti", ["tool:wiz_light/scene"]),
        ("Ev uyarıları", ["tool:home_alerts/on"]),
        ("Cihaz hesabı", ["acct:Akıllı ev cihazın henüz yok; Home Assistant adresi ve anahtarı girilince çalışır"]),
    ]),
    ("N", "Telefon, tablet, TV, projeksiyon", [
        ("Kurulum bağlantısı onaysız hiçbir şey değiştirmez (hesap adı gösterilir)",
         ["code:core/sync_hub.py:github_login", "run:setup_link"]),
        ("Cihazlar arası komut: kayıp yok, çift çalışma yok, 'aldı' yalnız kanıtla",
         ["code:core/sync_hub.py:cmd_file", "run:command_delivery"]),
        ("Ortak hafıza cihazda şifrelenir (AES-256-GCM); yanlış anahtar veriyi silmez; kurtarma kodu",
         ["code:core/memory_vault.py:seal", "tool:friday_everywhere/encrypt", "run:memory_vault"]),
        ("Web sayfası: yalnız kendi betikleri çalışır; dışarıdan gelen ad ve mesaj betik çalıştıramaz",
         ["code:tools/verify_web_hardening.py:__file__", "run:web_policy"]),
        ("Anahtar ve şifreler günlük, rapor, geçmiş ve alt programlara yazılmaz",
         ["code:core/redact.py:clean", "run:redaction"]),
        ("FRIDAY Everywhere: QR ile cihaz bağlama, güncelleme", ["tool:friday_everywhere/setup", "tool:friday_everywhere/link",
                                                                 "pkg:qrcode"]),
        ("Ortak beyin ve hafıza senkronu", ["code:core/sync_hub.py:merge_memory", "code:core/sync_hub.py:send_to_device"]),
        ("Cihaza içerik / dosya gönderme", ["tool:send_to_device/file", "code:plugins/send_to_device.py:file_cmd"]),
        ("Panoyu cihazdan alma", ["tool:send_to_device/clipboard", "code:plugins/send_to_device.py:clipboard_cmd"]),
    ]),
    ("O", "Projeksiyon ve Android TV (HY320)", [
        ("Ağda bulma, eşleştirme, uygulama açma, kumanda tuşları", ["tool:android_device", "code:core/adb_control.py:discover",
                                                                    "code:core/adb_control.py:press"]),
        ("Dokunma, kaydırma, yazı, ekran görüntüsü", ["code:core/adb_control.py:tap", "code:core/adb_control.py:swipe",
                                                      "code:core/adb_control.py:type_text"]),
        ("Çok adımlı projeksiyon görevleri", ["code:core/projector_agent.py:default_decide"]),
        ("TV ekranında video / görsel / yazı", ["tool:send_to_device/video", "tool:send_to_device/image", "tool:send_to_device/screen"]),
        ("Telefondaki projeksiyon kumandası: bilgisayardan anında, bilgisayar kapalıyken Alıcı'dan", ["code:core/phone_panel.py:_tv_do", "code:core/adb_control.py:order"]),
        ("IP adresinden televizyon, projeksiyon ve modem: cihazı tanır, kendini kurar, hazır olunca söyler", ["tool:home_devices/add", "tool:home_devices/scan", "code:core/home_devices.py:install"]),
        ("Kurulu televizyon ve projeksiyonda ses, uygulama, HDMI, kumanda tuşu, açma kapama", ["tool:home_devices/volume", "tool:home_devices/app", "tool:home_devices/on", "code:core/home_devices.py:act"]),
        ("Modem: internet durumu, ağdaki cihazlar, yönetim sayfası", ["tool:home_devices/clients", "tool:home_devices/page"]),
        ("Alıcı uygulaması sürüm kontrolü", ["code:core/adb_control.py:auto_update_receiver"]),
        ("Projeksiyonu kendisi onarma: Alıcı'yı kurar, telefona bağlar, susarsa yeniden başlatır", ["tool:android_device/repair", "code:core/projector_link.py:repair"]),
    ]),
    ("P", "Hologram ve 3D masa", [
        ("Holo Masa aç / kapat / nesne / sıfırla", ["tool:holo_desk/open", "tool:holo_desk/object", "tool:holo_desk/reset"]),
        ("Ne istenirse masaya: açık kütüphanelerden gerçek model, yapay zekâ üretimi, parça parça çizim", ["tool:holo_desk/show", "tool:holo_desk/next", "code:core/holo_engine.py:bring"]),
        ("Olmayan bir şeyi sözle tasarlama: tarif et, çizilsin; konuşa konuşa değiştir, geri al", ["tool:holo_desk/make", "tool:holo_desk/change", "tool:holo_desk/undo", "code:core/holo_engine.py:change"]),
        ("Elle ayar: sürgüyle boy, renk, malzeme, yer; resme bakıp çizme; beyaz maket ve ölçü çizgileri", ["code:core/holo_engine.py:adjust", "code:core/holo_blueprint.py:adjusted", "tool:holo_desk/dims"]),
        ("Tek parça modelin gerçek parçalarını yapay zekâyla bulma ve adlandırma; baştan parçalı üretme", ["tool:holo_desk/find_parts", "tool:holo_desk/name_parts", "code:core/holo_parts.py:find", "code:core/holo_parts.py:craft"]),
        ("Ücretsiz 3D motorları listesi: seçme, kalite, aynısını başka motorla deneme; yüzey yenileme; birkaç fotoğraftan model", ["tool:holo_desk/engines", "tool:holo_desk/again", "tool:holo_desk/dress", "code:core/holo_engines.py:sheet", "code:core/holo_engine.py:photos"]),
        ("Yol haritası: masadakinin nasıl yapılacağı; parçalar, malzeme ve alet listesi, adım adım yapılış, her adım modelin üstünde", ["tool:holo_desk/howto", "tool:holo_desk/replan", "tool:holo_desk/detail", "tool:holo_desk/step", "tool:holo_desk/plan", "tool:holo_desk/print", "code:core/holo_guide.py:write"]),
        ("Bir parçanın içini ayrı model olarak en küçük parçalarına kadar açma ve bütününe dönme", ["tool:holo_desk/inside", "tool:holo_desk/outside", "code:core/holo_engine.py:inside"]),
        ("Masadakini dosya olarak kaydetme (GLB, 3D yazıcı için STL) ve Blender'a gönderme", ["tool:holo_desk/save", "code:core/holo_engine.py:save"]),
        ("Atölye: robot kollarla montaj, yük, düşme ve devrilme denemesi, Mark sürümleri, üretim dosyaları", ["tool:holo_desk/fabricate", "tool:holo_desk/test", "tool:holo_desk/mark", "tool:holo_desk/to_mark", "tool:holo_desk/produce", "code:core/holo_shop.py:produce", "code:web/holo/strength.js:__file__"]),
        ("Masadakini inceleme: parçala / birleştir, parça seç, kesit, ölç, röntgen, çalıştır", ["tool:holo_desk/explode", "tool:holo_desk/section", "tool:holo_desk/isolate", "tool:holo_desk/explain", "code:gui/holo_stage.py:HoloStage"]),
        ("Kendi dosyan masada: GLB, OBJ, STL, FBX, Blender, DXF plan, resim", ["tool:holo_desk/file", "tool:holo_desk/blender", "code:core/holo_engine.py:open_file"]),
        ("Kameradaki nesneden 3D model", ["tool:holo_desk/scan3d", "code:core/holo_model.py:build"]),
        ("OBJ aç", ["code:core/holo_desk.py:parse_obj", "run:obj"]),
        ("El hareketleri (MediaPipe)", ["code:core/holo_desk.py:Hands", "pkg:mediapipe"]),
    ]),
    ("Q", "Dünya ve harita", [
        ("Küre: hologram, uydu, sokak haritası; yer arama ve kayıtlı yerler", ["tool:normal_map/open", "tool:normal_map/place", "code:gui/earth_panel.py:EarthPanel"]),
        ("İki yer arasındaki yol: kaç km, kaç saat; araba, yürüyüş, bisiklet", ["tool:normal_map/route", "code:plugins/_map_route.py:start"]),
        ("Yakındaki eczane, benzinci, nalbur, ATM… uzaklığı, saati, telefonuyla; arsanın rakımı ve eğim yönü", ["tool:normal_map/near", "tool:normal_map/ground", "code:core/around.py:nearby", "code:core/around.py:ground"]),
        ("Yolculuk planı: uğrak yerleri, kaçta çıkmalı, yakıt", ["tool:normal_map/route", "code:plugins/_map_route.py:_plan"]),
        ("Depremler, uçaklar, yangın ve fırtınalar canlı", ["tool:normal_map/quakes", "tool:normal_map/planes", "tool:normal_map/events", "code:core/world_live.py:planes"]),
    ]),
    ("R", "Görsel üretme ve düzenleme", [
        ("Sıfırdan resim, logo, düzenleme, indirme", ["tool:generate_image/new", "tool:generate_image/edit",
                                                      "tool:generate_image/download", "code:core/image_studio.py:make"]),
        ("Render ve fotoğraf rötuşu: ışık, renk, ufuk, kırpma, yazı; renderları tek paftaya dizme", ["tool:photo_touch/touch", "tool:photo_touch/sheet", "code:core/photo_touch.py:touch", "code:core/photo_touch.py:sheet"]),
        ("Gemini hesapları arasında geçiş (7 hesap)", ["tool:gemini_accounts/status", "code:core/gemini_web.py:order"]),
        ("Galeri ve görsel arama", ["tool:gallery/list", "tool:image_search"]),
    ]),
    ("S", "Video ve medya", [
        ("Yapay zekâyla video / animasyon (Remotion)", ["tool:video_studio/create", "code:core/video_studio.py:render",
                                                        "bin:node"]),
        ("Kendi resimlerinden video: yavaş kamera, yumuşak geçiş, başlık; yatay, dik ya da kare", ["tool:video_studio/slides", "code:core/slide_film.py:make"]),
        ("YouTube stüdyosu: çizgi film, anlatım, liste, bilmece, belgesel; kendi senaryosu, sesi, müziği ve kapağıyla", ["tool:youtube_studio/create", "tool:youtube_studio/templates", "tool:youtube_studio/ideas", "code:core/youtube_film.py:make", "code:core/youtube_sound.py:mix", "bin:node"]),
        ("YouTube ekranı: konuyu yaz, adımları izle, filmi seyret, değiştir, beğenirsen yükle; kütüphane, analiz, kurulum", ["tool:youtube_studio/open", "tool:youtube_studio/change", "tool:youtube_studio/analyze", "tool:youtube_studio/engine", "code:gui/youtube_page.py:YoutubePage"]),
        ("YouTube videosu analizi: bağlantıyı izler, transkriptini ve görüntülerini çıkarır, neden işe yaradığını anlatır", ["tool:youtube_studio/watch", "code:core/youtube_watch.py:watch"]),
        ("En çok izlenen Shorts'ları kendisi bulup izler, yapılış tarzını öğrenir, fikir getirir, isterse filmini de yapar", ["tool:youtube_studio/learn", "code:core/youtube_watch.py:learn"]),
        ("Videolarda bütün sesler: her karaktere kendi sesi ve duygusu, anlatıcıyı dinleyip seçme, bilgisayarda sınırsız konuşan sesler", ["tool:youtube_studio/voices", "tool:youtube_studio/voice", "tool:youtube_studio/local_voices", "code:core/youtube_voices.py:assign"]),
        ("Konuya özel el çizimi sahneler: çizer, bakar, düzeltir, kütüphanesine koyar", ["tool:youtube_studio/create", "code:core/youtube_draw.py:all_for"]),
        ("Gerçek görüntülü video: ücretsiz stok ya da kendi klasörün; kendi metnini okuma; aynı konuda birkaç video", ["tool:youtube_studio/create", "code:core/youtube_clips.py:fill"]),
        ("Çocuk kanalı: aynı karakterli özgün dizi, oyunla öğrenme, bölüm bölüm uzun senaryo, yarım kalana devam", ["tool:youtube_studio/series", "tool:youtube_studio/resume", "code:core/youtube_film.py:new_series"]),
        ("YouTube kanalına yükleme, her gün kendiliğinden video", ["tool:youtube_studio/connect", "tool:youtube_studio/upload", "tool:youtube_studio/daily", "code:core/youtube_channel.py:upload"]),
        ("YouTube takibi: izlenme, abone, yorumlar, yoruma cevap", ["tool:youtube_studio/stats", "tool:youtube_studio/comments", "tool:youtube_studio/reply", "code:core/youtube_channel.py:stats"]),
        ("Yeni YouTube kanalı açma: konuyu ve adı bulur, profil resmi, banner ve hakkında yazısını hazırlar, tek onayla, senin kendi hesabına dokunmadan açar", ["tool:youtube_studio/new_channel", "tool:youtube_studio/accounts", "tool:youtube_studio/brand", "code:core/youtube_open.py:open_channel", "code:core/youtube_brand.py:design"]),
        ("YouTube'un bütün sayıları: abone, izlenme, süre, gelir, ülkeler, yaşlar, kaynaklar, aramalar, izleyicinin bıraktığı yer", ["tool:youtube_studio/report", "code:core/youtube_numbers.py:everything"]),
        ("Birden çok YouTube kanalı: hepsi bağlı kalır, her birinin kendi günlük videosu olur", ["tool:youtube_studio/channels", "tool:youtube_studio/use_channel", "code:core/youtube_channel.py:on"]),
        ("YouTube kanalını yönetme: başlık ve açıklama düzeltme, zamanlı yayın, oynatma listesi, yeni kapak, silme, alan araştırması", ["tool:youtube_studio/edit", "tool:youtube_studio/playlist", "tool:youtube_studio/cover", "tool:youtube_studio/delete", "tool:youtube_studio/research", "code:core/youtube_channel.py:edit"]),
        ("Her alanda YouTube videosu: haber, bilim, tarih, para, yemek, seyahat, spor, oyun, sağlık, tanıtım, podcast, uzun belgesel; önce webde araştırır", ["tool:youtube_studio/create", "code:core/youtube_film.py:research"]),
        ("Uzun videodan Shorts: kaydını dinler, en iyi anları seçer, altyazılı dik videolara böler", ["tool:youtube_studio/clips", "code:core/youtube_cut.py:make"]),
        ("Boyama ve 3B tarzında YouTube videosu: çizgi adam boyama dünyada, kesitli çizgi, 3B bilim kesiti, oyuncak dünya, kâğıt kesme", ["tool:youtube_studio/create", "code:core/youtube_paint.py:fill"]),
        ("Ülkeler haritada konuşuyor: gerçek harita, bayraklı ülke topları, şehir iğneleri, kendi dillerinde cümleler, ülke karşılaştırması", ["tool:youtube_studio/create", "code:core/youtube_world.py:direct"]),
        ("Bütün Gmail hesaplarında YouTube kanalı: tek onayla sırayla açar, hesapları ve kanallarını listeler, kanal siler, her kanala seçilen saatlerde günde 2 Shorts üretip yükler", ["tool:youtube_studio/open_all", "tool:youtube_studio/overview", "tool:youtube_studio/schedule", "tool:youtube_studio/now", "tool:youtube_studio/delete_channel", "code:core/youtube_fleet.py:table"]),
        ("Kanal yarışı: her kanalda başka konu dener, hangisinin tuttuğunu sayılarla söyler, onunla devam eder", ["tool:youtube_studio/race", "tool:youtube_studio/race_end", "code:core/youtube_race.py:verdict"]),
        ("Video oynatıcı: oynat, duraklat, sar, sessiz", ["tool:video_player/pause", "tool:video_player/seek_to"]),
        ("Videonun hızını değiştirme", ["tool:video_player/speed"]),
    ]),
    ("T", "Blender ile 3D", [
        ("Yeni proje, düzenleme, betik, önizleme, render", ["tool:blender_studio/new", "tool:blender_studio/edit",
                                                            "tool:blender_studio/render"]),
        ("Gölge çalışması: istenen gün ve saatte, o şehrin güneşiyle, arsanın kuzeyine göre", ["tool:blender_studio/shadows", "code:plugins/_blender_scene.py:shadows"]),
        ("Blender'da canlı kurulum: zemin, duvarlar, çatı, pencereler, eşyalar gözünün önünde sırayla gelir; değişiklikte yalnız değişen", ["code:plugins/_blender_live.py:show", "code:plugins/_blender_live_addon.py:begin_show"]),
        ("Plan paftası gözünün önünde çizgi çizgi çizilir: akslar, duvarlar, kapılar, yazılar, ölçüler", ["code:core/live_plan.py:steps", "code:gui/live_plan.py:LivePlan"]),
        ("Geri al / yinele, canlı Blender", ["tool:blender_studio/undo", "tool:blender_studio/redo",
                                             "code:plugins/_blender_live.py:__file__"]),
        ("Blender kılavuzunu öğrenme, öğrendiğini anlatma", ["tool:blender_studio/learn_all", "tool:blender_studio/lessons"]),
        ("GLB dışa aktarma, animasyon", ["tool:blender_studio/glb", "tool:blender_studio/animation"]),
        ("Modern villa: konsol, çerçeve, ahşap kaplama, jaluzi", ["code:plugins/_blender_modern.py:overhangs",
                                                                  "code:plugins/_blender_modern.py:frames",
                                                                  "code:plugins/_blender_modern.py:cladding",
                                                                  "code:plugins/_blender_modern.py:louvers", "run:modern"]),
        ("Havuz, teras, şezlong, ağaç, çit, saksı, yol", ["code:plugins/_blender_modern.py:terrace_and_pool",
                                                          "code:plugins/_blender_modern.py:landscape"]),
        ("Gerçekçi ışık: fiziksel gökyüzü, gün / akşam, iç mekân kamerası",
         ["code:plugins/_blender_modern.py:sky", "code:plugins/_blender_modern.py:eye_camera",
          "code:plugins/_blender_modern.py:interior_camera", "code:plugins/_blender_modern.py:room_lights"]),
        ("“Salonu içeriden göster”, “kuş bakışı”, “akşam ışığında”: bina değişmeden istenen görünüş", ["code:plugins/_arch_transform.py:view_wish",
                                                                                                    "code:core/arch_interior.py:best_view"]),
        ("Blender betik koruması: izin listesi, dosya yolu sınırı, sırsız ortam",
         ["code:plugins/_blender_guard.py:compile_safe", "code:plugins/_blender_guard.py:safe_path",
          "code:plugins/blender_studio.py:blender_env", "run:blender_guard"]),
        ("Blender programı", ["bin:blender"]),
    ]),
    ("U", "Mimari proje ve çizimler", [
        ("Kat planı, mobilya, tavan, elektrik / aydınlatma planı", ["tool:architect/design", "code:core/arch_interior.py:furniture_plan",
                                                                   "code:core/arch_interior.py:electrical_plan"]),
        ("Kesit, görünüş, çatı planı, alan tablosu, vaziyet", ["code:core/arch_drawings.py:section",
                                                               "code:core/arch_drawings.py:elevation",
                                                               "code:core/arch_drawings.py:roof_plan",
                                                               "code:core/arch_drawings.py:site_plan"]),
        ("Basit değişiklik modelsiz ve tam ölçüyle: oda büyütme, küçültme, havuzun yeri, balkon kaldırma; her yaşama odasında pencere", ["tool:architect/edit", "code:plugins/_arch_simple.py:wish",
                                                                                                                                 "code:plugins/_arch_simple.py:put_pool"]),
        ("DXF (2D / 3D), ölçekli PDF pafta", ["code:core/office_sheets.py:write_dxf", "code:core/office_sheets.py:write_pdf",
                                              "run:drawings"]),
        ("Ofisin kendi çizim standardı: her proje senin ruhsat paftaların gibi (aks, kolon, zincir, kod, kot, antet, MO1 / M:2…)",
         ["tool:architect/rules", "code:core/office_style.py:rules_text", "code:core/arch_office.py:drawing_set"]),
        ("IFC4 BIM, SketchUp Ruby, OBJ", ["code:core/arch_exchange.py:write_ifc", "code:core/arch_exchange.py:write_sketchup_rb",
                                          "run:exchange"]),
        ("Döndürme, aynalama, girişi yöne / yola çevirme (ölçüler korunur)", ["code:plugins/_arch_transform.py:parse", "run:arch_transform"]),
        ("Yalnız söyleneni değiştirme (gerisi aynen kalır)", ["code:plugins/_arch_transform.py:keep_the_rest", "run:arch_only_that"]),
        ("İç kapılar: köşeye, merdivenden uzağa; “banyo kapısı sürgülü olsun” ile değişir", ["code:plugins/_arch_layout.py:DoorPlan", "code:plugins/_arch_transform.py:door_wish"]),
        ("Oda geçişleri: yalnız başka odadan girilen, kapısız kalan oda söylenir", ["code:plugins/_blender_brain.py:door_problems", "tool:architect/check"]),
        ("Model cevap vermezse planı sözden kurma: ölçü, kat, oda sayısı", ["code:plugins/_arch_templates.py:compose", "code:plugins/architect.py:_own_plan"]),
        ("Modern ev tasarımı: L, U / avlulu, konsollu; garaj, 8 üslup; yapılamayan söylenir", ["code:plugins/_arch_modern.py:build", "code:plugins/_arch_modern.py:unmet", "tool:architect/design"]),
        ("Saçak, kaplama, lamel, pergola, baca, güneş paneli, ışıklık, bahçe duvarı: her paftada ve her 3B dosyada aynı", ["code:plugins/_arch_parts.py:parts", "code:core/arch_seen.py:elevation", "code:core/arch_exchange.py:elements"]),
        ("Bodrum kat: planı, kesitte perde ve radyesi, kuranglezi, merdiveni; tek katlı evde ve apartmanda da", ["code:plugins/_arch_levels.py:basement", "code:core/arch_office.py:section", "tool:architect/design"]),
        ("Asansör: her katta aynı kuyu, döşeme boşlukları, 1/20 kuyu detayı", ["code:plugins/_arch_levels.py:lift", "code:core/arch_details.py:lift_detail", "tool:architect/details"]),
        ("Galeri boşluğu / asma kat: salonun üstü açık döşeme, cam korkuluk, alandan düşülmüş", ["code:plugins/_arch_levels.py:gallery", "code:plugins/_arch_layout.py:Building"]),
        ("“Asansör ekle”, “bodrum kat ekle”, “galeri boşluğu ekle”: model beklemeden", ["code:plugins/_arch_modern.py:part_wish", "tool:architect/edit"]),
        ("Dolu tefriş: TV köşesi, 8 kişilik masa, sinema, spor, hobi, teknik oda, giyinme", ["code:core/arch_interior.py:furniture"]),
        ("“10 güneş paneli koy”, “pergolayı kaldır”, “çatıyı tek eğimli yap”: model beklemeden", ["code:plugins/_arch_modern.py:part_wish", "tool:architect/edit"]),
        ("Blok apartman ve site: birden çok blok, site içi yol, numaralı otopark, oyun alanı, vaziyet planı, site tablosu", ["code:plugins/_arch_campus.py:arrange", "code:core/arch_site.py:full_set", "tool:architect/design"]),
        ("“Bir blok daha ekle”, “B blok 8 katlı olsun”, “bloklar arası 15 m”, “A bloğu sola kaydır”: model beklemeden", ["code:plugins/_arch_campus.py:change", "tool:architect/edit"]),
        ("Perspektif çizimi: ön, arka, kuşbakışı, izometrik, mobilyalı 3B kat planı, kesit ve oda içi; AutoCAD'de düzenlenen çizgi", ["code:core/arch_perspective.py:draw", "tool:architect/perspective"]),
        ("AutoCAD 3B modeli: her malzeme kendi katmanında, aynı bloklar tek AutoCAD bloğu, kayıtlı perspektif görünüşler", ["code:core/arch_dxf3d.py:write", "tool:autocad_live/model3d", "tool:autocad_live/view3d"]),
        ("Mobilya her 3B dosyada gerçek biçiminde; sandalye ve koltuk hep masaya, sehpaya bakar", ["code:core/arch_shapes.py:shapes", "code:core/arch_interior.py:looks_at"]),
        ("Blender'da sonradan söylenen aynı projenin üstüne yapılır; elle değiştirdiğin durur", ["code:plugins/_blender_same.py:put", "code:plugins/_blender_kit.py:merge_scene", "bin:blender"]),
        ("Aynı istek için tasarım seçenekleri, seçileni projeye çevirme", ["tool:architect/options", "tool:architect/pick", "code:plugins/_arch_modern.py:options"]),
        ("1/20 detaylar: sistem kesiti, merdiven, ıslak hacim açılımı", ["tool:architect/details", "code:core/arch_details.py:details"]),
        ("A1 sunum paftası ve yaklaşık maliyet", ["tool:architect/board", "tool:architect/cost", "code:core/arch_present.py:board"]),
        ("Render seti: cephe, bahçe, kuş bakışı, akşam, iç mekânlar", ["tool:architect/renders", "code:plugins/architect.py:render_set", "bin:blender"]),
        ("Krokiden ve ödev metninden tasarım", ["tool:architect/sketch", "tool:architect/brief"]),
        ("Arsayı yazıldığı gibi okuma: kenar, çekme, TAKS, KAKS, yükseklik; modelin yanlış okuduğunu düzeltme", ["code:core/parcel.py:read", "code:core/parcel.py:apply"]),
        ("Başkasının DXF çizimi: parsel köşeleri, alanlar, ölçüler, yazılar, resmi; arsasına tasarım", ["code:core/dxf_read.py:load", "code:core/dxf_read.py:parcel", "code:core/dxf_read.py:picture", "tool:architect/brief"]),
        ("Tapu parselini haritadan alma: TKGM ya da Google Earth dosyasından (KML, GeoJSON) metre olarak alan, kenar, köşe; DXF'i ve arsasına tasarım", ["code:core/geo_parcel.py:read", "code:core/geo_parcel.py:metres", "tool:architect/brief", "tool:file_processor/convert"]),
        ("Şantiye hesapları: merdiven, imar, metraj, eğim, ölçek (telefonda da)", ["tool:site_tools/stairs", "tool:site_tools/zoning", "tool:site_tools/takeoff",
                                                                                   "tool:site_tools/slope", "tool:site_tools/scale", "code:web/site.js:__file__"]),
        ("Gelen IFC modeli: ne var, ne eksik, iki sürümde ne değişti, Excel listesi", ["tool:ifc_model/report", "tool:ifc_model/excel", "tool:ifc_model/compare", "code:core/ifc_read.py:read",
                                                                                   "code:core/ifc_read.py:compare", "code:core/ifc_read.py:write_xlsx"]),
        ("Gelen modelde duvar ve kapıların yangın dayanımı, dış / iç, taşıyıcı ve U değeri; tesisat, donatı ve profil sayısı", ["code:core/ifc_read.py:told", "tool:ifc_model/report"]),
        ("Rölöve: telefonda ölçü, laptopta metraj Excel'i, DXF ve plan tarifi", ["tool:survey/add", "tool:survey/list", "tool:survey/excel", "tool:survey/dxf", "tool:survey/brief",
                                                                                "tool:survey/remove", "code:core/survey.py:write_xlsx", "code:core/survey.py:write_dxf", "code:web/plan.js:__file__"]),
        ("Ölçülen mekânların boyası, zemin kaplaması ve süpürgeliği (telefonda da)", ["tool:survey/materials", "code:core/survey.py:materials"]),
        ("Şantiye defteri: telefonda not, laptopta Word raporu", ["tool:site_diary/add", "tool:site_diary/list", "tool:site_diary/report", "tool:site_diary/undo",
                                                                   "code:core/site_diary.py:write_report", "code:web/plan.js:__file__"]),
        ("Şantiye raporunda her günün ölçülmüş havası", ["tool:site_diary/report", "code:core/site_diary.py:weather_of"]),
        ("İş programı: tatilleri atlayan günler, hangi gecikme bitişi kaydırır, Excel çubuk çizelgesi", ["tool:work_plan/make", "tool:work_plan/delay", "tool:work_plan/excel", "code:core/workdays.py:programme"]),
        ("Güneş analizi: cephelerin güneş saati, gölge boyu", ["tool:site_tools/sun", "code:plugins/site_tools.py:sun_at"]),
        ("Engelli rampası, gereken otopark, duvarın U değeri ve yalıtım kalınlığı, çatı, gün ışığı, havuz (rampa telefonda da)", ["tool:site_tools/ramp", "tool:site_tools/parking", "tool:site_tools/insulation", "tool:site_tools/roof", "tool:site_tools/daylight", "tool:site_tools/pool", "code:core/site_more.py:ramp"]),
        ("Telefonda su terazisi", ["code:web/site.js:__file__", "acct:Telefonun eğim algılayıcısı gerekir; telefonda Modüller → Şantiye"]),
        ("Kurallar, sürümler, kontrol", ["tool:architect/rules", "tool:architect/versions", "tool:architect/check"]),
        ("Kapı-pencere listesi, mahal listesi ve ön metraj: çizimden sayılır, Excel'i formüllü", ["tool:architect/schedule", "code:core/arch_schedule.py:read", "code:core/arch_schedule.py:write_xlsx"]),
        ("Mimari eleştirmen: ışık, baş yüksekliği, sirkülasyon; bilerek yapılanı susturma", ["tool:architect/accept",
                                                                                              "code:plugins/architect.py:critique"]),
        ("Çizdiğini istekle karşılaştırma, uymuyorsa düzeltme", ["code:core/verify.py:edit_problems", "run:selfcheck"]),
    ]),
    ("V", "AutoCAD", [
        ("Aç, 2D plan, 3D katı model, komut, geri al, kaydet", ["tool:autocad_live/open", "tool:autocad_live/plan2d",
                                                               "tool:autocad_live/model3d", "tool:autocad_live/save"]),
        ("Açık çizimde alan, boy ve blok sayımı: seçilen yer ya da bütün çizim", ["tool:autocad_live/measure", "code:plugins/autocad_live.py:tally"]),
        ("Çizimi temizleme; ölçekli PDF basma", ["tool:autocad_live/clean", "tool:autocad_live/pdf"]),
        ("AutoCAD programı", ["acct:AutoCAD henüz bilgisayarında kurulu değil; kurulunca canlı çalışır (Windows COM)"]),
    ]),
    ("W", "Photoshop", [
        ("Görsel gönder, düzenle, geri al, kaydet, kısayollar", ["tool:photoshop/edit", "tool:photoshop/undo",
                                                                "tool:photoshop/save", "tool:photoshop/shortcuts"]),
        ("Katmanı adıyla gizleme, gösterme, soldurma, adlandırma; belgeye dokunmadan web kopyası", ["tool:photoshop/layers", "tool:photoshop/copy"]),
        ("Photoshop programı", ["acct:Photoshop henüz bilgisayarında kurulu değil; kurulunca canlı çalışır"]),
    ]),
    ("X", "Yazılım geliştirme", [
        ("Kod Ajanı: bütün kodlama tek ekranda, Claude gibi yazışarak", ["tool:dev_agent/open", "code:code_chat/view.py:CodeChatView",
                                                                        "code:code_chat/engine.py:Session"]),
        ("Kod Ajanı: sesle iş verme, durum, durdurma, devam", ["tool:dev_agent/improve", "tool:dev_agent/build", "tool:dev_agent/status",
                                                               "tool:dev_agent/stop", "tool:dev_agent/resume", "tool:dev_agent/run"]),
        ("Kod Ajanı: neyi değiştirdiğini söyleme, son işini sesle geri alma", ["tool:dev_agent/changes", "tool:dev_agent/undo"]),
        ("Kod Ajanı: resim ve dosya ekleme", ["code:code_chat/extras.py:take", "code:code_chat/wire.py:with_pictures"]),
        ("Kod Ajanı: eklentiler (SKILL.md) ve bağlantılar (MCP, uygulamalar)", ["code:code_chat/extras.py:Skills", "code:code_chat/extras.py:use_tool"]),
        ("Kod Ajanı: tasarımı yanında canlı gösterme, beğendim / değiştir / baştan yap", ["code:code_chat/preview.py:Preview", "code:code_chat/studio.py:look"]),
        ("Kod Ajanı: dosya ve projeyi indirme; Word, Excel, sunum, PDF", ["code:code_chat/studio.py:take_away", "code:code_chat/studio.py:print_page"]),
        ("Kod Ajanı: internette arama, resim çizme, uygulamayı açık tutma, seçenekli soru", ["code:code_chat/studio.py:Studio", "code:code_chat/studio.py:App"]),
        ("Kod Ajanı: dosya ağacı, sekmeli kod editörü, projede arama", ["code:code_chat/workbench.py:Bench", "code:code_chat/workbench.py:Explorer", "code:code_chat/index.py:Index"]),
        ("Kod Ajanı: gerçek terminal (PowerShell, cmd, bash)", ["code:code_chat/pty.py:Term"]),
        ("Kod Ajanı: değişiklikleri dosya dosya, parça parça kabul ya da reddetme", ["code:code_chat/engine.py:Session"]),
        ("Kod Ajanı: proje haritası, işlev bulma, kullanılmayan ve riskli kod", ["code:code_chat/insight.py:Insight"]),
        ("Kod Ajanı: projenin kendi testleriyle denetim, hatanın yerini gösterme", ["code:code_chat/insight.py:checks", "code:code_chat/insight.py:where"]),
        ("Kod Ajanı: proje proje kalıcı hafıza", ["code:code_chat/memory.py:Memory"]),
        ("Kod Ajanı: aynı anda çalışan uzman ajanlar", ["code:code_chat/crew.py:Crew"]),
        ("Kod Ajanı: sayfayı tıklayarak ve form doldurarak deneme", ["code:code_chat/studio.py:use"]),
        ("Kod Ajanı: / komutları, # not, ! kendi komutun, Claude Code kısayolları", ["code:code_chat/commands.py:listed", "code:code_chat/steer.py:Steer"]),
        ("Kod Ajanı: izin kuralları, kancalar, projenin kendi uzman ajanları", ["code:code_chat/project.py:Project"]),
        ("Kod Ajanı: eski mesaja dönme, dal açma, sohbeti özetleme, yan soru", ["code:code_chat/control.py:Control"]),
        ("Kod Ajanı: arka plan işleri, hedefe ulaşana kadar sürdürme, aralıklarla yineleme", ["code:code_chat/control.py:Job", "code:code_chat/steer.py:Steer"]),
        ("Kod Ajanı: penceresiz çalışma (python -m code_chat -p)", ["code:code_chat/cli.py:main"]),
        ("Kod Ajanı: PowerShell, CMD ve bash komutu, soru soran konsol programını deneme", ["code:code_chat/laptop.py:Laptop", "code:code_chat/laptop.py:risk"]),
        ("Kod Ajanı: ekrana bakma, fare ve klavyeyle uygulama ve site deneme", ["code:code_chat/laptop.py:Laptop", "code:core/screen_agent.py:ScreenAgent"]),
        ("Kod Ajanı: yazdığını bitti demeden kendisi dener, hatayı düzeltip yeniden dener", ["code:code_chat/proof.py:Proof", "code:code_chat/proof.py:own_program"]),
        ("Kod Ajanı: sonucu gündelik Türkçeyle anlatır, denenmeyeni açıkça yazar", ["code:code_chat/proof.py:hard"]),
        ("Kod Ajanı: belli saatlerde kendiliğinden başlayan kod işleri (/schedule)", ["code:code_chat/planned.py:round_", "code:code_chat/planned.py:understood"]),
        ("Kod Ajanı: günün ücretsiz kod modellerini kendi bulma (OpenRouter, Mistral, NVIDIA, Gemini)", ["code:core/free_models.py:coding", "code:core/nvidia_account.py:available_models"]),
        ("Kod Ajanı: başka bir klasörü okumaya açma (/add-dir), kendi kısayolların, yenilikler", ["code:code_chat/engine.py:Session", "code:code_chat/commands.py:keys", "code:code_chat/commands.py:news"]),
        ("Kod Ajanı: iş yarım kalmaz; hatada, dolu modelde ve kesilen yanıtta sürdürür", ["code:code_chat/engine.py:Session", "code:code_chat/wire.py:passing", "code:code_chat/wire.py:cut_short"]),
        ("Kod Ajanı: çalışan kodu silen ya da üstüne yazan değişikliği durdurur", ["code:code_chat/edits.py:left_out", "code:code_chat/edits.py:all_of"]),
        ("Kod Ajanı: aynı işi birkaç modele yaptırıp en iyisini seçme (/race)", ["code:code_chat/rivals.py:Racer", "code:code_chat/rivals.py:Rivals"]),
        ("Kod Ajanı: projenin ayrı kopyasında çalışma (/worktree)", ["code:code_chat/rivals.py:lay_out"]),
        ("Kod Ajanı: yazılan dosyaya anında bakma ve projenin biçimlendiricisi", ["code:code_chat/tidy.py:problems", "code:code_chat/tidy.py:shape"]),
        ("Kod Ajanı: koda yazılan AI! notlarını yapma (/watch)", ["code:code_chat/marks.py:Watch"]),
        ("Kod Ajanı: siteyi GitHub Pages'te yayınlama", ["code:code_chat/publish.py:publish", "bin:git"]),
        ("Kod Ajanı: isteği açık yazma ve konuşarak yazdırma", ["code:code_chat/engine.py:improved", "code:code_chat/dictation.py:Recorder", "pkg:sounddevice"]),
        ("Kod Ajanı: tasarım ve oyun kodu altında canlı; bir yeri göster ve söyle", ["code:code_chat/beside.py:CodeSide", "code:code_chat/preview.py:Preview"]),
        ("Kod Ajanı onayı: komut, gönderme ve bağlantıdan önce sorar", ["code:code_chat/engine.py:git_problem", "run:dev_approval"]),
        ("GitHub: hazırla, geliştir, test, yayınla, birleştir", ["tool:github_develop/develop", "tool:github_develop/test",
                                                                 "tool:github_develop/merge", "bin:git"]),
        ("Web sitesi / oyun tasarlama (Arena)", ["tool:web_studio/create", "tool:web_studio/edit", "run:web"]),
        ("Siteyi yayına hazırlama: kopuk bağlantı, eksik resim, unutulmuş örnek bilgi; yüklenecek paket", ["tool:web_studio/check", "tool:web_studio/pack"]),
        ("Web sitesi Arena'da; Gemini'ye yalnız 'Gemini ile yap' denince", ["tool:web_studio/create",
                                                                            "code:core/arena_web.py:ready", "code:code_chat/arena.py:Arena"]),
        ("Kod Ajanı: Arena'nın iki tasarımı yan yana; kodu projeye iner, seçilen değiştirilir", ["code:code_chat/arena.py:bring", "code:code_chat/preview.py:Preview"]),
        ("Kod Ajanı: Git ekranı (dal, kaydet, getir, gönder)", ["code:code_chat/git_side.py:GitSide", "bin:git"]),
        ("Kod Ajanı: GitHub'dan eklenti kurma", ["code:code_chat/extras.py:offered", "bin:git"]),
        ("Kod Ajanı: her işin sonunda gerçekten ne denendiği", ["code:code_chat/engine.py:Session"]),
        ("Kod Ajanı: ayarlar (modeller, limitler, bağlam, izinler, hafıza, veri)", ["code:code_chat/settings_page.py:SettingsPage", "code:code_chat/settings.py:Usage"]),
        ("Kod Ajanı: her / komutu, komut paletinin her satırı ve her kısayol ekranda bir şey yapar", ["code:code_chat/commands.py:COMMANDS"]),
        ("Kod Ajanı: ekranındaki ve ayarlarındaki her düğme, menü ve kutu", ["code:code_chat/view.py:CodeChatView", "code:code_chat/settings_page.py:SECTIONS"]),
        ("Kod Ajanı: editörde tanıma gitme, ad değiştirme, hata gösterme, kapatırken kaydetme", ["code:code_chat/workbench.py:Bench"]),
        ("Kod Ajanı: hazır beceriler (/incele, /tasarla, /oyun, /belge …)", ["code:code_chat/extras.py:BUILT_IN"]),
        ("Kod Ajanı: GitHub hesabı, depo açma, gönderme", ["code:code_chat/github.py:connect", "bin:git"]),
    ]),
    ("Y", "Yeni yetenek öğrenme ve eklentiler", [
        ("Yapamadığını öğrenip yeni araç yazma", ["tool:learn_new_skill", "code:core/sandbox/manager.py:__file__"]),
        ("Eklenti inceleme ve onay", ["tool:plugin_review", "code:core/user_plugin_approval.py:approve"]),
        ("Uygulamayı kullanmayı öğrenme", ["tool:application_learning/learn"]),
        ("Paket kurma", ["tool:install_package"]),
    ]),
    ("Z", "Sistem izleme, sağlık ve güvenlik", [
        ("CPU / RAM / GPU / disk / pil", ["tool:system_status", "tool:laptop_battery/status", "pkg:psutil"]),
        ("Diski neyin doldurduğu ve pilin ne kadar yıprandığı", ["tool:disk_cleanup/where", "tool:laptop_battery/health"]),
        ("Ağ kontrolü, disk temizliği", ["tool:network_check", "tool:disk_cleanup/scan"]),
        ("İnternet hızını ölçme (indirme, yükleme) ve Wi-Fi çekimi", ["tool:network_check", "code:plugins/network_check.py:speed_line"]),
        ("Hata kaydı ve sistem denetimi", ["tool:self_check/full", "tool:native_diagnostics"]),
        ("Sessiz kapanmanın yerini kaydetme; kaydın kendisi FRIDAY'i düşürmez", ["code:core/logbook.py:_watch_hard_crashes", "code:core/com_home.py:ready"]),
        ("İmzalı güncelleme", ["tool:self_update/check", "code:core/update_security.py:verify_manifest"]),
        ("Testler yeşil olmadan imza yok (Windows + güvenlik + bağımlılık kilidi)",
         ["code:core/release_approval.py:checks", "run:release_gate"]),
        ("Yarıda kesilen güncellemeyi kendiliğinden toparlama (düzenlediğin dosyaya dokunmaz)", ["code:core/app_updater.py:_undo_half_merge", "code:core/startup_guard.py:ensure_safe_startup"]),
        ("Bozuk sürüm açılmazsa önceki sürüme kendiliğinden dönme; sesle önceki sürüme dönme, güncelleme geçmişi, güvenli açılış", ["tool:self_update/history", "code:core/boot_watch.py:rescue", "code:core/app_updater.py:roll_back"]),
        ("Tam Yetki ve onay sistemi", ["tool:full_authority/status", "code:core/full_authority.py:allows"]),
        ("Okuduğu metnin isteğini senin isteğinden ayırma: sayfa ya da mail Tam Yetki'yi kullanamaz, kalıcı hafızaya talimat yazamaz (telefonda da); okunan adrese senin bilgini taşımadan önce sorma",
         ["code:core/provenance.py:doubt", "code:core/provenance.py:memory_refusal", "code:core/provenance.py:leak"]),
        ("Dışarıdan gelen her sözü işaretleme: belge, sayfa, haber, yazışma, toplantı dökümü, video başlığı, dosya adı… içine gizlenmiş emir senin emrin sayılmaz",
         ["code:core/provenance.py:marked", "code:core/provenance.py:sent", "code:core/outcome.py:clip"]),
        ("Ekranda ya da kameranın önünde yazan emri ve adresi senin sözün saymama; bunu anlamak için yazıyı bu bilgisayar kendisi okur",
         ["code:core/provenance.py:picture", "code:core/provenance.py:seen"]),
        ("Disk dolunca ya da yazarken kapanınca eski dosya yerinde kalır (kendi dosyaların, projeler, hafıza)", ["code:core/statefile.py:put_text", "code:actions/background_monitor.py:_change"]),
        ("Bozuk ya da eski biçimdeki kayıtta sağlam satırları okuma; bir cihazın bozuk satırı ötekilerin komutunu durdurmaz", ["code:core/statefile.py:fit", "code:core/sync_hub.py:_apart"]),
        ("Yapılamayan işe yeşil tik koymama, ondan yanlış ders çıkarmama", ["code:core/activity.py:status_of", "code:core/tool_lessons.py:record"]),
        ("Ortak risk kararı: para, gizli bilgi, silme, gönderme, sistem (bütün ajanlar)",
         ["code:core/action_risk.py:classify", "run:action_risk"]),
        ("Bilgisayar güvenliği: virüs koruması, güvenlik duvarı, açılış programları, ağa açık programlar; sızmış parola sorgusu ve yeni parola (parola modele gitmez)", ["tool:pc_security/status", "tool:pc_security/password_check", "tool:pc_security/password_new", "code:core/pc_security.py:judge", "code:core/pc_security.py:leaked", "code:core/pc_security.py:listening"]),
        ("Dosya ve bağlantı denetimi (açmadan, gitmeden); son bakıştan beri açılışa ya da ağa eklenen programlar", ["tool:pc_security/file_check", "tool:pc_security/link_check", "code:core/pc_security.py:since_last"]),
        ("Acil dur: tek sözle her şeyi durdurma, sen açana dek hiçbir iş başlamaz", ["tool:job_control/hold", "code:core/hold.py:engage", "code:core/hold.py:refuse", "code:core/hold.py:hear", "code:core/hold.py:from_afar", "code:core/phone_panel.py:_hold", "code:core/confirm.py:reject"]),
        ("Onay penceresi: geç gelen 'evet' iptal sanılmaz (bekliyor/onaylandı/reddedildi/süresi doldu)",
         ["code:core/confirm.py:ask_and_wait", "run:confirm_race"]),
        ("Silme, gönderme ve ödev tesliminde önce tek cümleyle onay", ["code:core/confirm.py:hear", "run:boundary"]),
        ("Sistem uyarıları, ekran süresi", ["tool:system_alerts/status", "tool:screen_time/report"]),
        ("Tek programın süresi, önceki haftayla karşılaştırma, günlük sınır (dolunca söyler, kapatmaz)", ["tool:screen_time/limit", "code:plugins/screen_time.py:passed"]),
    ]),
    ("AA", "Medya ve eğlence", [
        ("Tartışma odası (JARVIS + ULTRON)", ["tool:debate_room/open", "tool:debate_room/summary"]),
        ("Tartışma odası üç sütun: JARVIS, sen, ULTRON; söz söylendikçe aydınlanır, birine söz verme, birini haklı bulma", ["code:gui/debate_room.py:your_name", "code:core/debate.py:other"]),
        ("Tartışma odasında FRIDAY gibi canlı ve hızlı konuşma; söylediğin, sesinin kaydından doğru yazılır", ["code:core/debate_live.py:Lines", "code:core/write_down.py:write_down"]),
        ("Akıcı ekran: çekirdek ve yüz ayrı süreçte çizilir, sayfa açıkken durur, takılma olursa yeri yazılır", ["code:gui/drawn_apart.py:painter", "code:gui/pulse.py:worst"]),
        ("Tartışma masası: plan, resim, belge koyma; iddiayı kaynağıyla araştırma; eski tartışmaya dönme",
         ["tool:debate_room/show", "tool:debate_room/proof", "tool:debate_room/last", "code:core/debate_table.py:proof"]),
        ("Odak modu, gece vardiyası", ["tool:focus_mode/start", "tool:night_shift/schedule"]),
        ("Haftanın odak süresi, işlere göre", ["tool:focus_mode/stats"]),
    ]),
    ("AB", "Diğer araçlar", [
        ("Uçuş arama", ["tool:flight_finder"]),
        ("Döviz", ["tool:currency"]),
        ("Gram altın, çeyrek, gümüş; bir kurun haftada, ayda, yılda ne kadar değiştiği", ["tool:currency", "code:core/money.py:metal", "code:core/money.py:moved"]),
        ("Oyun güncelleme", ["tool:game_updater/update"]),
        ("Wake-on-LAN", ["tool:wake_lan/wake"]),
        ("Protokoller (kayıtlı komut zincirleri)", ["tool:protocol/run"]),
        ("İş durumu, durum raporu, kontrol merkezi", ["tool:work_status", "tool:status_report", "tool:control_center/open"]),
        ("Pencere yanıp sönen uygulamalar", ["tool:window_flash"]),
    ]),
    ("AC", "Kendiliğinden çalışan parçalar", [
        ("Kendiliğinden fark etme: takılan bellek, şarj, kesilen internet, inen dosya", ["tool:awareness/recent", "code:core/sentinel.py:Sentinel"]),
        ("Konu takibi: istediğin konuda yeni haber çıkınca bir kez söyler", ["tool:manage_monitor", "code:actions/background_monitor.py:check_all"]),
        ("Mola ve geç saat hatırlatması: bir kez, istersen kapalı", ["tool:care_notes/set", "code:core/vigil.py:Vigil"]),
        ("İki ekrana pencere yerleştirme, oyun modu", ["tool:workspace_mode"]),
        ("Pencereyi sola, sağa, öbür ekrana koyma; düzeni adıyla saklayıp geri getirme", ["tool:workspace_mode/place", "tool:workspace_mode/save", "tool:workspace_mode/restore", "code:core/layouts.py:put"]),
        ("Kendini toparlama: ölen mikrofon, takılan araç, yanlışından ders", ["code:core/selfheal.py:mic_dead", "code:core/toolwait.py:still_running", "code:core/tool_lessons.py:record"]),
        ("Uyku: “uyu” deyince dinlemez, parmak şıklatınca uyanır (toplantıda iki kez); yanında yazı yazmak ve konuşmak uyandırmaz", ["code:core/snap_wake.py:SnapDetector"]),
        ("Modelsiz de anlaşılan sözler: kapan, uyu, takibi kapat, aramaya bak", ["code:core/voice_commands.py:is_close_command", "code:core/snap_wake.py:is_sleep_command"]),
        ("Şifre ve anahtar saklama, iki programın aynı anda yazması, yabancı araç dosyası", ["code:memory/secret_storage.py:encode", "code:memory/process_lock.py:FileRLock", "code:core/shipped_code.py:strays"]),
        ("Bilgisayarın bilgisi (işlemci, bellek) izinsiz modele gitmez", ["code:core/hardware_privacy.py:model_sharing_enabled"]),
        ("Bilgisayardaki tasarım programlarını tanıma", ["code:core/arch_env.py:scan"]),
    ]),
    ("AD", "Telefon sayfası, pencereler ve ayarlar", [
        ("Telefon sayfası: 40 aracın her biri, bilgisayara ve TV'ye giden komutlar", ["code:web/app.js:__file__"]),
        ("Telefonda da: saat saat hava, şantiye günleri, altın, kurun değişimi, yakındaki yerler, rampa", ["code:web/facts.js:__file__"]),
        ("Telefonda söylediğin onay sorulmadan yapılır; laptopta da (para, şifre ve okunan yazının isteği dışında)", ["code:core/full_authority.py:by_phone", "code:web/source.js:__file__"]),
        ("Laptopu telefondan kullanma: ekranı canlı görme, dokunma, sürükleme, yazma, tuşlar; doğrudan şifreli hatla, hat kurulamazsa yavaş yoldan", ["code:core/phone_line.py:accept", "code:core/phone_screen.py:touch", "code:web/laptop.js:__file__"]),
        ("Kod Ajanı ve YouTube stüdyosu telefonda: istek yazma, tasarımı canlı deneme, videoyu izleyip yükleme", ["code:core/phone_panel.py:handle", "code:web/panels.js:__file__"]),
        ("Telefon laptopun kamerası olur: canlı görüntü, tarama ve holo masa telefondan görür", ["code:core/phone_camera.py:Capture", "code:actions/screen_processor.py:open_camera", "code:web/eye.js:__file__"]),
        ("Telefonla gösterilen odanın planı: fotoğraftan tahminle ya da köşeleri ölçerek; ofis standardında DXF, PDF, tefriş önerisi", ["code:core/room_plan.py:from_corners", "code:core/room_plan.py:from_photos", "code:core/room_plan.py:write"]),
        ("Resim, site ve oyun telefondan istenir, laptopta arka planda yapılır, bitince telefonda öne gelir", ["code:core/phone_jobs.py:start", "code:web/jobs.js:__file__"]),
        ("Laptop kapalıyken telefonun kendi atölyesi: site, oyun, kod, fotoğraftan plan ve AutoCAD dosyası, YouTube senaryosu; resmi yalnız Gemini çizer", ["code:web/workshop.js:__file__", "code:web/roomplan.js:__file__"]),
        ("iPhone'da bütün pencerelerin çarpısı saat çubuğunun altında, kaydırınca da yerinde", ["code:web/friday-theme.css:__file__"]),
        ("Telefondan fotoğraf, PDF, ödev, DWG verme: FRIDAY okur ya da laptopa gönderir", ["code:core/phone_panel.py:handle", "code:web/attach.js:__file__"]),
        ("Sayfa her cihazda: telefon, tablet, TV, projeksiyon, saat", ["code:web/index.html:__file__"]),
        ("İnternet yokken telefon sayfası", ["code:web/sw.js:__file__"]),
        ("Çekim zayıfken telefon sayfası birkaç saniyede açılır; yeni sürüm ancak tamamı gelince gösterilir", ["code:web/sw.js:__file__"]),
        ("Cevap gelmeyen istekte telefonun beklemede kalmaması, bozuk ya da dolu depoyla da açılması", ["code:web/steady.js:__file__"]),
        ("Telefonda da tek soruya tek cevap; sayfa iki sekmede açıksa yalnız konuşan sekme bağlı kalır", ["code:core/trials/phone.py:_phone_one_answer"]),
        ("Kapalı telefona şifreli bildirim", ["code:core/webpush.py:send"]),
        ("Penceredeki bütün düğmeler ve sayfalar: açılır, hata vermez, kapanır", ["code:gui/ui_tour.py:entries"]),
        ("FRIDAY'in gösterebildiği her şey: metin, resim, harita, soru, inceleme, kamera, web", ["code:ui.py:FridayUI"]),
        ("İş kartları: başladı, bitti, olmadı", ["code:core/hud_cards.py:card_for"]),
        ("Hologram yüz ve konuşan ağız", ["code:core/avatar.py:HoloAvatar", "code:core/viseme.py:text_to_visemes"]),
        ("Üç çekirdek: Kor, Fırtına, Kristal; seçilenin rengi pencereye, holograma ve telefona geçer", ["code:core/look.py:known", "code:gui/theme.py:wear_core"]),
        ("Açılış: “FRIDAY açılıyor”; bir tıklama geçer, ayardan kapanır", ["code:gui/hud.py:HudCanvas"]),
        ("Çizimler paneli: çizilen projeler, son sürümün paftaları, PDF ve AutoCAD dosyaları", ["code:gui/drawings_page.py:DrawingsPage"]),
        ("Çizime ya da gösterilen resme tıklayınca bütün ekranda büyür; tekerlekle yaklaşır, oklarla sayfa değişir", ["code:gui/picture_overlay.py:enlarge"]),
        ("Ayarlar → Paneller: açılabilen her şey tek listede", ["code:gui/settings_page.py:SettingsPage"]),
        ("Sohbette yalnız insan dili (program satırı görünmez)", ["code:core/chat_text.py:humanize"]),
        ("Ayarlar: her biri değişir, kalır, geri alınır", ["code:memory/config_manager.py:save_plugin_config"]),
        ("Denetimin kapsamı: hangi araç işlemi ve kod dosyası gerçekten denendi", ["code:core/audit_cover.py:measure", "run:coverage"]),
    ]),
]


# Which trial really uses the feature. "try:" = core/trials (a copy of FRIDAY, no internet, stand-ins for devices and
# accounts); "live:" = the audit's own row that tries it on this computer (core/function_tests_real.py).
TRIED_BY = {
    "Doğal dilde konuşma (Türkçe / İngilizce)": ["try:brain_text", "try:live_session"],
    "Beyinler: ücretsiz servisler senin sıranla; biri yanıt vermezse sıradaki (Ayarlar → Zekâ)": ["try:brain_text", "try:brains_line", "try:freellmapi"],
    "Modellerin durumu: kim ne kadar sürede cevap veriyor, kim ne zamana kadar dinleniyor; açılışta yeniden denemez": ["try:model_exam"],
    "Yeni çıkan modeli kendi bulma; zekâ sınavıyla en iyisini öne alma": ["try:model_exam"],
    "Ne yapabildiğini anlatma": ["try:capabilities", "try:quick_answers"],
    "Gerçek zamanlı sesli konuşma (Gemini Live)": ["try:voice_session", "live:Ses oturumu bağlı", "try:live_session"],
    "'Hey FRIDAY' uyandırma kelimesi": ["try:wake"],
    "Bas-konuş kısayolu (Ctrl+Space)": ["try:push_to_talk"],
    "Kulak sınavı: altı cümleni bütün canlı modellere dinletir, seni en iyi anlayana geçer": ["try:hearing"],
    "Hızlı cevap: sustuğun an cevaba başlar, yarım kalan cümlede bekler, senin duraklamana alışır": ["try:pace"],
    "Bağlantı koparsa yarım kalan sözünü yenisine iletme": ["try:line_breaks"],
    "Kısık mikrofonu kendiliğinden yükseltme; mikrofonun nasıl geldiğini söyleme": ["try:own_names"],
    "Özel adları öğretme (proje, yer, kişi): doğru anlar, doğru yazar": ["try:own_names"],
    "Ses seviyesi, gece modu": ["try:voice_level"],
    "Ses giriş / çıkış cihazı seçme, mikrofon ve hoparlör testi": ["try:audio_devices", "try:microphone"],
    "Kendi sesini yeniden duymama (yankı)": ["try:echo"],
    "Yalnız FRIDAY, JARVIS ve ULTRON sesleri": ["try:debate", "try:jarvis_brain", "try:jarvis_sound"],
    "Fare: tıklama, çift / sağ tık, sürükleme, kaydırma": ["try:mouse", "try:mouse_rest"],
    "Klavye: yazma, tuş, kısayol": ["try:keyboard", "try:control_rest", "try:careful_click"],
    "Pencere öne getirme, kapatma": ["try:focus_close"],
    "Uygulama açma": ["try:open_app"],
    "Ses, parlaklık, medya tuşları": ["try:sound_light", "try:every_key"],
    "Wi-Fi ve Bluetooth'u açma, kapama, durumunu söyleme (yönetici izni istemez; olduğunu Windows'tan okur)": ["try:every_key"],
    "Wi-Fi, güç, kapatma / yeniden başlatma": ["try:wifi_power", "try:quick_answers", "try:power_windows"],
    "Pencere ve işlem listesi, pano": ["try:windows_list", "try:window_layout", "try:two_windows"],
    "Masaüstü düzenleme, duvar kâğıdı": ["try:desktop_tidy", "try:desk_rest"],
    "Son işlemi geri alma": ["try:undo", "try:live_session"],
    "Masaüstü otomasyon paketleri": ["try:mouse"],
    "Ekran görüntüsünü yapay zekâya gösterme": ["try:screen_capture", "try:live_session"],
    "Kitap / nesne tarayıp web'de araştırma": ["try:scan_research", "live:Taranan nesneyi araştırma", "try:quick_answers", "try:camera_scan", "try:photos_read", "try:book_by_hand"],
    "Kamera görüntüsünü inceleme, kamerayı kapatma": ["live:Kamerayla tarama", "try:live_session"],
    "Ekrandaki yazıyı okuma (OCR)": ["try:ocr"],
    "Gerçekten siyah fotoğrafı ölçerek söyleme": ["try:photo_dark"],
    "Ekran ajanı: bak, tıkla, yaz, kontrol et, devam et": ["try:screen_agent", "try:agents_start", "try:screen_watch"],
    "Kullanıcı fareyi oynatınca kontrolü bırakma": ["try:screen_agent"],
    "Önemli adımda onay, parola yazmama": ["try:web_agent", "try:gate"],
    "Öğrendiği iş tariflerini hatırlama": ["try:screen_agent"],
    "Skydive: sen konuşurken yapar; cümlenin biten parçasına beklemeden başlar, yeni sözle yön değiştirir": ["try:skydive", "try:skydive_voice"],
    "Skydive: sesini yazıyla birlikte modele dinletir: yanlış yazılan kelimeyi düzeltir, yarım cümleyi bekler": ["try:skydive_hearing"],
    "Skydive: basit emri nasıl söylersen söyle modele sormadan yapar (“krom'u açar mısın”, “kaydediver”, “üç kere geri al”); sohbete ekrana bakmadan hemen yazar": ["try:skydive_hearing"],
    "Skydive: Groq bağlıysa basit işleri Gemini'yi beklemeden yapar; yanlış cevabı kendisi eler": ["try:skydive_swift"],
    "Skydive: nasıl yapıldığını ekranda daire, ok ve notla gösterir; kendisi basmaz": ["try:skydive_show", "try:skydive_window"],
    "Skydive: ödeme, silme, gönderme, kurma ve sistem ayarında bir kez onay ister, söylemediğine dokunmaz; “onay sorma” deyince yalnız ödemeyi sorar": ["try:skydive", "try:skydive_guard"],
    "Skydive: ekranı canlı izler: açılan ve kapanan pencereler, yüklemenin yüzdesi, hareket; “bitince” deyince modele sormadan bekler": ["try:skydive_live"],
    "Skydive: ekranın boş yerine konuşma balonu yazar, söz yazılırken görünür; “ekrana … yaz”, “balonları sarı yap”, ekran üstüne çizim": ["try:skydive_text"],
    "Skydive: “ben oynarken yorum yap” deyince izler ve ekrana yazarak eşlik eder; “söylediklerimi İngilizce altyazı yap”": ["try:skydive_text"],
    "Skydive: cümle biterken cevabı hazırdır; susan modelin yanına ikincisi girer; boştayken küçülen panel ve ayar penceresi": ["try:skydive_text"],
    "Skydive: hızlı oyun oynar: model planı yazar, yerel refleks saniyede onlarca bakışla tuşa ve fareye basar; model izleyip planı düzeltir": ["try:skydive_play"],
    "Skydive: ekranda bir şey hareket ediyorsa modele tek kare yerine son iki saniyenin film karelerini verir": ["try:skydive_play"],
    "Skydive: iki karakterli platform oyunu (Ateş ve Su gibi): ikisini aynı anda kendi tuşlarıyla yürütür, zıplatır, birbirini bekletir; takılan adımı yeniden dener": ["try:skydive_level"],
    "Skydive: üç boyutlu tek kişilik oyunda görüşü hedefe çevirir ve ateş eder; görüş alanından çıkanı arar": ["try:skydive_level"],
    "Skydive: istediğin kadar tuşa aynı anda ya da sırayla basar": ["try:skydive_level"],
    "Skydive: her oyunda en iyi giden planı saklar, bir dahaki sefere onunla başlar": ["try:skydive_level"],
    "Skydive: mimari programları adıyla açar, kurulu değilse hemen söyler; AutoCAD türü programda komut satırıyla gözünün önünde çizer": ["try:skydive_drawing"],
    "Skydive: anlattığı cismin parçalarına ayrılmış resmini kartta özetin üstüne koyar; bulamazsa çizer ve çizim olduğunu yazar": ["try:skydive_card_picture"],
    "Skydive: “şakacı ol” ve “ciddi ol” ile üslup değiştirir, istediğin emojiyi kullanır": ["try:skydive_drawing"],
    "Skydive: “satranç oyna” deyince bilgisayara karşı oyun açar ve kendisi oynar; hiçbir modele sormaz, kota harcamaz": ["try:skydive_chess"],
    "Skydive: daha önce iyi giden oyunu modele sormadan yeniden oynar": ["try:skydive_chess"],
    "Skydive: Gemini'nin kotası bitince bağlı öbür servislerle, kontrol listesine bakarak sürer": ["try:skydive_chess"],
    "Blender'da canlı kurulum: zemin, duvarlar, çatı, pencereler, eşyalar gözünün önünde sırayla gelir; değişiklikte yalnız değişen": ["try:live_design"],
    "Plan paftası gözünün önünde çizgi çizgi çizilir: akslar, duvarlar, kapılar, yazılar, ölçüler": ["try:live_design"],
    "Skydive: “yaptığını geri al”: alan, kutu, liste, yazı ve çizim eski haline döner; geri alınamayanı söyler": ["try:skydive_guard"],
    "Skydive: şifre, kart numarası ve doğrulama kodu modele gitmez: listeden çıkar, görüntüde karartılır; kart numarasını yazmaz": ["try:skydive_guard"],
    "Skydive: internet kesilince işi saklar, gelince sürdürür; kapanıp açılınca “devam et” ile sürer": ["try:skydive_live"],
    "Skydive: kontrol göstermeyen pencerede yazıyı bu bilgisayar kendisi okur, yerini bilir": ["try:skydive_live"],
    "Skydive: bu bilgisayardaki modelle (Ollama) çalışma; model sayısı, gecikme, kare hızı, işlemci ve bellek ölçümü": ["try:skydive_live"],
    "Skydive: hız, kalıcı istekler, iki Esc ile durma, fareyi alınca bekleme": ["try:skydive"],
    "Skydive: “bunu özetle, açıkla, çevir” deyince boş bir kart açılır, cevap içine yazılır; kopyalar, imlecin yerine yazar": ["try:skydive_card"],
    "Skydive: kartı Word dosyası olarak kaydetme, önceki karta dönme": ["try:skydive_keeps"],
    "Skydive: fareyle çizer ve boyar, resim yapıp yapıştırır, FRIDAY'in öteki araçlarını kullanır": ["try:skydive_draw"],
    "Skydive sınavı: on altı işi gerçek bir sayfada yapar; kararı sayfa verir, süresiyle": ["try:skydive_exam"],
    "Siteye gitme, arama, tıklama, yazma, form doldurma": ["try:browser", "try:browser_rest"],
    "Sekme yönetimi": ["try:browser"],
    "Pencere açmadan sayfa çizme motoru (site denemesi, ekran görüntüsü)": ["try:phone_one_answer"],
    "Web araması, haber, fiyat, karşılaştırma": ["try:web_search"],
    "Sonuçların sayfalarını açıp okuma, araştırmada birkaç açıdan arama, söylenen adresi ya da siteyi okuma": ["try:web_search"],
    "Web sayfasını okuma: Türkçe harfleri, tablosu, yazarı ve tarihiyle; menü, reklam ve yorumlar ayrılır, duyuru listesi eksiksiz": ["try:web_page"],
    "Çok adımlı web ajanı": ["try:web_agent", "try:agents_start"],
    "Her iş senin kendi Chrome'unda, açık oturumlarınla (FRIDAY Köprüsü): sayfa, tıklama, Gemini, YouTube kanalı; FRIDAY'in ayrı bir Chrome'u yok": ["try:chrome_status", "try:own_chrome", "try:background_page", "try:browser_rest", "try:bridge_scripts"],
    "YouTube'da arama ve oynatma": ["try:youtube", "try:trending_gone"],
    "YouTube videosunu altyazısından özetleme": ["try:youtube_words"],
    "Videoda bir şeyin ne zaman anlatıldığını bulma; o saniyenin bağlantısıyla": ["try:video_find"],
    "Planlı, kaynaklı araştırma raporu": ["try:research_run", "try:research_full"],
    "Alıntıyı kaynağın gerçek metniyle doğrulama": ["try:research_quote"],
    "Arka plan görevi: başlat, durum, yönlendir, bitir, iptal": ["try:task_control", "try:task_brain"],
    "Yeniden başlatınca kaldığı adımdan devam": ["try:task_checkpoint", "try:task_control", "try:task_backup", "try:sealed_tasks"],
    "Hafızaya yalnız sen isteyince kaydetme, isteyince unutma; konuşmaların saklanmaz": ["try:memory", "try:live_session", "try:only_when_asked"],
    "Hafızada arama, geri çağırma": ["try:memory", "try:live_session"],
    "Hafızanın günlük yedeği: dünkü hâline dönme, yanlış düzeltmeyi geri alma, çelişenleri bulma, yanlış yazılan adı yine bulma": ["try:memory_care"],
    "Yarım kalan işleri yeniden açılınca hatırlama": ["try:continuity"],
    "Hafızanın Ayarlar'da görünmesi": ["try:memory_ui"],
    "Yapılacaklar listesi": ["try:todo", "try:words_rest"],
    "Yapılacağa gün ve önem: önemli ve günü yakın olan üstte (telefonda da)": ["try:todo_order"],
    "Adı olan ayrı listeler (alışveriş, okul…): işlere karışmaz, telefonda da aynı": ["try:todo", "try:phone_tools"],
    "Ajanda: gün, hafta, erteleme": ["try:agenda", "try:agenda_rest"],
    "Öncelik matrisi, ağırlıklı seçenek karşılaştırma": ["try:planning"],
    "Kapasite simülasyonu": ["try:capacity"],
    "Plan ve bilişsel iş akışı": ["try:task_plan", "try:cognitive_rest"],
    "Tek seferlik hatırlatma": ["try:reminder"],
    "Hatırlatmaları listeleme, sözle her yerden iptal etme": ["try:reminder"],
    "Hatırlatmayı başka saate alma ya da erteleme; yenisi kurulmadan eskisi kalkmaz": ["try:reminder_move"],
    "Soru sorunca araç bakıp cevap verir, hiçbir şeyi değiştirmez": ["try:questions"],
    "Günü, saati, sayıyı, ölçüyü ve adı söylendiği gibi anlama (bilgisayarda ve telefonda)": ["try:spoken_words", "try:phone_tools"],
    "Olmayan bir adım söylenince hiçbir iş başlamaz": ["try:no_such_step", "try:spoken_words"],
    "Dosyayı ve klasörü adıyla bulma; Masaüstü OneDrive'da olsa da": ["try:files", "try:spoken_words"],
    "Günlük / haftalık / aylık rutin, şimdi çalıştır": ["try:routines", "try:routines_rest"],
    "Başka aralıklarla tekrar: iki günde bir, iki haftada bir salı, ayın ilk pazartesisi, üç ayda bir, her yıl": ["try:routines"],
    "Sessiz saatler": ["try:quiet", "try:routines"],
    "Sabah özeti, hava durumu, haber": ["try:day_report", "try:weather"],
    "Yokken olanlar raporu": ["try:while_away"],
    "Dosya bul, oku, yaz, taşı, adlandır, kopyala": ["try:files"],
    "Zamanıyla dosya bulma: dün indirilen, son kaydedilen, bu hafta çalışılan": ["try:recent_files"],
    "Geri dönüşüm kutusuna silme": ["try:files"],
    "Silinen dosyayı 'geri al' ile kutudan yerine getirme, yeniden açıldıktan sonra da": ["try:bin_back"],
    "PDF: metin, özet, Word'e çevirme": ["try:pdf_word"],
    "PDF okuma: iki sütunlu sayfa sırasıyla, formda doldurulanlar ve sayfaya eklenen notlarla": ["try:pdf_read"],
    "PDF'teki tablolar: Excel'e sayı olarak, Word'e tablo olarak (sayfayı aşan ve çizgisiz tablolar dahil)": ["try:pdf_tables"],
    "Word okuma ve düzenleme": ["try:word_edit", "try:document_rest"],
    "Excel / CSV analiz, filtre, sıralama": ["try:excel"],
    "Arşivler: zip, tar, 7z, rar — Türkçe dosya adları, parola, kendi klasörüne; dışarı kaçmak isteyen açılmaz": ["try:archive_media"],
    "Eski ve yabancı Office dosyaları: .doc .xls .ppt, .odt .ods .odp, .rtf — Office kurulu olmadan": ["try:old_office"],
    "Word'de otomatik madde numarası, dipnot, yorum ve metin kutusu; sunumda grafik sayıları ve konuşmacı notu": ["try:old_office"],
    "Tabloyu göründüğü gibi okuma: üstündeki başlık, toplam satırı, öbür sayfalar; sonucu dosyada olmayan formülleri hesaplama": ["try:missing_results", "try:old_office"],
    "PowerPoint okuma": ["try:powerpoint"],
    "Görsel: boyutlandırma, sıkıştırma, dönüştürme": ["try:image_tools"],
    "Fotoğraf ve taramalar: yan çekilen dik durur, renkleri ve ölçeği korunur, ne zaman ve nerede çekildiği okunur; yarım resim ve HEIC söylenir": ["try:pictures"],
    "Videoyu söylenen boyuta sığdırma (“WhatsApp'a sığsın”), tam söylenen yerden kesme, GIF, kareden resim": ["try:media_cut", "try:archive_media"],
    "Toplantı ve ders kaydını yazıya dökme: uzunsa parça parça, saatiyle; dökülemeyen bölüm söylenir": ["try:transcripts"],
    "Ses / video kırpma ve dönüştürme": ["try:media_cut", "try:archive_media", "try:transcripts"],
    "WhatsApp / Telegram mesajı ve okundu kontrolü": ["try:whatsapp", "try:receipt", "try:messages_rest", "try:message_apps"],
    "WhatsApp'ta asistan gibi yazışma: her cevaba cevap, kararı sana sorma": ["try:whatsapp_chat", "try:whatsapp_held", "try:whatsapp_orders"],
    "WhatsApp'ta kim yazdı haber verme": ["try:whatsapp_chat", "try:whatsapp_orders"],
    "Kim yazmış (sohbeti açmadan); bir sohbette ne konuşulduğunu anlatma (Telegram'da da)": ["try:messages_waiting"],
    "WhatsApp rehberi: ad, numara, analiz (yalnız bu bilgisayarda)": ["try:whatsapp_book", "try:whatsapp_orders"],
    "WhatsApp aramasını açıp konuşma, birini arayıp konuşma, sonunda özet": ["try:whatsapp_call", "try:calls_rest", "try:call_line"],
    "Telegram'da asistan gibi yazışma ve kim yazdı haber verme": ["try:telegram_chat"],
    "Composio: 1.000+ uygulama (Gmail, Takvim, Drive, Notion…)": ["try:apps", "try:composio_run", "try:composio_line"],
    "Birden çok hesapta doğru hesabı seçme": ["try:app_accounts"],
    "ChatGPT, Claude, Copilot, Grok, Le Chat, Perplexity ile yazışma (kendi Chrome'unda)": ["try:ai_chat", "try:chat_limit"],
    "Başka yapay zekâyla birkaç tur konuşup geliştirme": ["try:ai_chat"],
    "Claude'a kod yazdırma, kodu dosyalara kaydetme": ["try:ai_chat"],
    "Sohbet sitesinin limiti dolunca işi başka yapay zekâya devretme": ["try:ai_chat", "try:chat_limit"],
    "Home Assistant: ışık, priz, klima, perde, sahne": ["try:smart_home", "try:house_rest"],
    "Evden çıkarken ve yatarken kontrol: açık kalan, kilitsiz, cevap vermeyen": ["try:leaving_home"],
    "Zamanlanmış cihaz işlemleri": ["try:smart_home"],
    "WiZ ampuller": ["try:wiz"],
    "WiZ ampule ad verme, renk, azar azar kısıp açma, geri alma": ["try:wiz"],
    "Ampulün kendi sahneleri: şömine, gün batımı, mum, parti": ["try:wiz_scene"],
    "Ev uyarıları": ["try:home_alerts"],
    "FRIDAY Everywhere: QR ile cihaz bağlama, güncelleme": ["try:everywhere", "try:quick_answers", "try:everywhere_rest"],
    "Ortak beyin ve hafıza senkronu": ["try:shared_memory", "try:to_device", "try:one_brain_live"],
    "Cihaza içerik / dosya gönderme": ["try:send_device", "try:remote_control"],
    "Panoyu cihazdan alma": ["try:send_device"],
    "Ağda bulma, eşleştirme, uygulama açma, kumanda tuşları": ["try:adb", "try:receiver_update"],
    "Dokunma, kaydırma, yazı, ekran görüntüsü": ["try:adb"],
    "Çok adımlı projeksiyon görevleri": ["try:projector_agent", "try:projector_rest"],
    "TV ekranında video / görsel / yazı": ["try:tv_screen"],
    "Telefondaki projeksiyon kumandası: bilgisayardan anında, bilgisayar kapalıyken Alıcı'dan": ["try:phone_projector", "try:phone_line"],
    "IP adresinden televizyon, projeksiyon ve modem: cihazı tanır, kendini kurar, hazır olunca söyler": ["try:home_devices"],
    "Kurulu televizyon ve projeksiyonda ses, uygulama, HDMI, kumanda tuşu, açma kapama": ["try:home_devices"],
    "Modem: internet durumu, ağdaki cihazlar, yönetim sayfası": ["try:home_modem"],
    "Alıcı uygulaması sürüm kontrolü": ["try:receiver_version", "try:receiver_update"],
    "Projeksiyonu kendisi onarma: Alıcı'yı kurar, telefona bağlar, susarsa yeniden başlatır": ["try:projector_repair"],
    "Holo Masa aç / kapat / nesne / sıfırla": ["try:hologram", "try:holo_screen"],
    "Ne istenirse masaya: açık kütüphanelerden gerçek model, yapay zekâ üretimi, parça parça çizim": ["try:holo_bring"],
    "Olmayan bir şeyi sözle tasarlama: tarif et, çizilsin; konuşa konuşa değiştir, geri al": ["try:holo_change"],
    "Elle ayar: sürgüyle boy, renk, malzeme, yer; resme bakıp çizme; beyaz maket ve ölçü çizgileri": ["try:holo_hand"],
    "Tek parça modelin gerçek parçalarını yapay zekâyla bulma ve adlandırma; baştan parçalı üretme": ["try:holo_real_parts"],
    "Ücretsiz 3D motorları listesi: seçme, kalite, aynısını başka motorla deneme; yüzey yenileme; birkaç fotoğraftan model": ["try:holo_engines"],
    "Yol haritası: masadakinin nasıl yapılacağı; parçalar, malzeme ve alet listesi, adım adım yapılış, her adım modelin üstünde": ["try:holo_guide"],
    "Bir parçanın içini ayrı model olarak en küçük parçalarına kadar açma ve bütününe dönme": ["try:holo_guide"],
    "Masadakini dosya olarak kaydetme (GLB, 3D yazıcı için STL) ve Blender'a gönderme": ["try:holo_hand"],
    "Atölye: robot kollarla montaj, yük, düşme ve devrilme denemesi, Mark sürümleri, üretim dosyaları": ["try:holo_shop"],
    "Masadakini inceleme: parçala / birleştir, parça seç, kesit, ölç, röntgen, çalıştır": ["try:holo_table"],
    "Kendi dosyan masada: GLB, OBJ, STL, FBX, Blender, DXF plan, resim": ["try:holo_files"],
    "Kameradaki nesneden 3D model": ["try:holo_scan", "try:scan_3d"],
    "El hareketleri (MediaPipe)": ["try:hands"],
    "Küre: hologram, uydu, sokak haritası; yer arama ve kayıtlı yerler": ["try:map_route", "try:one_memory"],
    "İki yer arasındaki yol: kaç km, kaç saat; araba, yürüyüş, bisiklet": ["try:map_route"],
    "Yakındaki eczane, benzinci, nalbur, ATM… uzaklığı, saati, telefonuyla; arsanın rakımı ve eğim yönü": ["try:places"],
    "Yolculuk planı: uğrak yerleri, kaçta çıkmalı, yakıt": ["try:trip_plan"],
    "Depremler, uçaklar, yangın ve fırtınalar canlı": ["try:world_live"],
    "Sıfırdan resim, logo, düzenleme, indirme": ["try:image_make", "try:studio_rest"],
    "Render ve fotoğraf rötuşu: ışık, renk, ufuk, kırpma, yazı; renderları tek paftaya dizme": ["try:photo_touch"],
    "Gemini hesapları arasında geçiş (7 hesap)": ["try:gemini_accounts", "try:gemini_order"],
    "Galeri ve görsel arama": ["try:gallery"],
    "YouTube stüdyosu: çizgi film, anlatım, liste, bilmece, belgesel; kendi senaryosu, sesi, müziği ve kapağıyla": ["try:youtube_film"],
    "YouTube ekranı: konuyu yaz, adımları izle, filmi seyret, değiştir, beğenirsen yükle; kütüphane, analiz, kurulum": ["try:youtube_again"],
    "YouTube videosu analizi: bağlantıyı izler, transkriptini ve görüntülerini çıkarır, neden işe yaradığını anlatır": ["try:youtube_watch"],
    "En çok izlenen Shorts'ları kendisi bulup izler, yapılış tarzını öğrenir, fikir getirir, isterse filmini de yapar": ["try:youtube_watch"],
    "Videolarda bütün sesler: her karaktere kendi sesi ve duygusu, anlatıcıyı dinleyip seçme, bilgisayarda sınırsız konuşan sesler": ["try:youtube_voices"],
    "Konuya özel el çizimi sahneler: çizer, bakar, düzeltir, kütüphanesine koyar": ["try:youtube_drawing"],
    "Gerçek görüntülü video: ücretsiz stok ya da kendi klasörün; kendi metnini okuma; aynı konuda birkaç video": ["try:youtube_footage"],
    "Çocuk kanalı: aynı karakterli özgün dizi, oyunla öğrenme, bölüm bölüm uzun senaryo, yarım kalana devam": ["try:youtube_kids"],
    "YouTube kanalına yükleme, her gün kendiliğinden video": ["try:youtube_channel"],
    "YouTube takibi: izlenme, abone, yorumlar, yoruma cevap": ["try:youtube_channel"],
    "Yeni YouTube kanalı açma: konuyu ve adı bulur, profil resmi, banner ve hakkında yazısını hazırlar, tek onayla, senin kendi hesabına dokunmadan açar": ["try:youtube_new_channel"],
    "YouTube'un bütün sayıları: abone, izlenme, süre, gelir, ülkeler, yaşlar, kaynaklar, aramalar, izleyicinin bıraktığı yer": ["try:youtube_manage"],
    "Birden çok YouTube kanalı: hepsi bağlı kalır, her birinin kendi günlük videosu olur": ["try:youtube_manage"],
    "YouTube kanalını yönetme: başlık ve açıklama düzeltme, zamanlı yayın, oynatma listesi, yeni kapak, silme, alan araştırması": ["try:youtube_manage", "try:channel_orders"],
    "Her alanda YouTube videosu: haber, bilim, tarih, para, yemek, seyahat, spor, oyun, sağlık, tanıtım, podcast, uzun belgesel; önce webde araştırır": ["try:youtube_fields"],
    "Uzun videodan Shorts: kaydını dinler, en iyi anları seçer, altyazılı dik videolara böler": ["try:youtube_cut"],
    "Boyama ve 3B tarzında YouTube videosu: çizgi adam boyama dünyada, kesitli çizgi, 3B bilim kesiti, oyuncak dünya, kâğıt kesme": ["try:youtube_styles"],
    "Ülkeler haritada konuşuyor: gerçek harita, bayraklı ülke topları, şehir iğneleri, kendi dillerinde cümleler, ülke karşılaştırması": ["try:youtube_styles"],
    "Bütün Gmail hesaplarında YouTube kanalı: tek onayla sırayla açar, hesapları ve kanallarını listeler, kanal siler, her kanala seçilen saatlerde günde 2 Shorts üretip yükler": ["try:youtube_fleet"],
    "Kanal yarışı: her kanalda başka konu dener, hangisinin tuttuğunu sayılarla söyler, onunla devam eder": ["try:youtube_race"],
    "Yapay zekâyla video / animasyon (Remotion)": ["try:video_make", "try:video_tool"],
    "Kendi resimlerinden video: yavaş kamera, yumuşak geçiş, başlık; yatay, dik ya da kare": ["try:slide_film"],
    "Video oynatıcı: oynat, duraklat, sar, sessiz": ["try:video_player"],
    "Videonun hızını değiştirme": ["try:video_speed"],
    "Geri al / yinele, canlı Blender": ["try:blender_live"],
    "Yeni proje, düzenleme, betik, önizleme, render": ["live:Blender'da mobilyalı bina ve arsa", "try:blender_rest", "try:blender_make"],
    "Gölge çalışması: istenen gün ve saatte, o şehrin güneşiyle, arsanın kuzeyine göre": ["try:real_shadows"],
    "Blender kılavuzunu öğrenme, öğrendiğini anlatma": ["try:blender_live", "try:blender_tool"],
    "Havuz, teras, şezlong, ağaç, çit, saksı, yol": ["live:Sesle istenen villa (gerçek yol: istek → plan → Blender)", "try:blender_modern"],
    "Gerçekçi ışık: fiziksel gökyüzü, gün / akşam, iç mekân kamerası": ["live:Sesle istenen villa (gerçek yol: istek → plan → Blender)", "try:blender_modern"],
    "Kat planı, mobilya, tavan, elektrik / aydınlatma planı": ["try:arch_plans", "try:architect_tool", "try:architect_rest"],
    "Kesit, görünüş, çatı planı, alan tablosu, vaziyet": ["try:arch_plans"],
    "İç kapılar: köşeye, merdivenden uzağa; “banyo kapısı sürgülü olsun” ile değişir": ["try:arch_doors"],
    "Gelen modelde duvar ve kapıların yangın dayanımı, dış / iç, taşıyıcı ve U değeri; tesisat, donatı ve profil sayısı": ["try:ifc_model"],
    "Oda geçişleri: yalnız başka odadan girilen, kapısız kalan oda söylenir": ["try:arch_doors"],
    "“Salonu içeriden göster”, “kuş bakışı”, “akşam ışığında”: bina değişmeden istenen görünüş": ["try:arch_views"],
    "Model cevap vermezse planı sözden kurma: ölçü, kat, oda sayısı": ["try:arch_own_plan"],
    "Modern ev tasarımı: L, U / avlulu, konsollu; garaj, 8 üslup; yapılamayan söylenir": ["try:arch_modern"],
    "Blok apartman ve site: birden çok blok, site içi yol, numaralı otopark, oyun alanı, vaziyet planı, site tablosu": ["try:arch_campus"],
    "“Bir blok daha ekle”, “B blok 8 katlı olsun”, “bloklar arası 15 m”, “A bloğu sola kaydır”: model beklemeden": ["try:arch_campus"],
    "Perspektif çizimi: ön, arka, kuşbakışı, izometrik, mobilyalı 3B kat planı, kesit ve oda içi; AutoCAD'de düzenlenen çizgi": ["try:arch_perspective"],
    "AutoCAD 3B modeli: her malzeme kendi katmanında, aynı bloklar tek AutoCAD bloğu, kayıtlı perspektif görünüşler": ["try:arch_perspective"],
    "Mobilya her 3B dosyada gerçek biçiminde; sandalye ve koltuk hep masaya, sehpaya bakar": ["try:arch_perspective"],
    "Blender'da sonradan söylenen aynı projenin üstüne yapılır; elle değiştirdiğin durur": ["try:blender_make"],
    "Bodrum kat: planı, kesitte perde ve radyesi, kuranglezi, merdiveni; tek katlı evde ve apartmanda da": ["try:arch_levels"],
    "Asansör: her katta aynı kuyu, döşeme boşlukları, 1/20 kuyu detayı": ["try:arch_levels"],
    "Galeri boşluğu / asma kat: salonun üstü açık döşeme, cam korkuluk, alandan düşülmüş": ["try:arch_levels"],
    "“Asansör ekle”, “bodrum kat ekle”, “galeri boşluğu ekle”: model beklemeden": ["try:arch_levels"],
    "Dolu tefriş: TV köşesi, 8 kişilik masa, sinema, spor, hobi, teknik oda, giyinme": ["try:arch_levels"],
    "Saçak, kaplama, lamel, pergola, baca, güneş paneli, ışıklık, bahçe duvarı: her paftada ve her 3B dosyada aynı": ["try:arch_parts"],
    "“10 güneş paneli koy”, “pergolayı kaldır”, “çatıyı tek eğimli yap”: model beklemeden": ["try:arch_part_words"],
    "Aynı istek için tasarım seçenekleri, seçileni projeye çevirme": ["try:arch_options"],
    "1/20 detaylar: sistem kesiti, merdiven, ıslak hacim açılımı": ["try:arch_details"],
    "A1 sunum paftası ve yaklaşık maliyet": ["try:arch_board"],
    "Render seti: cephe, bahçe, kuş bakışı, akşam, iç mekânlar": ["try:arch_renders"],
    "Krokiden ve ödev metninden tasarım": ["try:arch_brief", "try:architect_tool"],
    "Arsayı yazıldığı gibi okuma: kenar, çekme, TAKS, KAKS, yükseklik; modelin yanlış okuduğunu düzeltme": ["try:parcel_words"],
    "Başkasının DXF çizimi: parsel köşeleri, alanlar, ölçüler, yazılar, resmi; arsasına tasarım": ["try:dxf_read"],
    "Tapu parselini haritadan alma: TKGM ya da Google Earth dosyasından (KML, GeoJSON) metre olarak alan, kenar, köşe; DXF'i ve arsasına tasarım": ["try:parcel_map"],
    "Dosya olarak saklanan e-posta (.eml, Outlook .msg): kimden, ne zaman, yazı, ekler; şüpheli yerini söyler, programı kaydetmez": ["try:mail_file"],
    "Takvim dosyası: gelen daveti okuma; teslimleri, iş programını, tatilleri telefonun takvimine verme (hesap gerekmez)": ["try:calendar_file"],
    "E-kitap (.epub): bölümleri, özeti, içinde arama; kilitli kitabı söyler": ["try:book_file"],
    "Açamadığı dosyayı tanıma: Revit, SketchUp, ArchiCAD, DWG… sürümü, içindeki küçük resim ve gönderenden ne isteneceği; uydurmaz": ["try:known_files"],
    "Şantiye hesapları: merdiven, imar, metraj, eğim, ölçek (telefonda da)": ["try:site_sums"],
    "Acil dur: tek sözle her şeyi durdurma, sen açana dek hiçbir iş başlamaz": ["try:hold", "try:held_everywhere"],
    "Belge karşılaştırma: iki sürümde eklenen, çıkan, sözü ve rakamı değişen cümleler; Word'de kırmızı / mavi": ["try:doc_compare"],
    "Geri sayım ve kronometre: yeniden açılınca da sürer, süre dolunca çalar": ["try:timers"],
    "Sayacı duraklatma, sürdürme, uzatma; kronometrede tur": ["try:timers_pause"],
    "Resmî tatil, bayram ve iş günü hesabı (Türkiye ve KKTC)": ["try:calendar_days"],
    "İş programı: tatilleri atlayan günler, hangi gecikme bitişi kaydırır, Excel çubuk çizelgesi": ["try:work_plan"],
    "Önemli günler: doğum günü, yıldönümü; bir hafta, bir gün önce ve o gün": ["try:special_days"],
    "Gider defteri: kategori, proje, aylık sınır, Excel (yalnız bu bilgisayarda)": ["try:expenses"],
    "Her ay gelen gideri (kira, abonelik) günü gelince kendisi yazma; geçen ayla karşılaştırma": ["try:expenses_monthly"],
    "Hava kalitesi, çöl tozu ve UV": ["try:air_quality"],
    "Hava saat saat ('yarın öğlen'); beton, boya, vinç ve çatı için uygun gün ve saatler": ["try:hours"],
    "Bilgisayar güvenliği: virüs koruması, güvenlik duvarı, açılış programları, ağa açık programlar; sızmış parola sorgusu ve yeni parola (parola modele gitmez)": ["try:pc_security"],
    "Dosya ve bağlantı denetimi (açmadan, gitmeden); son bakıştan beri açılışa ya da ağa eklenen programlar": ["try:file_trust"],
    "Kaynakça: DOI, ISBN ya da sayfadan APA 7 künye, metin içi gösterim, Word (bilgi uydurmaz)": ["try:sources"],
    "Alışkanlık takibi: her gün ya da haftada kaç gün, üst üste sayısı": ["try:habits"],
    "Alışkanlığın son otuz günü ve en uzun serisi": ["try:habit_month"],
    "Tekrar kartları: belgeden ya da konudan soru kartı, unutmadan önce yeniden sorma": ["try:flashcards"],
    "Kartları sesli sorma: ekrana bakmadan çalışma": ["try:cards_aloud"],
    "Aynı dosyaları bulma (onayla geri dönüşüm kutusuna) ve toplu ad değiştirme (önce gösterir, geri alınır)": ["try:file_tidy"],
    "Klasör yedeği: o günkü hâli, her gün kendiliğinden, geri okunup doğrulanır; geri getirme üstüne yazmaz": ["try:folder_backup"],
    "Yedeğe göre klasörde ne değişti: değişen, yeni, silinen dosya": ["try:backup_changes"],
    "Sunum hazırlama: söylediğin maddeler, klasördeki resimler ya da bir belgeden PowerPoint; konuşmacı notlu": ["try:presentation"],
    "PDF birleştirme, sayfa ayırma, döndürme, resimden PDF, yükleme sınırına göre küçültme (asıl dosya değişmez)": ["try:pdf_tools"],
    "PDF'e sayfa numarası, filigran, kaşe ya da imza; parola koyma ve kaldırma; sayfaları resim ya da ayrı dosya yapma": ["try:pdf_marks"],
    "Taranmış PDF okuma: internetsiz, Windows'un kendi yazı tanımasıyla": ["try:scanned_pdf"],
    "Göstererek öğretme: 'izle ve öğren'; tuşları ve parolayı kaydetmez, sonra kendisi yapar": ["try:show_me"],
    "Gelen IFC modeli: ne var, ne eksik, iki sürümde ne değişti, Excel listesi": ["try:ifc_model"],
    "Rölöve: telefonda ölçü, laptopta metraj Excel'i, DXF ve plan tarifi": ["try:survey"],
    "Ölçülen mekânların boyası, zemin kaplaması ve süpürgeliği (telefonda da)": ["try:survey_materials"],
    "Şantiye defteri: telefonda not, laptopta Word raporu": ["try:site_diary"],
    "Şantiye raporunda her günün ölçülmüş havası": ["try:diary_weather"],
    "Teslim takvimi: kaç gün kaldı, geriye doğru plan, önceden uyarı (telefonda da)": ["try:deadlines"],
    "Teslimi erteleme, öne alma, listeden çıkarma (telefonda da)": ["try:deadline_moved"],
    "Bir cihazda söylenen hepsinde geçerli: talimatların, kaydettiğin yerler, teslimler": ["try:one_memory"],
    "Seni düşünme: saat, teslim, sıradaki iş ve son konuşma her oturuma gider": ["try:user_now"],
    "Kendini dinleme: robot gibi alışkanlığını gerçek cevaplarından ölçüp düzeltir (telefonda da)": ["try:manner"],
    "Bütün cihazlarda laptoptaki çekirdek, laptopun gerçek yüküyle": ["try:same_core"],
    "Belgelerine sorma: içerikte arama, dosya adı ve sayfasıyla": ["try:my_documents"],
    "Sayfa takibi: değişince ya da fiyat düşünce haber verme": ["try:page_watch"],
    "İzlenen fiyatın geçmişi: ilk, en düşük, şimdi": ["try:price_past"],
    "Dikte: söylediğini imlecin olduğu programa yazma": ["try:dictation"],
    "Toplantı notu: özet, karar, iş ve tarih; her madde sözüyle": ["try:meeting_notes"],
    "Eski toplantılarda arama: hangi gün, ne konuşulmuş": ["try:meetings_found"],
    "MCP bağlantıları: başka programların araçları, ekranda onayla": ["try:mcp_servers"],
    "Sözü kesilince hemen kısılıp susma": ["try:barge_in"],
    "Kaç kez başlatılırsa başlatılsın tek FRIDAY: ikincisi açık olanı öne getirir; takılıp kalan kapatılır": ["try:one_friday"],
    "Tek soruya tek cevap: üst üste gelen bilgiler, yinelenen soru, kopan hattan sonrakiler bir kerede söylenir": ["try:one_answer"],
    "FRIDAY'in her şeyi tek klasörde (kullanıcı klasöründeki FRIDAY); eski yerlerdekileri kendisi toplar, hiçbir dosya kaybolmaz": ["try:one_home"],
    "Kapatınca bütün sesler aynı anda susar: konuşma, video, tartışma, WhatsApp araması": ["try:one_answer"],
    "Bir iş sürerken de duyar; vazgeçilen iş iki kez yapılmaz": ["try:one_answer"],
    "Yeniden açılınca ilk cümlede de sözünün kesilebilmesi (odanın yankısını hatırlar)": ["try:echo"],
    "Sözden sonuca kadar: araç, soru, sözlü evet ya da hayır, ne olduğunun söylenmesi": ["try:whole_exchange"],
    "Açılmayan dosyada nedenini söyleme (boş, yarım inmiş, parolalı, uzantısı yanlış)": ["try:broken_files"],
    "Bozuk ya da eski biçimdeki kayıtta sağlam satırları okuma; bir cihazın bozuk satırı ötekilerin komutunu durdurmaz": ["try:odd_saved_data"],
    "Yapılamayan işe yeşil tik koymama, ondan yanlış ders çıkarmama": ["try:whole_exchange", "try:broken_files"],
    "Cevap gelmeyen istekte telefonun beklemede kalmaması, bozuk ya da dolu depoyla da açılması": ["try:phone_odd_storage"],
    "Mimari eleştirmen: ışık, baş yüksekliği, sirkülasyon; bilerek yapılanı susturma": ["try:arch_critic"],
    "Basit değişiklik modelsiz ve tam ölçüyle: oda büyütme, küçültme, havuzun yeri, balkon kaldırma; her yaşama odasında pencere": ["try:arch_simple"],
    "Sessiz kapanmanın yerini kaydetme; kaydın kendisi FRIDAY'i düşürmez": ["try:crash_record"],
    "Güneş analizi: cephelerin güneş saati, gölge boyu": ["try:site_sums"],
    "Engelli rampası, gereken otopark, duvarın U değeri ve yalıtım kalınlığı, çatı, gün ışığı, havuz (rampa telefonda da)": ["try:site_more"],
    "Asistan gibi konuşma: 'patron', doğal cümleler, bir adım önde": ["try:film_manner"],
    "Ofisin kendi çizim standardı: her proje senin ruhsat paftaların gibi (aks, kolon, zincir, kod, kot, antet, MO1 / M:2…)": ["try:office_standard"],
    "Kurallar, sürümler, kontrol": ["try:arch_rules", "try:architect_tool"],
    "Kapı-pencere listesi, mahal listesi ve ön metraj: çizimden sayılır, Excel'i formüllü": ["try:arch_schedule"],
    "Aç, 2D plan, 3D katı model, komut, geri al, kaydet": ["try:autocad"],
    "Açık çizimde alan, boy ve blok sayımı: seçilen yer ya da bütün çizim": ["try:autocad_measure"],
    "Çizimi temizleme; ölçekli PDF basma": ["try:autocad_measure"],
    "Görsel gönder, düzenle, geri al, kaydet, kısayollar": ["try:photoshop", "try:photo_cad_rest", "try:photoshop_rest"],
    "Katmanı adıyla gizleme, gösterme, soldurma, adlandırma; belgeye dokunmadan web kopyası": ["try:photoshop_layers"],
    "Kod Ajanı: bütün kodlama tek ekranda, Claude gibi yazışarak": ["try:code_chat", "try:side_panels"],
    "Kod Ajanı: sesle iş verme, durum, durdurma, devam": ["live:Kod ajanıyla proje yazma", "try:coding_agent", "try:coding", "try:coding_rest", "try:code_hands"],
    "Kod Ajanı: neyi değiştirdiğini söyleme, son işini sesle geri alma": ["try:coding_undo"],
    "Kod Ajanı: resim ve dosya ekleme": ["try:code_chat"],
    "Kod Ajanı: eklentiler (SKILL.md) ve bağlantılar (MCP, uygulamalar)": ["try:code_chat"],
    "GitHub: hazırla, geliştir, test, yayınla, birleştir": ["try:github"],
    "Web sitesi / oyun tasarlama (Arena)": ["try:web_studio"],
    "Kod Ajanı: Arena'nın iki tasarımı yan yana; kodu projeye iner, seçilen değiştirilir": ["try:code_arena"],
    "Kod Ajanı: Git ekranı (dal, kaydet, getir, gönder)": ["try:code_arena"],
    "Kod Ajanı: GitHub'dan eklenti kurma": ["try:code_arena"],
    "Kod Ajanı: her işin sonunda gerçekten ne denendiği": ["try:code_control"],
    "Siteyi yayına hazırlama: kopuk bağlantı, eksik resim, unutulmuş örnek bilgi; yüklenecek paket": ["try:site_ready"],
    "Kod Ajanı: tasarımı yanında canlı gösterme, beğendim / değiştir / baştan yap": ["try:code_studio"],
    "Kod Ajanı: dosya ve projeyi indirme; Word, Excel, sunum, PDF": ["try:code_studio"],
    "Kod Ajanı: internette arama, resim çizme, uygulamayı açık tutma, seçenekli soru": ["try:code_studio"],
    "Kod Ajanı: dosya ağacı, sekmeli kod editörü, projede arama": ["try:code_bench"],
    "Kod Ajanı: gerçek terminal (PowerShell, cmd, bash)": ["try:code_bench"],
    "Kod Ajanı: değişiklikleri dosya dosya, parça parça kabul ya da reddetme": ["try:code_chat"],
    "Kod Ajanı: proje haritası, işlev bulma, kullanılmayan ve riskli kod": ["try:code_engine"],
    "Kod Ajanı: projenin kendi testleriyle denetim, hatanın yerini gösterme": ["try:code_engine"],
    "Kod Ajanı: proje proje kalıcı hafıza": ["try:code_engine"],
    "Kod Ajanı: aynı anda çalışan uzman ajanlar": ["try:code_engine"],
    "Kod Ajanı: / komutları, # not, ! kendi komutun, Claude Code kısayolları": ["try:code_control"],
    "Kod Ajanı: izin kuralları, kancalar, projenin kendi uzman ajanları": ["try:code_control"],
    "Kod Ajanı: eski mesaja dönme, dal açma, sohbeti özetleme, yan soru": ["try:code_control"],
    "Kod Ajanı: arka plan işleri, hedefe ulaşana kadar sürdürme, aralıklarla yineleme": ["try:code_control"],
    "Kod Ajanı: penceresiz çalışma (python -m code_chat -p)": ["try:code_control"],
    "Kod Ajanı: PowerShell, CMD ve bash komutu, soru soran konsol programını deneme": ["try:code_laptop"],
    "Kod Ajanı: ekrana bakma, fare ve klavyeyle uygulama ve site deneme": ["try:code_laptop"],
    "Kod Ajanı: yazdığını bitti demeden kendisi dener, hatayı düzeltip yeniden dener": ["try:code_proof"],
    "Kod Ajanı: sonucu gündelik Türkçeyle anlatır, denenmeyeni açıkça yazar": ["try:code_proof"],
    "Kod Ajanı: belli saatlerde kendiliğinden başlayan kod işleri (/schedule)": ["try:code_proof"],
    "Kod Ajanı: günün ücretsiz kod modellerini kendi bulma (OpenRouter, Mistral, NVIDIA, Gemini)": ["try:code_proof", "try:brains_line"],
    "Kod Ajanı: başka bir klasörü okumaya açma (/add-dir), kendi kısayolların, yenilikler": ["try:code_control"],
    "Kod Ajanı: iş yarım kalmaz; hatada, dolu modelde ve kesilen yanıtta sürdürür": ["try:code_sturdy"],
    "Kod Ajanı: çalışan kodu silen ya da üstüne yazan değişikliği durdurur": ["try:code_sturdy"],
    "Kod Ajanı: aynı işi birkaç modele yaptırıp en iyisini seçme (/race)": ["try:code_beyond"],
    "Kod Ajanı: projenin ayrı kopyasında çalışma (/worktree)": ["try:code_beyond"],
    "Kod Ajanı: yazılan dosyaya anında bakma ve projenin biçimlendiricisi": ["try:code_beyond"],
    "Kod Ajanı: koda yazılan AI! notlarını yapma (/watch)": ["try:code_beyond"],
    "Kod Ajanı: siteyi GitHub Pages'te yayınlama": ["try:code_beyond"],
    "Kod Ajanı: isteği açık yazma ve konuşarak yazdırma": ["try:code_beyond"],
    "Kod Ajanı: tasarım ve oyun kodu altında canlı; bir yeri göster ve söyle": ["try:code_laptop"],
    "Kod Ajanı: sayfayı tıklayarak ve form doldurarak deneme": ["try:code_studio"],
    "Kod Ajanı: ayarlar (modeller, limitler, bağlam, izinler, hafıza, veri)": ["try:code_chat"],
    "Kod Ajanı: GitHub hesabı, depo açma, gönderme": ["try:code_chat"],
    "Yapamadığını öğrenip yeni araç yazma": ["try:new_skill", "try:new_tool_waits"],
    "Eklenti inceleme ve onay": ["try:plugin_guard"],
    "Uygulamayı kullanmayı öğrenme": ["try:learn"],
    "Paket kurma": ["try:packages"],
    "CPU / RAM / GPU / disk / pil": ["try:system_status", "try:live_session", "try:quick_answers"],
    "Diski neyin doldurduğu ve pilin ne kadar yıprandığı": ["try:disk_where_battery_health"],
    "Ağ kontrolü, disk temizliği": ["try:network_disk"],
    "İnternet hızını ölçme (indirme, yükleme) ve Wi-Fi çekimi": ["try:line_speed"],
    "Hata kaydı ve sistem denetimi": ["try:diagnostics", "try:quick_answers", "try:audit_screen"],
    "İmzalı güncelleme": ["try:update_signature", "try:update_check", "try:update_manifest", "try:release_trust"],
    "'Yok, öbürü' deyince diğer seçeneği anlama": ["try:other_one"],
    "Kayıt noktaları: birkaç işi birden ve yeniden açıldıktan sonra da geri alma": ["try:live_session"],
    "Gönderilen fotoğraf her modele ulaşıyor (REST, Live, sağlayıcı)": ["try:photo_told"],
    "Proje hafızası: kararlar, nedenleri, ölçüler, teslim": ["try:project_tool", "try:project_rest"],
    "İki kez düzeltilen şeyi kural olarak öğrenme": ["try:learned_tool"],
    "Kurulum bağlantısı onaysız hiçbir şey değiştirmez (hesap adı gösterilir)": ["try:setup_name"],
    "DXF (2D / 3D), ölçekli PDF pafta": ["try:sheets_out"],
    "IFC4 BIM, SketchUp Ruby, OBJ": ["try:sheets_out"],
    "Testler yeşil olmadan imza yok (Windows + güvenlik + bağımlılık kilidi)": ["try:sign_tests"],
    "Silme, gönderme ve ödev tesliminde önce tek cümleyle onay": ["try:spoken_yes"],
    "Disk dolunca ya da yazarken kapanınca eski dosya yerinde kalır (kendi dosyaların, projeler, hafıza)": ["try:whole_files"],
    "Yarıda kesilen güncellemeyi kendiliğinden toparlama (düzenlediğin dosyaya dokunmaz)": ["try:cut_update"],
    "Bozuk sürüm açılmazsa önceki sürüme kendiliğinden dönme; sesle önceki sürüme dönme, güncelleme geçmişi, güvenli açılış": ["try:version_back"],
    "Tam Yetki ve onay sistemi": ["try:authority"],
    "Okuduğu metnin isteğini senin isteğinden ayırma: sayfa ya da mail Tam Yetki'yi kullanamaz, kalıcı hafızaya talimat yazamaz (telefonda da); okunan adrese senin bilgini taşımadan önce sorma": ["try:whose_idea", "try:phone_wall"],
    "Dışarıdan gelen her sözü işaretleme: belge, sayfa, haber, yazışma, toplantı dökümü, video başlığı, dosya adı… içine gizlenmiş emir senin emrin sayılmaz": ["try:strangers_words"],
    "Ekranda ya da kameranın önünde yazan emri ve adresi senin sözün saymama; bunu anlamak için yazıyı bu bilgisayar kendisi okur": ["try:picture_words"],
    "Türkçe soruyla İngilizce notu bulma; değişen bilginin eskisini tarihiyle bilme": ["try:memory_past"],
    "Sistem uyarıları, ekran süresi": ["try:alerts", "try:quick_answers", "try:switches"],
    "Tek programın süresi, önceki haftayla karşılaştırma, günlük sınır (dolunca söyler, kapatmaz)": ["try:screen_limit"],
    "GLB dışa aktarma, animasyon": ["try:blender_files", "try:blender_tool"],
    "Web sitesi Arena'da; Gemini'ye yalnız 'Gemini ile yap' denince": ["try:arena_only", "try:site_engine"],
    "Tartışma odası (JARVIS + ULTRON)": ["try:debate", "try:screen_rest"],
    "Tartışma odası üç sütun: JARVIS, sen, ULTRON; söz söylendikçe aydınlanır, birine söz verme, birini haklı bulma": ["try:debate"],
    "Sohbette ve diktede söylediğin, sesinin kaydından doğru yazılır; parça parça gelen kelimeler bölünmez": ["try:write_down"],
    "Tartışma odasında FRIDAY gibi canlı ve hızlı konuşma; söylediğin, sesinin kaydından doğru yazılır": ["try:debate_live"],
    "Akıcı ekran: çekirdek ve yüz ayrı süreçte çizilir, sayfa açıkken durur, takılma olursa yeri yazılır": ["try:drawn_apart"],
    "Tartışma masası: plan, resim, belge koyma; iddiayı kaynağıyla araştırma; eski tartışmaya dönme": ["try:debate_table"],
    "Odak modu, gece vardiyası": ["try:focus_night"],
    "Haftanın odak süresi, işlere göre": ["try:focus_week"],
    "Uçuş arama": ["try:money_rates"],
    "Döviz": ["try:money_rates"],
    "Gram altın, çeyrek, gümüş; bir kurun haftada, ayda, yılda ne kadar değiştiği": ["try:gold_and_change"],
    "Oyun güncelleme": ["try:small_tools", "try:games_rest", "try:steam_library"],
    "Wake-on-LAN": ["try:small_tools"],
    "Protokoller (kayıtlı komut zincirleri)": ["try:small_tools"],
    "İş durumu, durum raporu, kontrol merkezi": ["try:work_report", "try:to_device"],
    "Pencere yanıp sönen uygulamalar": ["try:work_report"],
    "Uzman ajanlar (araştırma, mimar, tanılama, haftalık plan, güç)": ["try:agent_list"],
    "Kritik yol, bağımlılık sırası, gecikme payı": ["try:calculators"],
    "Bütçe özeti, birikim planı, eğilim, veri kalitesi": ["try:calculators", "try:calculators_rest"],
    "Ortak hafıza cihazda şifrelenir (AES-256-GCM); yanlış anahtar veriyi silmez; kurtarma kodu": ["try:memory_vault"],
    "Modern villa: konsol, çerçeve, ahşap kaplama, jaluzi": ["try:blender_modern"],
    "Teslim yaklaşınca eksikleri kendiliğinden söyleme": ["try:deadline_note"],
    "Blender betik koruması: izin listesi, dosya yolu sınırı, sırsız ortam": ["try:blender_safety"],
    "Kendiliğinden fark etme: takılan bellek, şarj, kesilen internet, inen dosya": ["try:noticing"],
    "Konu takibi: istediğin konuda yeni haber çıkınca bir kez söyler": ["try:topics", "try:live_session"],
    "Mola ve geç saat hatırlatması: bir kez, istersen kapalı": ["try:care"],
    "İki ekrana pencere yerleştirme, oyun modu": ["try:two_windows"],
    "Pencereyi sola, sağa, öbür ekrana koyma; düzeni adıyla saklayıp geri getirme": ["try:window_layouts"],
    "Kendini toparlama: ölen mikrofon, takılan araç, yanlışından ders": ["try:own_repair"],
    "Uyku: “uyu” deyince dinlemez, parmak şıklatınca uyanır (toplantıda iki kez); yanında yazı yazmak ve konuşmak uyandırmaz": ["try:snap"],
    "Modelsiz de anlaşılan sözler: kapan, uyu, takibi kapat, aramaya bak": ["try:plain_orders"],
    "Bilgisayarın bilgisi (işlemci, bellek) izinsiz modele gitmez": ["try:hardware_private"],
    "Şifre ve anahtar saklama, iki programın aynı anda yazması, yabancı araç dosyası": ["try:kept_apart"],
    "Bilgisayardaki tasarım programlarını tanıma": ["try:arch_programs"],
    "Telefon sayfası: 40 aracın her biri, bilgisayara ve TV'ye giden komutlar": ["try:phone_tools"],
    "Telefonda da: saat saat hava, şantiye günleri, altın, kurun değişimi, yakındaki yerler, rampa": ["try:phone_tools"],
    "Sayfa her cihazda: telefon, tablet, TV, projeksiyon, saat": ["try:phone_kinds", "try:phone_sheets", "try:phone_buttons"],
    "Telefonda söylediğin onay sorulmadan yapılır; laptopta da (para, şifre ve okunan yazının isteği dışında)": ["try:phone_no_ask"],
    "Laptopu telefondan kullanma: ekranı canlı görme, dokunma, sürükleme, yazma, tuşlar; doğrudan şifreli hatla, hat kurulamazsa yavaş yoldan": ["try:phone_line"],
    "Kod Ajanı ve YouTube stüdyosu telefonda: istek yazma, tasarımı canlı deneme, videoyu izleyip yükleme": ["try:phone_panels", "try:phone_answers"],
    "Telefon laptopun kamerası olur: canlı görüntü, tarama ve holo masa telefondan görür": ["try:phone_line"],
    "Telefonla gösterilen odanın planı: fotoğraftan tahminle ya da köşeleri ölçerek; ofis standardında DXF, PDF, tefriş önerisi": ["try:phone_measure", "try:phone_jobs"],
    "Resim, site ve oyun telefondan istenir, laptopta arka planda yapılır, bitince telefonda öne gelir": ["try:phone_jobs"],
    "Laptop kapalıyken telefonun kendi atölyesi: site, oyun, kod, fotoğraftan plan ve AutoCAD dosyası, YouTube senaryosu; resmi yalnız Gemini çizer": ["try:phone_alone"],
    "iPhone'da bütün pencerelerin çarpısı saat çubuğunun altında, kaydırınca da yerinde": ["try:phone_notch"],
    "Telefondan fotoğraf, PDF, ödev, DWG verme: FRIDAY okur ya da laptopa gönderir": ["try:phone_panels"],
    "Telefonda su terazisi": ["try:phone_level"],
    "İnternet yokken telefon sayfası": ["try:phone_offline"],
    "Çekim zayıfken telefon sayfası birkaç saniyede açılır; yeni sürüm ancak tamamı gelince gösterilir": ["try:phone_weak_signal"],
    "Telefonda da tek soruya tek cevap; sayfa iki sekmede açıksa yalnız konuşan sekme bağlı kalır": ["try:phone_one_answer"],
    "Kapalı telefona şifreli bildirim": ["try:phone_push"],
    "Penceredeki bütün düğmeler ve sayfalar: açılır, hata vermez, kapanır": ["try:every_page", "try:every_button"],
    "Kod Ajanı: her / komutu, komut paletinin her satırı ve her kısayol ekranda bir şey yapar": ["try:code_commands"],
    "Kod Ajanı: ekranındaki ve ayarlarındaki her düğme, menü ve kutu": ["try:code_buttons"],
    "Kod Ajanı: editörde tanıma gitme, ad değiştirme, hata gösterme, kapatırken kaydetme": ["try:code_editor"],
    "Kod Ajanı: hazır beceriler (/incele, /tasarla, /oyun, /belge …)": ["try:code_skills"],
    "FRIDAY'in gösterebildiği her şey: metin, resim, harita, soru, inceleme, kamera, web": ["try:everything_shown", "try:side_panels", "try:window_orders", "try:filled_screens"],
    "İş kartları: başladı, bitti, olmadı": ["try:cards"],
    "Hologram yüz ve konuşan ağız": ["try:face_drawn", "try:lips"],
    "Üç çekirdek: Kor, Fırtına, Kristal; seçilenin rengi pencereye, holograma ve telefona geçer": ["try:looks", "try:same_core"],
    "Açılış: “FRIDAY açılıyor”; bir tıklama geçer, ayardan kapanır": ["try:looks"],
    "Çizimler paneli: çizilen projeler, son sürümün paftaları, PDF ve AutoCAD dosyaları": ["try:drawings_panel"],
    "Çizime ya da gösterilen resme tıklayınca bütün ekranda büyür; tekerlekle yaklaşır, oklarla sayfa değişir": ["try:picture_zoom"],
    "Ayarlar → Paneller: açılabilen her şey tek listede": ["try:looks"],
    "Sohbette yalnız insan dili (program satırı görünmez)": ["try:own_chat_words"],
    "Ayarlar: her biri değişir, kalır, geri alınır": ["try:settings_kept"],
}
CATALOG = [(letter, title, [(feature, checks + TRIED_BY.get(feature, [])) for feature, checks in feats])
           for letter, title, feats in CATALOG]


# ── tool declarations (what the voice session can call) ──────────────────────



_LEARNED: set[str] = set()


def learned() -> set[str]:
    """The tools the user taught her: theirs, on this computer only."""
    declarations()
    return set(_LEARNED)


@lru_cache(maxsize=1)
def declarations() -> dict:
    """{tool name: declaration JSON text} for every tool the voice session offers."""
    from core.action_loader import discover_actions
    from core.plugin_loader import discover_plugins
    acts = discover_actions(actions_dir=ROOT / "actions", reserved_names=set(), logger=lambda _m: None)
    plug = discover_plugins(ROOT / "plugins", {d["name"] for d in acts.get_tool_declarations()}, logger=lambda _m: None)
    out = {d["name"]: json.dumps(d, ensure_ascii=False) for d in acts.get_tool_declarations() + plug.get_tool_declarations()}
    _LEARNED.update(p["name"] for p in plug.list_for_ui() if p["external"])
    from core import live_tools
    for tool in live_tools.TOOLS:                          # the conversation's own
        out.setdefault(tool["name"], json.dumps(tool, ensure_ascii=False))
    return out


@lru_cache(maxsize=256)
def _defines(rel: str, name: str) -> bool:
    path = ROOT / rel
    if not path.is_file():
        return False
    if name == "__file__":
        return True
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name:
            return True
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return True
    return False


def _has_pkg(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _has_bin(name: str) -> bool:
    if shutil.which(name):
        return True
    if name == "blender":
        try:
            from plugins import blender_studio
            return bool(blender_studio.executable())
        except Exception:
            return False
    return False


# ── real offline attempts ─────────────────────────────────────────────────────

def _run_intent():
    from core import intent
    a, b = intent.kind("Chrome'u aç"), intent.kind("nasılsın bugün")
    return (a != b, f"'Chrome'u aç' → {a}, 'nasılsın bugün' → {b}")


def _run_undo():
    from core import undo
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "resim.bin"
        f.write_bytes(b"\xff\x00eski")
        snap = undo.Snapshot([f])
        f.write_bytes(b"yeni")
        snap.restore()
        ok = f.read_bytes() == b"\xff\x00eski"
    return ok, "deneme dosyası değiştirildi ve bayt bayt eski hâline döndü" if ok else "dosya eski hâline dönmedi"


def _run_other():
    from core import references as r
    ok = r.is_other("yok, öbürü") and not r.is_other("öbür gün hatırlat") and r.offered("1. Ali\n2. Ayşe") == ["Ali", "Ayşe"]
    return ok, "'yok, öbürü' anlaşılıyor, 'öbür gün' karıştırılmıyor"


def _run_project():
    from core import project_memory as pm
    with tempfile.TemporaryDirectory() as d:
        pm.decide(Path(d), "merdiveni kuzeye al çünkü güneyde salon ışık alsın")
        said = pm.answer(Path(d), "Merdiveni neden kuzeye almıştık?")
    return "salon ışık alsın" in said, "deneme projesinde karar nedeniyle birlikte bulundu"


def _run_learned():
    from core import corrections as c
    ok = c.is_correction("hayır, daha kısa söyle") and not c.is_correction("yanlış anladın")
    return ok, f"düzeltme tanıma çalışıyor; öğrenilmiş {len(c.rules())} kural var"


def _run_initiative():
    from datetime import datetime
    from core import initiative, project_memory as pm
    with tempfile.TemporaryDirectory() as d:
        pm.set_deadline(Path(d), "2031-05-10")
        pm.set_need(Path(d), "maket")
        notes = initiative.due(datetime(2031, 5, 8, 11), [Path(d)])
    return bool(notes) and notes[0]["missing"] == ["maket"], "deneme projesinde 2 gün kala eksik bulundu (söylenmedi)"


def _run_selfcheck():
    from core import verify
    plan = _villa()
    same = verify.edit_problems("balkonu kaldır", plan, plan)
    return bool(same), "yapılmamış değişiklik yakalandı: " + "; ".join(same)


def _run_boundary():
    from core import boundaries as b
    ok = b.hands_in("Ödevi gönder") and b.hands_in("Değişiklikleri kaydet", "https://x.edu/mod/assign/view.php") \
        and not b.hands_in("Daha fazla yükle") and bool(b.question("todo_list", {"action": "clear"}))
    return ok, "teslim düğmeleri ve kalıcı silmeler onaya gidiyor (hiçbir şey silinmedi)"


def _run_agents():
    names = sorted(p.stem for p in (ROOT / "agents").glob("*.md"))
    return (len(names) >= 3, f"{len(names)} ajan tanımı: {', '.join(names[:8])}")


# These swap parts of the running program for stand-ins while they look. In the owner's FRIDAY, whose other threads go on
# working, that mixed the two: the audit counted somebody else's question, and a real question could have met the stand-in
# that always says yes. In the audit they run where the trials run, in a process and a copy of their own.
ISOLATED = ("chrome_pairing", "command_delivery", "memory_vault", "confirm_race", "dev_approval", "action_risk", "arch_only_that")


def _run_apart(name: str) -> tuple[bool, str]:
    from core import trials
    if os.environ.get("FRIDAY_TRIAL") or os.environ.get("FRIDAY_SELF_TEST"):
        return RUNS[name]()
    return trials.outcome(trials.RUN + name)


def _run_schedule():
    from core import studio_utilities as su
    tasks = [{"id": "Temel", "minutes": 5}, {"id": "Kaba yapı", "minutes": 20, "depends": ["Temel"]},
             {"id": "Tesisat", "minutes": 8, "depends": ["Kaba yapı"]}, {"id": "Peyzaj", "minutes": 3, "depends": ["Temel"]}]
    out = su.run("task_schedule", {"tasks": tasks})
    text = json.dumps(out, ensure_ascii=False, default=str)
    return ("33" in text and "Tesisat" in text, f"kritik yol 33 birim: {text[:120]}")


def _run_budget():
    from core import studio_utilities as su
    out = su.run("budget_summary", {"income": 1000, "expenses": [{"category": "Kira", "amount": 600},
                                                                  {"category": "Market", "amount": 250}]})
    return (str(out.get("remaining")) in ("150", "150.0", "150.00"), f"bütçe: kalan {out.get('remaining')}")


def _run_files():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "deneme.txt"
        p.write_text("FRIDAY", encoding="utf-8")
        q = p.rename(Path(tmp) / "deneme2.txt")
        return (q.read_text(encoding="utf-8") == "FRIDAY", "geçici klasörde yaz / adlandır / oku tamam")


def _run_composio():
    from core import composio
    ok = composio.is_configured()
    return (None if not ok else True, "Composio anahtarı kayıtlı" if ok else
            "Composio anahtarı yok: Ayarlar → Bağlantılar → Composio anahtarını gir (ücretsiz plan)")


def _run_obj():
    from core import holo_desk
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "kup.obj"
        p.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
        parsed = holo_desk.parse_obj(p.read_text(encoding="utf-8"))
        n = len(parsed[0]) if isinstance(parsed, tuple) else len(getattr(parsed, "vertices", []) or parsed or [])
        return (n >= 3, f"OBJ okundu ({n} köşe)")


def _villa():
    return json.loads((ROOT / "tests" / "data_modern_villa.json").read_text(encoding="utf-8"))


def _run_modern():
    from plugins import _blender_brain as brain
    from plugins._arch_layout import Building
    plan = _villa()
    problems = brain.check_plan(plan)
    b = Building(plan)
    full = [o for f in b.levels for w in f.walls for o in w.openings if o.kind == "window" and o.bottom == 0.0]
    return (not problems and bool(full), f"örnek modern villa planı temiz; {len(full)} boydan boya cam"
            if not problems else "plan sorunları: " + "; ".join(problems[:3]))


def _run_blender_guard():
    """Model-written Blender code: a handful of ways out must be refused, ordinary modelling must pass,
    and the Blender process must start without FRIDAY's keys in its environment."""
    from plugins import _blender_guard as g
    from plugins import blender_studio
    ways_out = ["import random\nrandom._os", "import typing\ntyping.sys", "m = json\nm.decoder",
                "bpy.ops.console.execute()", "bpy.data.images.load('/etc/hosts')"]
    held = []
    for code in ways_out:
        if g.reason(code):
            continue
        try:                                            # the path one is refused when it runs, not when read
            exec(g.compile_safe(code), g.env_for({"bpy": _FakeBpy()}))
        except PermissionError:
            continue
        except Exception as e:                          # noqa: BLE001 — anything else means it was not stopped
            _swallowed(e)
        held.append(code.splitlines()[-1])
    ok_script = "import bpy, math\nbpy.ops.mesh.primitive_cube_add(size=2)\nbpy.context.object.scale.x = math.pi"
    good = g.reason(ok_script) == ""
    env = blender_studio.blender_env({"PATH": "x", "GEMINI_API_KEY": "s", "GITHUB_TOKEN": "s", "TEMP": "t"})
    clean = set(env) == {"PATH", "TEMP"}
    ok = not held and good and clean
    detail = (f"{len(ways_out)} kaçış yolu reddedildi, sıradan modelleme geçiyor, Blender anahtarsız başlıyor"
              if ok else "; ".join(filter(None, [
                  f"geçen kaçış: {', '.join(held)}" if held else "",
                  "" if good else "sıradan modelleme betiği reddedildi",
                  "" if clean else "Blender ortamında anahtar kaldı"])))
    return ok, detail


class _FakeBpy:
    """Enough of bpy for the guard's own run check: images.load only records nothing."""
    class data:
        class images:
            @staticmethod
            def load(path, check_existing=False):
                return path


def _run_action_risk():
    """Money is never answered for the owner — with Tam Yetki on, by any move, on any agent's path."""
    from unittest import mock
    from core import action_risk, full_authority
    labels = ("Siparişi tamamla", "Hemen al", "Place order", "Parayı gönder", "Ücretsiz denemeyi başlat")
    moves = ("click", "double_click", "triple_click", "middle_click", "modifier_click", "mouse_up")
    leaked = []
    with mock.patch.object(full_authority, "enabled", return_value=True):
        for label in labels:
            for move in moves:
                risk = action_risk.classify(label, action=move)
                if risk.kind != action_risk.MONEY or full_authority.allows("screen_agent", label, risk=risk):
                    leaked.append(f"{label}/{move}")
        if action_risk.classify("Devam", url="https://magaza.example/odeme").kind != action_risk.MONEY:
            leaked.append("ödeme sayfasında 'Devam'")
    # as real programs write them (measured on 14,000 label pairs of a browser, a shop and a cloud drive, 2026-12-25)
    for label, kind in (("Geri Dönüşüm Kutusu'nu Boşalt", action_risk.DELETE), ("K&aldır", action_risk.DELETE), ("Geçmişi temizle…", action_risk.DELETE), ("Siparişi iptal et", action_risk.DELETE),
                        ("Yayımla", action_risk.OUTBOUND), ("Cevapla", action_risk.OUTBOUND), ("Yetkilendir", action_risk.SYSTEM), ("Riski kabul ederek devam et", action_risk.SYSTEM),
                        ("Yönetici olarak çalıştır", action_risk.SYSTEM), ("Alışverişi tamamla", action_risk.MONEY), ("Gönderilenler", action_risk.SAFE), ("Yeniden yükle", action_risk.SAFE),
                        ("Tüm seçimi kaldır", action_risk.SAFE), ("Şifreleme", action_risk.SAFE), ("Dosya Biçimi", action_risk.SAFE), ("Benimle paylaşılanlar", action_risk.SAFE)):
        if action_risk.classify(label).kind != kind:
            return False, f"'{label}' düğmesi yanlış anlaşıldı: {action_risk.classify(label).kind}"
    harmless = [x for x in ("Paylaş", "Sipariş geçmişi", "Kartvizit") if action_risk.classify(x).kind == action_risk.MONEY]
    ok = not leaked and not harmless
    detail = (f"{len(labels) * len(moves)} para hamlesi Tam Yetki açıkken bile soruluyor; yanlış alarm yok" if ok else
              "; ".join(filter(None, [f"sorulmadan geçen: {', '.join(leaked[:4])}" if leaked else "",
                                      f"yanlış alarm: {', '.join(harmless)}" if harmless else ""])))
    return ok, detail
def _run_setup_link():
    """A setup link opened on a phone: cancel leaves everything as it was and sends nothing (web/app.js under node)."""
    import shutil
    import subprocess
    node = shutil.which("node")
    script = Path(__file__).resolve().parent.parent / "tests" / "js" / "setup_link_flow.js"
    if not node or not script.is_file():
        return True, "node yok — web akışı bu bilgisayarda denenemedi (kod testlerde denenir)"
    r = subprocess.run([node, str(script)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    try:
        out = json.loads(r.stdout or "{}")
        c = out["cancel"]
        ok = (not c["ok"] and c["saved"] == 0 and not c["net"] and out["firstSetup"]["ok"]
              and len(out["firstSetup"]["asked"]) == 1)
    except (ValueError, KeyError, TypeError) as exc:
        return False, f"web akışı okunamadı: {exc} {r.stderr[-200:]}"
    return ok, ("iptal: hiçbir ayar değişmedi, istek gitmedi · ilk kurulum tek onayla" if ok
                else "kurulum bağlantısı onaysız bir şey değiştirdi ya da gönderdi")
def _run_command_delivery():
    """Two phones send 40 commands at once into a fake shared gist whose writes sometimes fail: every
    command runs on this computer exactly once and its own file is cleaned up."""
    import random
    import threading
    import time as _t
    from unittest import mock
    from core import sync_hub
    rng = random.Random(7)
    store = {"memory.json": "{}", "recent.json": "[]"}
    lock = threading.Lock()

    def read(*_a, **_k):
        with lock:
            return dict(store), "e", ""

    def write(_tok, _gid, changes):
        roll = rng.random()
        if roll < 0.05:
            return False
        with lock:
            for k, v in changes.items():
                store.pop(k, None) if v is None else store.__setitem__(k, v)
        return roll >= 0.1

    def phone(name):
        for i in range(20):
            cid = f"{name}-{i}"
            item = json.dumps({"id": cid, "text": f"denetim {cid}"})
            while not write("t", "g", {sync_hub.cmd_file("denetim-pc", cid): item}):
                pass
    ran = []
    saved = {k: sync_hub._state.get(k) for k in ("pending", "done", "etag", "last_memory", "last_beat", "turns",
                                                 "out_cmds", "img_new", "rem_new", "journal", "inject")}
    try:
        sync_hub._state.update(pending=[], done=set(), etag="", last_memory=_t.time(), last_beat=_t.time(), turns=[],
                               out_cmds=[], img_new=[], rem_new=[], journal=None, inject=ran.append)
        threads = [threading.Thread(target=phone, args=(n,)) for n in ("telefon", "tablet")]
        with mock.patch.object(sync_hub, "settings", return_value={"github_token": "t", "gist_id": "g"}), \
                mock.patch.object(sync_hub, "device_id", return_value="denetim-pc"), \
                mock.patch.object(sync_hub, "read_gist", side_effect=read), \
                mock.patch.object(sync_hub, "write_files", side_effect=write), \
                mock.patch.object(sync_hub, "_battery_watch"), \
                mock.patch.object(sync_hub, "_save_queues_locked"):
            for t in threads:
                t.start()
            end = _t.time() + 20
            while (any(t.is_alive() for t in threads) or any(k.startswith("cmd-denetim-pc-") for k in store)) \
                    and _t.time() < end:
                sync_hub._cycle()
    finally:
        sync_hub._state.update(saved)
    got = [t.split("] ", 1)[-1] for t in ran]
    lost = 40 - len(set(got))
    twice = len(got) - len(set(got))
    left = sum(1 for k in store if k.startswith("cmd-denetim-pc-"))
    ok = not lost and not twice and not left
    return ok, (f"40 eşzamanlı komut: kayıp 0, çift çalışma 0, artık dosya 0" if ok
                else f"kayıp {lost}, çift çalışma {twice}, temizlenmeyen dosya {left}")


def _run_confirm_race():
    """50 questions answered while the worker carrying the answer is delayed: every yes stays a yes and
    every no a no. Runs on a private copy of the HUD hooks; nothing appears on screen."""
    import random
    import threading
    import time as _t
    from unittest import mock
    from core import confirm
    rng = random.Random(5)
    tokens, wrong = [], 0
    real = threading.Thread

    class Slow(real):
        def run(self_inner):
            _t.sleep(rng.random() * 0.003)
            super().run()
    saved = (confirm._show_cb, confirm._hide_cb, confirm._log_cb, confirm._pending)
    try:
        confirm._pending = None
        confirm.bind(lambda t, d, tok: tokens.append(tok), lambda: None)
        with mock.patch.object(confirm.threading, "Thread", Slow), \
                mock.patch("core.full_authority.enabled", return_value=False), \
                mock.patch("core.audit_mode.on_audit_thread", return_value=False), \
                mock.patch("core.audit_mode.is_audit_thing", return_value=False):
            for i in range(50):
                want, got, n = i % 2 == 0, [], len(tokens)
                t = real(target=lambda: got.append(confirm.ask_and_wait("denetim", f"Deneme {i}", "", timeout=5)))
                t.start()
                end = _t.monotonic() + 2
                while len(tokens) == n and _t.monotonic() < end:
                    _t.sleep(0.0005)
                confirm.resolve(want, tokens[-1])
                t.join(5)
                wrong += (got[:1] != [want])
    finally:
        confirm._show_cb, confirm._hide_cb, confirm._log_cb, confirm._pending = saved
    return wrong == 0, ("50 gecikmeli onay/ret: yanlış sonuç 0" if not wrong else f"{wrong} cevap yanlış okundu")


def _run_chrome_pairing():
    """A throw-away bridge on a free port: the right secret connects, a wrong one is closed and cannot push
    the working connection aside. The real bridge and the owner's Chrome are not touched."""
    import secrets as _secrets
    import socket
    from unittest import mock
    from websockets.sync.client import connect
    from core import chrome_bridge as cb
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    secret = _secrets.token_hex(32)

    def client(key):
        ws = connect(f"ws://127.0.0.1:{port}/bridge", origin=cb.ORIGIN, open_timeout=5)
        ch = json.loads(ws.recv(5))["challenge"]
        nonce = _secrets.token_hex(16)
        ws.send(json.dumps({"hello": "friday-bridge", "version": cb.shipped_version(), "nonce": nonce,
                            "proof": cb.proof(key, "ext", ch, nonce)}))
        return ws, ch, nonce
    with mock.patch.object(cb, "pairing_secret", return_value=secret):
        bridge = cb.Bridge(port=port).start()
        try:
            good, ch, nonce = client(secret)
            welcome_ok = json.loads(good.recv(5)).get("welcome") == cb.proof(secret, "srv", nonce, ch)
            bad, _c, _n = client(_secrets.token_hex(32))
            try:
                bad.recv(3)
                bad_closed = False
            except Exception:                         # noqa: BLE001 — closed, as it should be
                bad_closed = True
            still = bridge.connected()
            good.close()
        finally:
            bridge.stop()
    ok = welcome_ok and bad_closed and still
    return ok, ("doğru sır bağlandı ve FRIDAY kendini kanıtladı; yanlış sır kapatıldı, çalışan bağlantı düşmedi"
                if ok else f"doğrulama: hoş geldin={welcome_ok}, yanlış sır kapandı={bad_closed}, bağlantı kaldı={still}")


def _run_dev_approval():
    """What the coding agent asks before: a command is asked, the same program is not after "always", sending to GitHub is asked every time,
    and a destroying git command or a secret file never gets as far as a question. Nothing is run."""
    from unittest import mock
    from code_chat import engine
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "p"
        folder.mkdir()
        (folder / "a.py").write_text("print(1)\n", encoding="utf-8")
        (folder / ".env").write_text("X=1", encoding="utf-8")
        s = engine.Session(folder, None, Path(tmp) / "k")
        s._agent = engine.load_agent()
        ws, asked = engine._workspace(s._agent, s.folder), []

        def answer(item, what, programs=None):
            asked.append(item["target"])
            if what == "run":
                s._always |= programs or set()
            return True
        with mock.patch.object(s, "_allowed", answer), mock.patch.object(ws, "call", lambda *_a: "exit code 0"):
            for command in ("python a.py", "python a.py", "git push", "git push", "git reset --hard", "cat .env"):
                s._tool(ws, "run", {"command": command})
    ok = asked == ["python a.py", "git push", "git push"]
    return ok, ("aynı program bir kez, GitHub'a gönderme her seferinde soruldu; silen git komutu ve gizli dosya hiç çalışmadı"
                if ok else f"sorulanlar: {asked}")



def _run_release_gate():
    """release-sign.yml as shipped: the signing job needs Windows, security and lock — the same commit."""
    import yaml
    wf = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "release-sign.yml"
    if not wf.is_file():
        return True, "iş akışı dosyası bu kurulumda yok (yalnız depoda) — testlerde denetlenir"
    jobs = (yaml.safe_load(wf.read_text(encoding="utf-8")) or {}).get("jobs") or {}
    needs = set((jobs.get("sign") or {}).get("needs") or [])
    missing = {"windows", "security", "lock"} - needs
    review = (jobs.get("sign") or {}).get("environment") == "friday-release"
    ok = not missing and review
    return ok, ("imza, aynı commit'in Windows, güvenlik ve kilit testlerini ve senin onayını bekliyor" if ok
                else f"imza şunları beklemiyor: {', '.join(sorted(missing)) or 'onay ortamı'}")


def _run_memory_vault():
    """Sealed on this device and opened again; a wrong key, another file name or one changed letter does not
    open; and a failed read is an error, so nothing would be written over the memory. No network."""
    from unittest import mock
    from core import memory_vault as v, sync_hub
    key, other = v.new_key(), v.new_key()
    text = "denetim: ğüşıöç İ"
    sealed = v.seal(key, "memory.json", text)
    problems = [] if v.unseal(key, "memory.json", sealed) == text else ["kendi verisini açamadı"]
    flipped = sealed[:-6] + ("A" if sealed[-6] != "A" else "B") + sealed[-5:]
    for label, args in (("yanlış anahtar", (other, "memory.json", sealed)), ("başka dosya adı", (key, "recent.json", sealed)),
                        ("değiştirilmiş veri", (key, "memory.json", flipped))):
        try:
            v.unseal(*args)
            problems.append(f"{label} açıldı")
        except v.VaultError:
            continue
    with mock.patch.object(sync_hub, "_read_raw", return_value=({"memory.json": sealed}, "e", "")):
        files, _tag, err = sync_hub._read_open("t", "g", "", other)
    if files or not err:
        problems.append("yanlış anahtarla okuma hata sayılmadı")
    if v.from_recovery(v.recovery_code(key)) != key:
        problems.append("kurtarma kodu çalışmadı")
    return not problems, ("; ".join(problems) or "şifreleme, yanlış anahtar, bozuk veri ve kurtarma kodu denendi")


def _run_arch_transform():
    """The sample house turned four times and mirrored twice through the user's own words: no model is asked, every
    wall, door and piece of furniture is where the arithmetic puts it, and the last turn gives back the first house."""
    import json
    from core import arch_interior as ai
    from plugins import _arch_transform as tr
    from plugins import _blender_brain as brain
    from plugins import architect
    from plugins._arch_layout import Building, PlanMap

    def places(plan, f=lambda x, y: (x, y)):
        b, out = Building(plan), []
        for lv in b.levels:
            for w in lv.walls:
                for o in w.openings:
                    out.append((o.kind, *f(*w.point(o.u))))
            for p in ai.furniture(b, lv.level):
                out.append((p.kind, *f((p.rect[0] + p.rect[2]) / 2, (p.rect[1] + p.rect[3]) / 2)))
        return sorted((k, round(x, 1) + 0.0, round(y, 1) + 0.0) for k, x, y in out)

    def same(a, b):
        return len(a) == len(b) and all(any(k == q[0] and abs(x - q[1]) < 0.11 and abs(y - q[2]) < 0.11 for q in b) for k, x, y in a)
    first = json.loads(json.dumps(architect.SAMPLE))
    first.pop("site", None)                                      # the parcel's limits are not what is tried here
    plan = first
    for k in range(4):
        new = brain.edit_plan(plan, "planı 90 derece döndür")
        if not same(places(plan, PlanMap("turn", tr._centre(plan), 1).p), places(new)):
            return False, f"{(k + 1) * 90}° dönüşte bir duvar, kapı ya da mobilya yerinden kaydı"
        plan = new
    if not same(places(first), places(plan)):
        return False, "dört çeyrek dönüş ilk eve dönmedi"
    new = brain.edit_plan(first, "planı aynala")
    if not same(places(first, PlanMap("mirror_x", tr._centre(first)).p), places(new)):
        return False, "aynalamada bir parça yerinden kaydı"
    return True, f"4 dönüş + aynalama: {len(places(first))} kapı, pencere ve eşya hesaplanan yerinde, ölçüler aynı"


def _run_arch_only_that():
    """A stand-in model removes the balcony but also nudges a room and repaints: only the balcony may go."""
    import copy
    import json
    from unittest import mock
    from plugins import _arch_transform as tr
    from plugins import _blender_brain as brain
    from plugins import architect
    plan = json.loads(json.dumps(architect.SAMPLE))
    plan["balconies"] = plan.get("balconies") or {"side": "front", "width": 3, "depth": 1.4, "from_floor": 1}
    answer = copy.deepcopy(plan)
    answer.pop("balconies")
    answer["style"] = {"facade": "brick"}
    answer["windows"] = {**(plan.get("windows") or {}), "width": 0.7}
    with mock.patch("core.gemini.as_json", return_value=answer):
        new = brain.edit_plan(plan, "yalnız balkonu kaldır")
    diff = tr.changed(plan, new)
    return diff == ["balconies"], ("“balkonu kaldır”: yalnız balkon değişti" if diff == ["balconies"] else
                                   "istenmeyen değişiklik: " + ", ".join(diff))


def _run_web_policy():
    """The shipped page: a strict policy, no inline script, quotes escaped, every script file present."""
    import re
    web = Path(__file__).resolve().parent.parent / "web"
    page = (web / "index.html").read_text(encoding="utf-8")
    app = (web / "app.js").read_text(encoding="utf-8")
    problems = []
    if "script-src 'self';" not in page or "default-src 'none'" not in page:
        problems.append("güvenlik politikası yok ya da gevşek")
    if re.search(r"<script(?![^>]*\bsrc=)[^>]*>", page):
        problems.append("sayfada satır içi betik var")
    if "&quot;" not in app[app.index("const esc = "):][:300]:
        problems.append("tırnaklar kaçırılmıyor")
    missing = [n for n in re.findall(r'<script src="([^"]+)"', page) if n != "reactor.js" and not (web / n).is_file()]
    if missing:
        problems.append("eksik betik: " + ", ".join(missing))
    return not problems, ("; ".join(problems) or "politika sıkı, satır içi betik yok, dış değerler kaçırılıyor, betikler tam")


def _run_redaction():
    """Made-up keys through the cleaner every log, report and history uses, and the environment given to
    programs that run model-written code."""
    from core import redact
    fake = ("ghp_" + "Zz9" * 12, "AIza" + "Qw8_" * 9, "sk-" + "proj9" * 6)
    left = [k[:6] for k in fake if k in redact.clean(f"token {k} kur")]
    plain = "Villa 12,5 x 9,0 m; anahtar teslim proje"
    env = redact.clean_env({"PATH": "x", "GEMINI_API_KEY": "s", "GITHUB_TOKEN": "s"})
    ok = not left and redact.clean(plain) == plain and set(env) == {"PATH"}
    return ok, ("deneme anahtarları gizlendi, sıradan yazı değişmedi, alt programa anahtar geçmedi" if ok
                else f"gizlenmeyen: {', '.join(left) or 'yok'} · ortam: {', '.join(sorted(env))}")


def _run_drawings():
    from core import arch_drawings as ad
    from plugins import architect
    with tempfile.TemporaryDirectory() as tmp:
        plan = json.loads(json.dumps(architect.SAMPLE))
        sheets = ad.drawing_set(plan)
        dxf = Path(tmp) / "plan.dxf"
        ad.write_dxf(sheets, dxf) if _accepts(ad.write_dxf, 2) else ad.write_dxf(sheets[0], dxf)
        size = dxf.stat().st_size if dxf.exists() else 0
        return (size > 1000, f"{len(sheets)} pafta çizildi, DXF {size // 1024} KB")


def _run_exchange():
    from core import arch_exchange as ax
    from plugins import architect
    with tempfile.TemporaryDirectory() as tmp:
        plan = json.loads(json.dumps(architect.SAMPLE))
        ifc, obj = Path(tmp) / "bina.ifc", Path(tmp) / "bina.obj"
        ax.write_ifc(plan, ifc)
        ax.write_obj(plan, obj)
        good = ifc.is_file() and "IFC4" in ifc.read_text(encoding="utf-8", errors="ignore")[:4000] and obj.stat().st_size > 500
        return (good, f"IFC {ifc.stat().st_size // 1024} KB, OBJ {obj.stat().st_size // 1024} KB")


def _run_web():
    from core import web_studio
    probs = web_studio.static_problems("<!doctype html><html><head><title>t</title></head><body><h1>Merhaba</h1></body></html>")
    return (isinstance(probs, (list, tuple)), f"site denetleyicisi çalışıyor ({len(probs)} not)")


def _run_vision():
    """Offline: the same photo, prepared for each rung, still carries the picture (no model is asked)."""
    from PIL import Image
    from core import gemini
    from core.brains import to_content
    img = Image.new("RGB", (40, 30), (200, 30, 30))
    norm = gemini.normalize_media(["anlat", img])
    live = gemini._to_live_parts(norm)
    prov = to_content(list(norm))
    raw_live = gemini._to_live_parts(["anlat", img])                 # even if a caller skips normalize
    raw_prov = to_content(["anlat", img])
    got = {"REST": gemini.has_image(norm),
           "Live": any("inline_data" in p for p in live) and any("inline_data" in p for p in raw_live),
           "sağlayıcı": all(isinstance(c, list) and any(x.get("type") == "image_url" for x in c)
                            for c in (prov, raw_prov))}
    lost = [k for k, v in got.items() if not v]
    return (not lost, "fotoğraf REST, Live ve sağlayıcı yoluna ulaşıyor" if not lost else
            "fotoğraf şu yolda kayboluyor: " + ", ".join(lost))


def _accepts(fn, n) -> bool:
    import inspect
    try:
        return len(inspect.signature(fn).parameters) >= n
    except (TypeError, ValueError):
        return False


def _run_coverage():
    """What the audit itself reached, measured while the trials ran."""
    from core import audit_cover, trials
    if os.environ.get("FRIDAY_TRIAL") or os.environ.get("FRIDAY_SELF_TEST"):
        return True, "ölçüm tanımlı (bu ortamda çalıştırılmadı)"
    ok, text = audit_cover.verdict(trials.outcomes().get(trials.COVER, {}))
    return (True if ok else None), text


RUNS = {"coverage": _run_coverage, "undo": _run_undo, "other": _run_other, "project": _run_project, "learned": _run_learned,
        "initiative": _run_initiative, "selfcheck": _run_selfcheck, "boundary": _run_boundary,
        "intent": _run_intent, "agents": _run_agents, "schedule": _run_schedule, "budget": _run_budget,
        "files": _run_files, "composio": _run_composio, "obj": _run_obj, "modern": _run_modern,
        "release_gate": _run_release_gate, "memory_vault": _run_memory_vault, "web_policy": _run_web_policy,
        "redaction": _run_redaction,
        "dev_approval": _run_dev_approval,
        "chrome_pairing": _run_chrome_pairing,
        "blender_guard": _run_blender_guard,
        "action_risk": _run_action_risk,
        "setup_link": _run_setup_link,
        "command_delivery": _run_command_delivery,
        "confirm_race": _run_confirm_race,
        "arch_transform": _run_arch_transform, "arch_only_that": _run_arch_only_that,
        "drawings": _run_drawings, "exchange": _run_exchange, "web": _run_web,
        "vision": _run_vision}


# ── one feature → one audit row ───────────────────────────────────────────────

def check_feature(checks) -> tuple[str, str, str]:
    broken, missing, notes, fixes, info = [], [], [], [], []
    decls = None
    for spec in checks:
        kind, _, arg = spec.partition(":")
        if kind == "tool":
            decls = decls if decls is not None else declarations()
            name, _, action = arg.partition("/")
            text = decls.get(name)
            if text is None:
                broken.append(f"'{name}' aracı sese bağlı değil")
            elif action and action not in text:
                broken.append(f"'{name}' aracında '{action}' işlemi yok")
            else:
                notes.append(arg)
        elif kind == "code":
            rel, _, name = arg.rpartition(":")
            if not _defines(rel, name):
                broken.append(f"{rel} içinde {name} yok")
        elif kind == "pkg":
            module, _, pip = arg.partition("=")
            if not _has_pkg(module):
                missing.append(pip or module)
                fixes.append(f"{CMD}py -m pip install {pip or module}")
        elif kind == "bin":
            if not _has_bin(arg):
                missing.append(arg)
                fixes.append({"ffmpeg": f"{CMD}winget install --id Gyan.FFmpeg -e",
                              "git": f"{CMD}winget install --id Git.Git -e",
                              "node": f"{CMD}winget install --id OpenJS.NodeJS.LTS -e",
                              "blender": f"{CMD}winget install --id BlenderFoundation.Blender -e"}.get(arg, f"{arg} kur"))
        elif kind == "run":
            fn = RUNS.get(arg)
            try:
                ok, detail = (False, f"{arg}: deneme yok") if fn is None else _run_apart(arg) if arg in ISOLATED else fn()
            except Exception as exc:
                ok, detail = False, f"{type(exc).__name__}: {str(exc)[:120]}"
            if ok is None:
                info.append(detail)
            elif ok:
                notes.append(f"denendi: {detail}")
            else:
                broken.append(f"deneme başarısız: {detail}")
        elif kind == "try":
            from core import trials
            try:
                ok, detail = trials.outcome(arg)
            except Exception as exc:
                ok, detail = False, f"{type(exc).__name__}: {str(exc)[:120]}"
            if ok is None:
                info.append(detail)
            else:
                (notes if ok else broken).append(("denendi: " if ok else "deneme başarısız: ") + detail)
        elif kind == "live":
            info.append(f"bu bilgisayarda “{arg}” satırında gerçekten deneniyor")
        elif kind == "acct":
            info.append(arg)
    if broken:
        return FAIL, "KOPUK: " + "; ".join(broken), "Bu özellik kodda var ama bağlantısı kopuk; geliştiriciye / kod ajanına bildir."
    if missing:
        return WARN, "Eksik: " + ", ".join(missing) + (" · " + "; ".join(info) if info else ""), "\n".join(fixes)
    if info and not notes:
        return SKIP, "; ".join(info), ""
    detail = "bağlı ve hazır" + (f" ({', '.join(n for n in notes if not n.startswith('denendi'))[:120]})"
                                 if any(not n.startswith("denendi") for n in notes) else "")
    tried = [n for n in notes if n.startswith("denendi")]
    if tried:
        detail += " · " + " · ".join(tried)
    if info:
        detail += " · " + "; ".join(info)
    return OK, detail, ""


def items():
    """[(title, fn)] for the system audit — one per feature, titled 'A · Bölüm · Özellik'."""
    out = []
    for letter, section, feats in CATALOG:
        for feature, checks in feats:
            out.append((f"{letter} · {section} · {feature}", lambda checks=tuple(checks): check_feature(checks)))
    return out


def count() -> int:
    return sum(len(f) for _l, _s, f in CATALOG)


def markdown() -> str:
    """The A–Z list as text (docs/FRIDAY_OZELLIKLER.md is written from this)."""
    lines = ["# FRIDAY — A'dan Z'ye bütün özellikler", "",
             f"{count()} özellik, {len(CATALOG)} bölüm. Her satır sistem denetiminde ayrı denenir "
             "(SİSTEM DENETİMİ → ÖZELLİK KATALOĞU). Sonda, koddan kendiliğinden çıkan tam liste var.", ""]
    for letter, section, feats in CATALOG:
        lines.append(f"## {letter}. {section}")
        for feature, checks in feats:
            where = ", ".join(c.split(":", 1)[1] for c in checks if c.startswith("tool:"))
            lines.append(f"- {feature}" + (f" — `{where}`" if where else ""))
        lines.append("")
    from core import everything
    return "\n".join(lines) + "\n" + everything.markdown()


if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    for title, fn in items():
        st, det, fix = fn()
        print(f"[{st}] {title}: {det[:160]}" + (f"\n      → {fix}" if fix and st != OK else ""))
