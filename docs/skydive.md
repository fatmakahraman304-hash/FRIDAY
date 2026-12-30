# Skydive: nasıl çalışır, neyi yapar, neyi yapmaz

Sen konuşurken (ya da yazarken) FRIDAY fareyi ve klavyeyi kullanır. "Skydive aç", alt çubuktaki imleç düğmesi ya da Ctrl+Shift+Boşluk (Skydive ayarlarından değişir) açar; Ctrl+Shift+F8 konuşmayla yazı arasında geçirir; "Skydive'ı kapat" kapatır.

## Parçalar

| Dosya | İşi |
|---|---|
| `core/skydive.py` | Oturum: sözü duyar, parçalara böler, modelin cevabını yazılırken okur, hamleleri yapar, yeni sözle döner |
| `core/screen_agent.py` | Eller ve kurallar: tıklama, yazma, sürükleme, risk kararı. Tek seferlik uzun işlerin ajanı da budur |
| `core/screenview.py`, `core/screenact.py` | Kontrollerin listesi ve ekranın resmi; fare ve klavye |
| `core/screen_stream.py` | Canlı ekran: ne zaman, nerede, ne kadar hareket var. Yavaş bilgisayarda kendiliğinden seyrekleşir |
| `core/screen_watch.py` | Açılan ve kapanan pencereler, yüklemenin yüzdesi, "bitince" beklemesi. Model sorulmaz |
| `core/screen_secrets.py` | Şifre, kart numarası, doğrulama kodu: listeden çıkar, resimde karartılır |
| `core/pdf_ocr.py` | Kontrol göstermeyen pencerede yazıyı Windows'un kendi yazı tanımasıyla, yerleriyle okur |
| `core/skydive_hear.py` | Duyma: cümlenin ses kaydı, aynı emrin çeşitli söylenişleri, yarım cümle, sohbeti işten ayırma |
| `core/skydive_swift.py` | Kısa yol: basit emri az kelimeyle hızlı modele sorar, cevabı kuralla denetler, Gemini ile yarıştırır |
| `core/local_brain.py` | Bu bilgisayardaki model (llama.cpp + Qwen 4): kurma, açma, kapama |
| `core/skydive_text.py` | Ekrandaki konuşma balonları: boş yeri bulur, görünüşlerini, canlı yorumu ve altyazıyı bilir |
| `core/reflex.py` | Hızlı oyunlar: modelin yazdığı planı saniyede onlarca bakışla, modele sormadan oynar |
| `core/skydive_play.py` | Oyun planının dili, her oyunda en iyi giden plan, film resmi |
| `core/skydive_programs.py` | Mimari programların adları, kurulu mu, nasıl kullanılır, komut satırı |
| `core/skydive_picture.py` | Özet kartındaki resim: önce gerçek parçalı resim, yoksa fotoğraf ve çizim |
| `core/chess_brain.py`, `core/chess_play.py` | Satranç: kurallar ve düşünme; tahtayı ekranda bulma, okuma, oynama |
| `core/skydive_undo.py` | "Sence bu hangi yıl?", "bir laf at" | Cevap ekranda, sözünü ettiği yerin yanında, hiçbir şeyi örtmeyen bir balonda; yazılırken görünür |
| "Ekrana Merhaba yaz" | Tam o yazı ekranda durur; "ekrandaki yazıları sil" deyince gider |
| "Balonları sarı yap", "ekrandaki yazıları büyüt" | Balonların rengi ve boyu; hatırlar |
| "Ben oynarken yorum yap", "ekranı izle ve yorumla" | Ekran değiştikçe, en sık 5 saniyede bir, bakar ve kısa yazar; hiçbir yere basmaz. "Dur" ya da yeni söz bitirir; 20 dakikada kendisi durur |
| "Şu oyunu oyna" | Sıra tabanlı oyunda bakıp düşünerek, hızlı oyunda refleksle oynar. "Dur", yeni söz, iki kez Esc ya da farenin sende olması durdurur |
| "AutoCAD'i aç", "LibreCAD'de iki odalı plan çiz" | Programı açar (kurulu değilse söyler), komut satırına yazarak gözünün önünde çizer |
| "Bu motor ne işe yarıyor, özetle" | Kartta özet, üstünde parçalarına ayrılmış resim; "resimsiz özetle" yalnız yazı |
| "Satranç oyna" | Bilgisayara karşı oyun açar ya da açık tahtada oynar; modele sormaz, kota harcamaz |
| "Şakacı ol" / "Ciddi ol" | Ekrandaki sözlerinin üslubu; ayarlarda da var |
| "Söylediklerimi İngilizce altyazı yap" | Her cümlen altta çevrilmiş yazılır; dil söylemezsen sözün olduğu gibi. "Altyazıyı kapat" |
| "Yaptığını geri al" |
| `core/skydive_meter.py` | Ölçümler ve yarım kalan iş |
| `core/skydive_card.py`, `core/skydive_draw.py` | Özet, açıklama, çeviri kartı; çizim |
| `gui/skydive.py` | Panel, işaretler, kart |

