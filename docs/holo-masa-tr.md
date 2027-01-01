# FRIDAY Holo Masa

## Masaya ne istersen gelir

Yukarıdaki alana yaz ya da söyle: “masaya bir motosiklet getir”, “insan kalbini göster”, “saç kurutma
makinesinin içini parça parça getir”. FRIDAY sırayla şunları dener; hangisiyle bulduğunu sağdaki kaynakta yazar:

1. **Hazır modeller** (internetsiz): turbofan uçak motoru, dört silindirli motor, modern villa, kol saati
   mekanizması, güneş sistemi, çekirdek. Daha önce gelen her model de rafta kalır (son 60), internetsiz açılır.
2. **Açık kütüphaneler**: Sketchfab araması, Objaverse (Sketchfab'ın açık kopyası, anahtar istemez) ve Poly Haven.
   Bulunanların resmine bakılır, isteğe en uygun olanı iner; ötekiler sağ altta küçük resim olarak durur
   (“başkasını getir”). Ücretsiz **Sketchfab anahtarı** (Anahtarlar menüsü) eklenirse çok daha fazla model açılır.
3. **Sıfırdan üretme**: önce resmi, sonra resimden 3D modeli yapılır (birkaç dakika sürer).
   Dışı gerçekçidir; içi ve ölçüsü gerçek değildir.
4. **Parça parça çizim**: yapay zekâ nesneyi adlı parçalardan kurar. İç yapı, mekanizma, “nasıl çalışır” gibi
   isteklerde ilk bu yol denenir. Ölçüler yaklaşıktır.

Kendi dosyan: **Dosya aç**, dosyayı masaya sürükle ya da “şu dosyayı masaya koy”. GLB, glTF, OBJ, STL, PLY, FBX,
DAE, 3MF, BLEND (Blender kuruluysa), DXF plan (katmanları ayrı ayrı kalkar) ve resim açılır. DWG, SKP, RVT ve IFC
doğrudan açılmaz; ne olarak kaydetmen gerektiğini söyler. “Blender'daki projeyi masaya koy” son projeyi getirir.

## Gerçek parçaları bulma

İnternetten ya da yapay zekâdan gelen birçok model tek bir kabuktur. **Gerçek parçalarını bul** düğmesi (ya da
“parçalarını bul”, “6 parçaya ayır”) modeli **kendi bilgisayarında**, şekline bakarak böler: ayrı gövdeler (plaka, vida, tekerlek)
olduğu gibi ayrılır, tek gövde inceldiği ve içe katlandığı yerden kesilir (omuz, boyun, sandalye ayağı). Anahtar, internet ve süre
istemez; saniyeler sürer. Yüzeyde yalnız renk değişiyorsa orada sınır göremez. Şekilden hiç parça çıkmazsa Hugging Face'teki
SegviGen'e sorulur (01.01.2027'de sahibi kapatmıştı). Dokular, renkler ve ölçü aynen kalır, bölünmemiş hali rafta durur. Ardından parçalara bakılıp
adları ve ne işe yaradıkları yazılır; tanınmayan parça “Parça 7” olarak kalır, ad uydurulmaz.

“Parçalı bir masa lambası üret” dersen PartCrafter modeli baştan ayrı ve bütün parçalar halinde (2-16) üretir. Dokusu
yoktur; malzemeyi FRIDAY parçayı tanıyınca seçer. PartCrafter kapalıysa model bütün üretilir, parçalarına FRIDAY ayırır.

**Anahtar isteğe bağlıdır.** Anahtarsız günde 2 dakika, ücretsiz anahtarla 5 dakika ekran kartı süresi vardır. Anahtar bozulursa
FRIDAY anahtarsız devam eder. Almak için: huggingface.co/settings/tokens → Create new token → tür **Read**. FRIDAY kaydetmeden önce Hugging Face'e
sorar: “Anahtar çalışıyor (hesap: …)” ya da neden çalışmadığını yazar. Üretim olmazsa da nedeni ayrı söylenir: anahtar
mı, dolan günlük süre mi, kapalı Space mi.

Hugging Face motorları günlük ücretsiz ekran kartı süresini harcar; süre dolunca söylenir.
Tencent'in **Hunyuan3D** motorları yalnız Anahtarlar menüsünden izin verirsen kullanılır: lisansı AB, Birleşik Krallık
ve Güney Kore'de geçerli değildir. Kemikli (yürüyen, dans eden) karakter bölününce durduğu hâliyle kalır, hareketi olmaz.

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

## Atölye: önce masada yap ve dene, sonra gerçeğini üret

