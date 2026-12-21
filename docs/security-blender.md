# Blender'da model yazısı betikler — ne korunuyor, ne kalıyor

FRIDAY, Blender'a modelin yazdığı Python betiklerini gönderir. Modelin önüne web sayfası ya da belge
metni gelebildiği için bu betikler güvenilir sayılmaz.

## Koruma (plugins/_blender_guard.py)

- **İzin listesi.** Yalnız modelleme modülleri (bpy, bmesh, mathutils, math, random, colorsys,
  itertools, functools, collections, statistics, copy, json, typing) ve her birinin tek tek
  sayılmış üyeleri kullanılabilir.
- Bir modül yalnız `modül.ad` biçiminde kullanılabilir: değişkene alınamaz, başka yere verilemez,
  alt modül takma adıyla içe aktarılamaz. Böylece her kullanım betiğin kendisinde okunur.
- Alt çizgiyle başlayan hiçbir özellik ve yorumlayıcının çerçeve/kod nesneleri kullanılamaz.
- Blender işlemleri yalnız modelleme kategorilerinden; Python çalıştıran, eklenti kuran, dosya
  bağlayan, kaydeden ya da kapatan işlemler kapalı. Tercihlerdeki betik klasörleri, sürücüler
  (driver) ve metin modülleri de kapalı.
- **Dosya yolları.** Betiğin Blender'a verdiği her yol (`filepath=`, `directory=`, `images.load(...)`,
  `.filepath = …`, File Output düğümünün `base_path`'i …) çalışırken denetlenir. FRIDAY'ın Blender
  klasörü (`~/FRIDAY/Blender`) ve o işin kendi klasörü dışındaki yollar reddedilir.

## Arka plandaki Blender işi

`blender_studio.blender_env()` ile başlar: kullanıcının ortam değişkenlerinden anahtar, token, şifre
gibi görünenler çıkarılır. Koruma bir gün aşılsa bile işlemin içinde FRIDAY'ın anahtarları bulunmaz.
FRIDAY'ın açtığı canlı Blender penceresi de aynı temiz ortamla açılır.

İşletim sistemi düzeyinde kum havuzu (core/sandbox, Windows AppContainer) Blender'a uygulanmadı:
Blender'ın kendi kurulum klasörüne, ekran kartı sürücülerine ve kullanıcının dosyalarına erişmesi
gerekiyor. Bu yüzden koruma bir **kum havuzu değildir**.

## Kalan risk (dürüst sınır)

- Koruma betiği çalıştırmadan okur. Python'un ya da Blender API'sinin bilinmeyen bir köşesinden yeni
  bir kaçış bulunursa betik kullanıcının haklarıyla çalışır.
- **Canlı Blender oturumu** kullanıcının kendi programıdır. Kullanıcı Blender'ı kendisi açtıysa
  ortamındaki değişkenler ve tercihleri olduğu gibi kalır; FRIDAY bunları değiştiremez.
- Aynı kullanıcı hesabında zaten çalışan zararlı yazılıma karşı bu koruma bir şey yapamaz.