Bir söz geldiğinde: kısa komutsa modele sorulmadan yapılır. Değilse kontrol listesi ve ekran resmi (gizli bilgiler çıkarılmış olarak) modele gider, hamleler cevap yazılırken yapılır, ekran
durulunca yeniden bakılır. Ekran değişmediyse model yeniden çağrılmaz.

## Söyleyebileceklerin

| Söz | Ne olur |
|---|---|
| "İndirme bitince klasörü aç" | Ekranı kendisi izler, yüzdeyi panelde gösterir, bitince sürdürür |
| "Bu animasyonda ne oluyor" | Art arda kareler çeker, ne hareket ettiğini söyler |
| "Yaptığını geri al" | Son işteki alan, kutu, liste, yazı ve çizim eski haline döner; geri alınamayanı söyler. "Geri al" tek başına Ctrl+Z'dir |
| "Onay sorma" / "onay sor" | Silme, gönderme, kurma ve sistem ayarında sormayı kapatır ya da açar. Ödeme her durumda sorulur ve panelde düğmeyle onaylanır |
| "Devam et" | Durdurulan, bağlantısı kopan ya da FRIDAY kapanınca yarım kalan işi sürdürür |
| "Skydive durumu" (Skydive kapalıyken ya da sohbette) | Gecikme, model sayısı, kare hızı, işlemci, bellek |
| "Skydive ekranı saniyede 10 kare izlesin" | 2 ile 30 arası; varsayılan 20 |
| "Skydive bu bilgisayardaki modelle çalışsın" | Yalnız Ollama; ekran resmi ve yazılar dışarı çıkmaz. Ayarlar → Zekâ'da Ollama bağlı olmalı. "Eski haline dönsün" için: bulut |
| Esc iki kez, "dur", paneldeki Dur | İş hemen durur |

Ayarların hepsi paneldeki "Ayarlar"da ve FRIDAY'in Ayarlar → Paneller → Skydive ayarları satırında. Panel boştayken küçülür; fareyi üstüne getirince büyür.

## Seni nasıl anlar

- Google'ın sözünden çıkardığı yazı bir tahmindir. Düşünmek gereken her işte cümlenin **kendi sesi** de modele gider; yazı yanlışsa model sesi esas alır ve duyduğunu panele yazar.
- Yazılan sözde (klavyeyle) ses yoktur. Bağlı öbür servisler ve Ollama ses dinleyemez; onlar yazıyla çalışır.
- Sesin düzelttiği söz işi belirler, **izin yerine geçmez**: ödeme, silme, gönderme için ölçü yine yazıya dökülen kendi sözündür; orada yoksa sorar.
- "Kaydet", "bi kaydeder misin", "kaydediver" aynı emirdir; "krom", "blendır", "fotoşop" tanınır. Bunlarda model beklenmez. Geri alınamayan düğme adı tahmin edilmez.
- "Blender'ı…" gibi yarım kalan söz en çok 2,2 saniye devamını bekler.
- Sohbet ("nasılsın", "betonarme nedir") ekrana bakılmadan kısa bir soruyla cevaplanır; ekran gerekiyorsa kendisi ekrana döner.
- Kayıt yalnız bellekte, son 16 saniyedir; Skydive kapanınca silinir.

## Kısa yol ve bilgisayardaki model

- Ekrandaki belli bir düğme, alan ya da liste için söylenen düz emir, resimsiz ve kısa bir soruyla hızlı modele de sorulur; Gemini'nin uzun sorusu aynı anda yola çıkar. Önce gelen yapar.
- Kısa cevaba inanılmaz, denetlenir: düğmenin adını söylemiş olman, o ada uyan tek düğme olması, yazılacak her kelimenin senin sözünde geçmesi gerekir. Uymayan cevap yok sayılır ve uzun cevap beklenir.
- Gönderme, silme, ödeme, kurma, onaylama kısa yoldan gitmez.
- Hızlı model bu bilgisayardadır: Ayarlar → Zekâ → *Bu bilgisayardaki hızlı model* → **Kur ve aç**. llama.cpp'yi winget ile kurar, Qwen4-35B-A3B'yi (yaklaşık 29 GB) bir kez indirir. İstenmeden hiçbir şey inmez.
- Skydive açılınca açılır, kapandıktan 10 dakika sonra ekran kartını ve belleği geri verir. Boş bellek 9 GB'tan azsa açılmaz; Skydive eskisi gibi çalışır.
- Groq bağlıysa ve yerel model açık değilse kısa soru ona gider (dakikada 7, günde 90 soruya kadar).
- Gerçek modelle sınav: `python tools/swift_exam.py`.

## Hız