Sol üstteki **Atölye** düğmesi ya da söz. Sırası: tarif et → kurdur → dene → değiştir → Mark olarak sakla → üretim dosyalarını al.

- **Robotlar kursun** (“montajını göster”): üç robot kol parçaları sırayla üretip yerine koyar; kabuk, içindekilerden sonra takılır.
- **Yük** (“80 kilo taşır mı”, “en çok ne taşır”): üstüne o ağırlıkta gerçek boyda bir çelik kütle konur. Model ısı haritasına döner:
  mavi rahat, kırmızı kırılır. Sürgüyü oynattıkça sonuç hemen değişir. Bir parça seçiliyse yük onun üstüne konur.
- **Yere bırak** (“1,5 metreden düşse”) ve **Devir** (“devrilir mi”): kırılan parçaları, dayandığı yüksekliği, kaç derecede devrildiğini söyler.
- **Mark 1, 2, 3…** (“bunu Mark olarak sakla”, “Mark 2'ye dön”): her sürüm ağırlığı ve deneme sonucuyla durur.
- **Üretim dosyalarını hazırla**: her parça ayrı STL (milimetre) ve malzemesi, ağırlığı, nasıl yapılacağı yazan bir liste; `Resimler` içinde yeni klasör.
- **Parçayı fırlat**: “Parça tut” ile (fare ya da çimdik) tutup hızla bırakırsan masadan atılır; listeden Göster ile geri gelir.

Hesap gerçektir ama kabadır: model küçük küplere bölünür, kuvvetler sonlu eleman yöntemiyle çözülür (`web/holo/strength.js`; ders kitabı
formülleriyle karşılaştırılır). Parçalar birbirine kaynamış sayılır; vida, yapıştırıcı, burkulma ve yorulma yoktur. Düşmede bütün darbeyi
nesnenin kendisi alır, zemin sert sayılır. Malzeme değerleri sıradan cinslerinindir. Yalnız parça parça çizilmiş ve gerçek boyu belli modelde çalışır.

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
hafifler. Yalnız bir şey hareket ederken çizer; dururken bilgisayarı hiç yormaz. Kartsız çizerken hareket sırasında
bulanık, durunca keskindir. Sayfanın internete ve FRIDAY'in dosyalarına erişimi yoktur; yalnız masaya konan modeli okur.

Sayfa FRIDAY'in yanında, kendi sürecinde çalışır (`gui/holo_page.py`); çökerse FRIDAY'e bir şey olmaz. Üç çizim yolu
vardır: ekran kartıyla, kartsız, en sonda da kartsız ve penceresiz. Biri çökünce masa ötekiyle kendiliğinden açılır,
son model geri konur, tutan yol bir hafta hatırlanır. **Anahtarlar → 3D görüntüyü yeniden başlat** ilk yoldan başlatır.

three.js demetini yenilemek: `npm i three three-mesh-bvh three-bvh-csg esbuild`, sonra
`npx esbuild web/holo/bundle-entry.txt --loader:.txt=js --bundle --minify --format=iife --global-name=THREE --target=chrome100 --legal-comments=inline --outfile=web/holo/three.bundle.js`.

## El takibi ve notlar

1. **El takibini kur**: isteğe bağlı MediaPipe paketi ve Google'ın 7,8 MB'lık el modeli arka planda iner, SHA-256 ile
   doğrulanır. Kamerayı açmaz.
2. **Kamerayı aç**: kamerayı yalnız bu düğme açar; ses komutu açamaz. Tek el çimdikle tutar, iki el büyütür.
3. **El kontrolünü duraklat**: kameraya dokunmadan el komutlarını durdurur. Sürdürünce önce parmaklarını ayır; eski
   çimdik yeni bir işlem sayılmaz.

El görüntüleri bilgisayarda işlenir, kaydedilmez ve gönderilmez. Masadan çıkınca kamera durur. Notlar yerel veri
dizinindeki `holo-desk/notes.json` dosyasına yazılır; okunamayan not dosyasının üzerine yazılmaz.

## Denemeler

- `tests/test_holo_desk.py`, `tests/test_holo_table.py`: el takibi, notlar, kamera, çökünce öteki yola geçme.
- `tools/verify_holo_stage.py`: masanın tamamı gerçek pencerede; sayfa süreci bilerek öldürülür ve geri gelmesi beklenir.
- `tools/verify_holo_desk.py`: Google'ın örnek resminde gerçek el tanıma. Gerçek kamera denenmez.

Kaynaklar: [Google Hand Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker).
Model depoya eklenmez, kurulumda resmî kaynaktan iner.
