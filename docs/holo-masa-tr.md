# FRIDAY Holo Masa

## Masaya ne istersen gelir

Yukarıdaki alana yaz ya da söyle: “masaya bir motosiklet getir”, “insan kalbini göster”, “saç kurutma
makinesinin içini parça parça getir”. FRIDAY sırayla şunları dener; hangisiyle bulduğunu sağdaki kaynakta yazar:

1. **Hazır modeller** (internetsiz): turbofan uçak motoru, dört silindirli motor, modern villa, kol saati
   mekanizması, güneş sistemi, çekirdek. Daha önce gelen her model de rafta kalır (son 60), internetsiz açılır.
2. **Açık kütüphaneler**: Sketchfab araması, Objaverse (Sketchfab'ın açık kopyası, anahtar istemez) ve Poly Haven.
   Bulunanların resmine bakılır, isteğe en uygun olanı iner; ötekiler sağ altta küçük resim olarak durur
   (“başkasını getir”). Ücretsiz **Sketchfab anahtarı** (Anahtarlar menüsü) eklenirse çok daha fazla model açılır.
3. **Sıfırdan üretme**: önce resmi, sonra resimden 3D modeli yapılır (Hugging Face anahtarı ister, birkaç dakika sürer).
   Dışı gerçekçidir; içi ve ölçüsü gerçek değildir.
4. **Parça parça çizim**: yapay zekâ nesneyi adlı parçalardan kurar. İç yapı, mekanizma, “nasıl çalışır” gibi
   isteklerde ilk bu yol denenir. Ölçüler yaklaşıktır.

Kendi dosyan: **Dosya aç**, dosyayı masaya sürükle ya da “şu dosyayı masaya koy”. GLB, glTF, OBJ, STL, PLY, FBX,
DAE, 3MF, BLEND (Blender kuruluysa), DXF plan (katmanları ayrı ayrı kalkar) ve resim açılır. DWG, SKP, RVT ve IFC
doğrudan açılmaz; ne olarak kaydetmen gerektiğini söyler. “Blender'daki projeyi masaya koy” son projeyi getirir.

## Gerçek parçaları bulma

İnternetten ya da yapay zekâdan gelen birçok model tek bir kabuktur. **Gerçek parçalarını bul** düğmesi (ya da
“parçalarını bul”) modeli Hugging Face'teki SegviGen'e gönderir; nerede hangi parça olduğunu öğrenip **senin** modelini
o yerlerden böler. Dokular, renkler ve ölçü aynen kalır, bölünmemiş hali rafta durur. Ardından parçalara bakılıp
adları ve ne işe yaradıkları yazılır; tanınmayan parça “Parça 7” olarak kalır, ad uydurulmaz.

“Parçalı bir masa lambası üret” dersen PartCrafter modeli baştan ayrı ve bütün parçalar halinde (2-16) üretir. Dokusu
yoktur; malzemeyi FRIDAY parçayı tanıyınca seçer.

**Anahtar:** huggingface.co/settings/tokens → Create new token → tür **Read**. FRIDAY kaydetmeden önce Hugging Face'e
sorar: “Anahtar çalışıyor (hesap: …)” ya da neden çalışmadığını yazar. Üretim olmazsa da nedeni ayrı söylenir: anahtar
mı, dolan günlük süre mi, kapalı Space mi.

Üçü de ücretsiz Hugging Face anahtarı ister ve günlük ücretsiz ekran kartı süresini harcar; süre dolunca söylenir.
Tencent'in **Hunyuan3D** motorları yalnız Anahtarlar menüsünden izin verirsen kullanılır: lisansı AB, Birleşik Krallık
ve Güney Kore'de geçerli değildir. Kemikli (yürüyen, dans eden) karakterler bölünmez.

## Yol haritası: bunu nasıl yaparım?

Masada bir şey varken “bunu nasıl yaparız?” de ya da sağdaki **Bunu nasıl yaparım?** düğmesine bas. Masa boşken
“masa lambası nasıl yapılır” da diyebilirsin; önce çizilir, sonra yol haritası çıkar. İndirilen modelin içi olmadığı için
o da önce parça parça çizilir. Birkaç dakika sürer.

- **Adımlar:** aşama aşama ne yapılacağı, ölçüsü, süresi, dikkat edilecek şey ve doğru olduğunun nasıl anlaşılacağı.
  Masada biten parçalar gerçek, şu ankiler ışıklı, sonrakiler hayalet görünür. “Sonraki adım”, “bitti”, “5. adımı anlat”.
- **Malzeme ve Alet:** eksiksiz alışveriş listesi. Elindekini işaretlersin, “Ara” o parçayı webde arar. Fiyat yazmaz.
- **Daha ayrıntılı anlat:** adımı çok küçük hareketlere böler. **Videosunu ara** YouTube'da o işi arar.
- **Yeniden planla:** “3D yazıcım yok, daha ucuz olsun” yaz ya da söyle. Biten işler işaretli kalır.
- **Yazdırılacak sayfa yap:** hepsini tek sayfa olarak kaydeder. Kaldığın yer kapatınca da saklanır.

Bir parçaya tıklayıp **İçini aç** dersen (ya da “klavyenin içini aç”) o parça tek başına, en küçük parçalarına kadar
çizilir. Onun parçasını da açabilirsin; **Bütününe dön** geri getirir.

Yol haritasını yapay zekâ yazar: kesmeden, bağlamadan ve satın almadan önce ölçü ve değerleri kontrol et. Gerçekte
yapılamayan şeyi (uçan zırh gibi) “Genel” sayfasında açıkça söyler. Silah ve patlayıcı yapımını anlatmaz.

## Motorlar

Sol üstteki **Motorlar** düğmesi ücretsiz 3D araçlarını gösterir: ne işe yarar, lisansı ne, ne kadar süre harcar, şu an
açık mı. “Önce bunu kullan” ile birini öne alabilir ya da sırayı FRIDAY'e bırakabilirsin; ilki kapalıysa sıradaki dener.

- **Kalite:** Hızlı, Normal, En iyi. En iyi daha ince ayrıntı verir ama günlük süreyi çabuk bitirir. Ücretsiz Hugging
  Face hesabında günde 5 dakika ekran kartı süresi vardır; süre ilk kullanımdan 24 saat sonra yenilenir.
- **Başka motorla dene:** aynı resmi başka bir motora verir. Eski model masada kalır, ikisini karşılaştırırsın.
- **Yüzeyini yenile:** üstteki alana “ceviz ağacı” yaz, düğmeye bas ya da “bunu ceviz ağacı yap” de. Şekil değişmez;
  model tek parça olur, bölünmemiş ve eski hali rafta durur.
- **Birkaç fotoğraftan:** “Fotoğraftan 3D”de aynı nesnenin 2-6 fotoğrafını seç. Arka yüz tahmin edilmez. Bu motorun
  sonucu **ticari işte kullanılamaz**; kaynağında yazar.

## Olmayanı sözle tasarla

“Üç ayaklı, üstünde cam kubbe olan bir uzay evi yap” de. FRIDAY çizer, çizdiğine bir kez kendi bakıp hatasını
düzeltir. Sonra konuşarak değiştirirsin: “kubbe daha yüksek olsun”, “ayaklar siyah olsun”, “arkasına motor ekle”,
“şunu kaldır” (seçili parça). Yalnız söylediğin değişir; öteki parçalar olduğu gibi kalır. Art arda söylersen
sırayla yapılır. “Geri al” bir önceki hale döner. Yazarak da olur: yazıp **Değiştir**'e bas.

**Resimden:** masaya resim koyup “bunun 3D'sini çiz” de ya da resmin yerini söyle. FRIDAY gördüğünü parça parça çizer;
görünmeyen yerleri tahmindir.

**Elle ayar:** parçayı seç; sağdaki sürgülerle enini, yüksekliğini, derinliğini, altından rengini ve malzemesini
değiştir. “Parça tut” ile çekip **Burada kalsın** dersen yeni yerinde kalır. Yapay zekâya sorulmaz, hemen olur, geri alınır.

**Kendi denetimi:** yeni çizime dört yönden bakılır, hiçbir yere değmeyen parçalar ölçülür, hatalar en çok iki turda
düzeltilir. Pencere, kapı ve vida delikleri gerçekten açılır. Ahşap, tuğla, taş, beton, çim, kumaş yüzeyleri
modelin gerçek boyuna göre çizilir.

**Dışarı alma:** Kaydet (GLB ya da 3D yazıcı için milimetre ölçülü STL) ya da “Blender'a gönder”. Eski dosyanın
üstüne yazılmaz. Yüzey desenleri masada çizilir, dosyaya düz renk gider.

Bu, FRIDAY'in çizdiği ve hazır (internetsiz) modellerde çalışır. İnternetten inen modelin şekli sözle değişmez;
FRIDAY aynısını parça parça çizmeyi önerir.

## İnceleme

| İstek | Fare | El | Söz |
|---|---|---|---|
| Döndür / taşı | sürükle | tek çimdik | “90 derece döndür” |
| Büyüt | tekerlek | iki çimdik, aç | “iki katı yap” |
| Parçala / birleştir | sürgü, boşluk tuşu | Parça tut + iki el | “parçala”, “birleştir” |
| Bir parçayı çek | Parça tut, sürükle | Parça tut, tek çimdik | “pistonu çıkar” |
| Yalnız bir parça | çift tıkla | | “yalnız krank milini göster” |
| Kesit | Kesit, X/Y/Z, sürgü | düğmeleri çimdikle | “ortadan kes” |
| Ölç | Ölç, iki nokta | Ölç, iki çimdik | “bu araba 4,5 metre” (ölçek) |
| Ölçüler | Ölçüler | düğme | “ölçülerini göster” |
| Görünüm | Gerçek, Maket, Hologram, Röntgen, Tel | düğmeler | “röntgen yap” |
| Çalıştır | Çalıştır | düğme | “motoru çalıştır” |

Tek parça bir modelin ayrılacak parçası yoktur: önce birbirine değmeyen kısımlarına, o da yoksa yerine göre 12
bölüme ayrılır ve bunların gerçek parça olmadığı söylenir. “Bu ne?” denince FRIDAY masadakine bakıp anlatır; bunun
için masanın resmi seçili yapay zekâya gider (kamera görüntüsü açıksa arkada o da görünür).

Görüntü `web/holo` içindedir (three.js, MIT) ve bilgisayarın ekran kartıyla çizilir; zayıf kartta kendiliğinden
hafifler. Sayfanın internete ve FRIDAY'in dosyalarına erişimi yoktur; yalnız masaya konan modeli okur. PyQt6-WebEngine
yoksa ya da ekran kartı açamazsa eski sade görünüm açılır ve bu söylenir.

three.js demetini yenilemek: `npm i three three-mesh-bvh three-bvh-csg esbuild`, sonra
`npx esbuild web/holo/bundle-entry.txt --loader:.txt=js --bundle --minify --format=iife --global-name=THREE --target=chrome100 --legal-comments=inline --outfile=web/holo/three.bundle.js`.

## İlk sürümün dayanağı ve el takibi

Referans, kullanıcının verdiği 17,233 s ve 9,867 s uzunluğunda iki ekran kaydıdır.
İkisi de 30 kare/s: toplam **813 kare** ayrıştırıldı ve yerel el modelinden
geçirildi. 33 ms'den küçük bir hareketin ayrı karesi bu kayıtlarda yoktur.
Bazı bölümlerde oynatıcı 2× hız gösterir; kayıt süresini asistanın gerçek
gecikmesi gibi değerlendirmiyoruz. Küçük monitör üzerindeki okunamayan metinler
ve kaynak kod videodan birebir çıkarılamaz. Buradaki uygulama görülen etkileşimi
mevcut FRIDAY içinde çalışır hale getirir; video veya sahte bir animasyon oynatmaz.

## Videoda görülen akış ve karşılığı

| Kayıt A zamanı | Görülen davranış | FRIDAY karşılığı |
|---|---|---|
| 0–3,5 s | Alkış/uyandırma ve asistan ekranı | Mevcut yerel uyandırma ve manuel uykudan kısa ses darbesiyle uyanma korunur; FRIDAY uyku komutu düzeltildi |
| 4–7,5 s | Holo Desk'in kamera üzerine açılması | Alt çubuktaki küp simgesi / `Holo Masa’yı aç` aracı; kamera ayrı gerçek düğmeyle açılır |
| 8–10 s | Eller çevresindeki dairesel kontroller | Gerçek 21 işaretli el çıkarımı, avuçla birlikte hareket eden 6 düğme |
| 10–14 s | Yüzen panel ve 3D nesneyle etkileşim | Panel başlığını çimdikle sürükle; tek el döndür/taşı, iki el ölçekle |
| 14–17,233 s | Dosya/işlem paneli ve yazıcıya ilişkin konuşma | Gerçek dosya listesi ve OBJ işlemleri; **yazıcıya gönderme yok** |

Kayıt B aynı akışın farklı çekim ve oynatımını gösterir. Asistanın kullanıcı
bilgisayarındaki sesi, donanımı veya video sahibinin özel uygulaması taklit
edilmiş gibi sunulmaz. FRIDAY adı, mevcut yüz ve seçili konuşma motoru korunur.

## Kullanım

1. Alt çubuktaki **küp** simgesini aç. Ana uygulama, konuşma ve görev motoru sürer.
2. Kamera olmadan sol sürükleme döndürür; sağ sürükleme taşır; tekerlek ölçekler.
3. El ile kullanmak istersen **El takibini kur** düğmesine bas. İsteğe bağlı
   MediaPipe paketi ve Google'ın yaklaşık 7,8 MB modeli arka planda hazırlanır.
   İndirme SHA-256 ile doğrulanır. Kurulum kamerayı kendiliğinden açmaz.
4. **Kamerayı aç** düğmesine kendin bas. Tek el çimdikle tutar. İki elin de
   başparmak ve işaret parmağını birleştirip aralarını açmak büyütür. İki el
   ölçeklemesi menü seçimine göre önceliklidir. Döndür/Taşı seçimi alttadır.
5. Bir elin çimdik işaretini dairesel düğmeye getirerek paneli aç/kapat.
   Panel başlığını tutarak taşı. Takip kaybolursa tutuş bırakılır; geri gelen
   elin eski konumuna göre nesne bir anda sıçratılmaz.

**El kontrolünü duraklat** düğmesi kamerayı açmadan veya kapatmadan el
komutlarını durdurur; fareyle kullanım devam eder. Duraklatılmışken el çıkarımı
da atlanır. **Sürdür** sonrasında önce parmaklarını ayır; eski çimdik yeni bir
işlem gibi uygulanmaz. El menüleri kamera görüntüsünün kenarlarında da görünür
kalır. Menüyü tutan el kaybolur/bırakırsa kalan el kilitlenmez; ikinci çimdik
iki elle ölçeklemeye geçebilir.
Sesli durum sorgusu duraklatmayı ve parmakları ayırma bekleyişini de bildirir.

Dosyalar panelinde kendi seçtiğin klasörün en fazla 200 girdisi gösterilir.
Bir OBJ'ye çift tıklamak onu 3D görünümde açar; diğer dosyalar çalıştırılmaz,
yalnızca ad/boyut gösterilir. Nesneler panelinde çekirdek, küp, küre ve piramit
vardır. OBJ aç/kaydet gerçek dosya işlemleridir; materyal, betik ve dış dosyalar
çalıştırılmaz. İçe aktarım 2 MB / 10000 köşe / 10000 üçgen ile sınırlıdır.
Geçersiz dosya mevcut çalışan nesneyi değiştirmez. Kaydedilen OBJ modelin
geometrisidir; görünümdeki geçici kamera dönüşü dosyaya uygulanmaz.

Notlar yerel veri dizinindeki `holo-desk/notes.json` dosyasına atomik yazılır.
Kapanış ve güncellemede korunur. Bozuk veya sınırı aşan eski not dosyasına
yazılmaz. Widget paneli gerçek saat ve CPU/RAM değerlerini gösterir.

Sesli `holo_desk` aracı aç/kapat, görünümü sıfırla, hazır nesne ve gerçek durum
sorgusunu destekler. Kamera açma işlemi araç şemasında yoktur. Karmaşık 3D
nesneler Blender Stüdyosu ile yapılır. Model/araç hatası başarı gibi
bildirilmez. Bir UI sonucu zamanında alınmazsa `unverified` döner.

## Gizlilik ve yaşam döngüsü

- Kamera varsayılan kapalıdır. Açma yalnızca gerçek Qt düğmesindedir.
- El görüntüleri yerelde işlenir; LLM'e/servise gönderilmez veya kaydedilmez.
- Tek kamera işçisi ve tek son-kare kutusu vardır; gecikmiş kareler birikmez.
- Panel gizlenince, CORE'a dönünce veya uygulama kapanırken kamera durdurulur.
  Aygıtın bırakılması devam ediyorsa sesli araç bunu doğrulanmış gibi bildirmez.
- Fare/eller yalnızca Holo Masa'nın nesne ve panellerini yönetir. Sistem
  faresini, hesabı, mesajlaşmayı, dosya silmeyi veya yazıcıyı tetiklemez.
- Widget ve resim işlemleri Qt ana thread'indedir; kamera, model ve paket
  indirmesi işçi thread'indedir. Mevcut sağlayıcı ve anahtarlar değiştirilmez.

Model/paket kurulumu için ağ gerekir; kurulduktan sonra el takibi yereldir.
Yeni isteğe bağlı kurulumda OpenCV'nin 4.x aralığı korunur. Windows'ta zaten
yüklü bir OpenCV DLL'i kullanımdaysa paket kurulumu kilitlenebilir; hata
gösterilir. Kamerayı açmadan yeniden başlatıp kurulum denenmelidir.
Linux'ta MediaPipe için `libgles2` / `libegl1` gerekebilir. Kamera meşgulse veya
işletim sistemi izni yoksa hata gösterilir; fareyle kullanım sürer. Başka bir
uygulamayla aynı kameranın eşzamanlı paylaşılabileceği varsayılmaz.

## Doğrulama ve sınırlar

Kaynak kayıtların bütün karelerindeki gerçek MediaPipe çıkarımı (yerel
Python 3.13.5, MediaPipe 0.10.35, OpenCV 4.14.0, CPU):

| Kayıt | Kare | Tek el bulunan | İki el bulunan | Çimdik durumu | Çıkarım medyan / p95 |
|---|---:|---:|---:|---:|---:|
| A | 517 | 380 | 16 | 59 | 15,49 / 22,33 ms |
| B | 296 | 90 | 19 | 23 | 16,34 / 23,26 ms |

Bunlar etiketlenmiş doğruluk oranı değildir: her karede el görünmüyor ve
kayıtlar dışarıdan bir monitörü çekiyor. Gerçek webcam gecikmesi, karanlıkta
güvenilirlik veya kullanıcının donanım başarımı bu sayılardan çıkarılamaz.
Kayıtlar ve el işaretleri GitHub'a yüklenmedi; yalnızca bu toplamlar raporlandı.

Aynı yerel renderer denemesinde 20 kare ortalaması, nokta/fırça tekrar kullanımı
öncesi 37,27 ms, sonrası 20,80 ms idi. Bu koşu canlı kamera/LLM gecikmesi değildir.
Görünürken Qt çizim hedefi yaklaşık 30, kamera işçisi üst sınırı 24 kare/s'dir;
donanımın bunları sağlayacağı vaat edilmez. Büyük OBJ'ler daha yavaş olabilir.

`tests/test_holo_desk.py`: geometri, bozuk/güvensiz OBJ, çimdik, takip kaybı,
iki el ölçekleme, fareyle gerçek çizim değişimi, not kalıcılığı/bozuk dosya ve
kameranın varsayılan kapalı olması/gizlenince bırakılması test edilir.
Kamera yaşam döngüsü testindeki aygıt kontrollü sahte aygıttır; fiziksel test değildir.

`tools/verify_holo_desk.py --tracking` gerçek MediaPipe modeliyle Google'ın
örnek görselinde iki eli ve 21'er işareti bulur; yerel Qt panelini, nesne
dönüşünü, OBJ ve notları doğrular. Windows/Linux son sonuçları PR kabul
kaydındadır. **Fiziksel webcam, mikrofon/alkış ve uzun süreli kullanıcı
ergonomisi DOĞRULANMADI.** Bu çalışma yazıcı entegrasyonu içermez.

Kaynaklar: [Google Hand Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker),
[resmî örnek](https://github.com/google-ai-edge/mediapipe-samples/blob/main/examples/hand_landmarker/python/hand_landmarker.ipynb).
MediaPipe/model kaynaklarının kendi lisansları korunur; model ağırlıkları
depoya eklenmez, kullanıcının açık kurulum isteğiyle resmî kaynaktan indirilir.