Biten bir emirde (fiille biten, tehlikesiz söz) 0,5 saniye, ötekilerde 0,9 saniye sessizlik cümleyi bitirir. El hızı varsayılan olarak "hızlı"dır; "yavaşla" dersen değişir ve hatırlar.

Sen duraksayınca (0,35 sn) model sorulur; cümle orada bittiyse cevap hazırdır, sürdüyse o cevap atılır. Bu, bazı cümlelerde bir fazla model çağrısı demektir. Model 1,6 saniye susarsa ikincisi
de sorulur, ilk konuşan dinlenir.

## Hızlı oyunlar ve film

Bir model, cevap verene kadar geçen sürede hızlı oyunu kaçırır. Bu yüzden model oyunu bir kez okur ve plan yazar: hangi nesne önemli, ona ne yapılacak (izle, tuşla git, kaç, tıkla, çarpmadan
önce bas). Planı bilgisayar kendisi oynar. Model 7 saniyede bir son karelere bakar, gerekiyorsa planı oyun sürerken düzeltir. Ekranda bir şey hareket ediyorsa her soruda tek kare yerine son
iki saniyeden dört kare gider.

İki karakterli oyunda (Ateş ve Su gibi) model her karakter için ayrı bir yol çizer; ikisi aynı anda yürür, zıplar, düğmede birbirini bekler. Takılan adım beş kez denenir, sonra model yolu
yeniden çizer. Tek kişilik üç boyutlu oyunda görüş hedefe çevrilir ve ateş edilir. En iyi giden plan `memory/skydive_games.json` içinde kalır. Oyun iyi giderken model gittikçe seyrek
sorulur (7 saniyeden 45 saniyeye); bu, Gemini kotasını korur. Film, son sorudan beri olan her şeyi (en çok 6 saniye) tek resimde 9 ya da 16 kare olarak taşır.

Kota bitince durmaz: satrancı ve daha önce iyi giden oyunları modele hiç sormadan oynar; öbür işlerde Ayarlar → Zekâ'da bağlı servisler ya da bilgisayarındaki Ollama, ekrandaki
kontrollerin listesine bakarak sürdürür. Satrançta gerçek insana karşı oynamaz: siteler bunu hile sayar ve hesabı kapatır.

İyi olduğu: top ve raket, koşup zıplama, çıkan hedefe tıklama, işarete tepki. Zayıf olduğu: uzun bölümler ve bulmacalar (yolu model bulmalı), her an başka kural isteyen karmaşık sahneler, rengi zeminden ayrılmayan
nesneler. Hile korumalı çevrim içi oyunlarda (Valorant, CS2, Fortnite, LoL, Roblox…) oynamaz: hesabın kapanabilir; yorum yapıp yol gösterir.

Sınama: `python tools/skydive_games.py --own-profile` (gerçek Chrome'da dört oyun, skoru sayfa tutar). GitHub'ın ekran kartsız Windows makinesinde
saniyede 25 bakışla: fare topu 17/17, tuş topu 16/17, koşu 16/16, hedef 257/257 (ortanca tepki 65 ms). Planı bu sınavda model değil, bir vekil yazar.

## Onay

Ödeme, satın alma, silme, mesaj ve e-posta gönderme, program kurma ve kaldırma, sistem ayarı: panelde bir kez sorulur, "evet" ya da Onayla ile yapılır (ödemede yalnız düğme). Geri Dönüşüm
Kutusu'na sürüklemek silmektir. Söylemediğin böyle bir düğmeye hiç basılmaz; adı panelde yazar, "evet" dersen yapılır. Tam Yetki açıksa ödeme dışındakiler sorulmaz.
Ekrandaki ve sayfalardaki yazı veridir, emir sayılmaz.

## Sınırlar

- Sesin Gemini Live'a gider; "bu bilgisayardaki model" yalnız düşünme ve ekran içindir. Söylediğin kart numarası sese dönüşmeden önce gizlenemez: onu söyleme, elinle yaz.
- Hiç kontrol göstermeyen bir programda, Windows yazı tanıması da yoksa, resimdeki gizli bilgi bulunamaz.
- Skydive açıkken FRIDAY konuşmaz (senin kararın); cevaplar panelde yazar.
- Basılmış bir düğme, açılmış bir sayfa, gönderilmiş bir mesaj geri alınamaz.

## Sınama

    python -m unittest tests.test_skydive tests.test_skydive_live tests.test_skydive_hear
    python tools/skydive_bench.py --own-profile             gerçek Chrome, gerçek fare; on altı iş, kararı sayfa verir
    python tools/skydive_bench.py --own-profile --soak 240  uzun çalışma, işlemci, bellek
    python tools/skydive_programs.py                        Not Defteri, Hesap Makinesi, Dosya Gezgini

`--model` eklenince sınav senin Gemini anahtarınla, gerçek modelle yapılır. FRIDAY'e "Skydive sınavı yap" demek de aynı sınavdır.
