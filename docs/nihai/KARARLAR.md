# Kararlar ve kullanıcıya kalan sorular

## Verilen kararlar

- **PR'lar açıldı** (#372–#388), hiçbiri birleştirilmedi. Üst üste açılan dalların ara test koşuları, sıra
  birleşik dala gelsin diye iptal edildi; sonradan yeniden başlatıldı.
- **Blender'a işletim sistemi kum havuzu uygulanmadı.** Blender'ın ekran kartı sürücülerine ve kendi
  kurulumuna erişmesi gerekiyor; AppContainer bunu kırar. Bunun yerine: betik izin listesi, dosya yolu
  sınırı ve anahtarsız ortam (docs/security-blender.md).
- **OUT klasörü** artık yalnız kendi içine yazabilen bir yol: modelin rapor/not dosyası yazması
  bozulmadı, ama dışarıya yazamaz.
- **Kaldırılan modüller** (re, time, string, enum, dataclasses, decimal, fractions): Blender
  betiklerinde gerekmiyordu; mevcut villa/bina/iç mekân testleri bunlarsız geçti.

- **Kurulum bağlantısı kısa ömürlü değil.** Tek kullanımlık eşleştirme (bağlantı yerine bilgisayarın
  kısa süreli kod vermesi) ayrı bir sunucu ya da bilgisayarın açık olmasını gerektiriyor; şimdilik
  bağlantı aynı kaldı ama artık onaysız hiçbir şey değiştirmiyor ve hesap adını gösteriyor.
- **Eski gelen kutusu dosyası (inbox-*.json)** okunuyor ama hiçbir tarafça boşaltılmıyor; 2027-03-01'den
  sonra kaldırılacak. Projeksiyon alıcısı APK'sı 6.3'e çıktı (Java derlemesi bu ortamda denenemedi —
  Android SDK yok; GitHub'daki APK iş akışı derleyecek).
- **Para kararında yanlış alarm tercihi.** Ödeme sayfasında ne yapacağı belli olmayan her tıklama/Enter
  "para" sayılıyor; birkaç gereksiz soru, bir sorulmadan ödeme yapılmasından iyidir.

- **Ortak hafıza kendiliğinden şifrelenmez.** "Ortak hafızayı şifrele" denince yeni bir gist'e geçer, eskisi yedek
  olarak kalır. Sonrasında telefonlar ve projeksiyon yeni QR'ı bir kez okutmalı. Alıcı uygulaması 6.4
  GitHub'da derlendi, cihaza kurulmadı.
- **Döndürme binanın orta noktası çevresinde yapılır; arsa, yol ve kuzey yerinde kalır.** 90'ın katı olmayan açıda
  oda ölçüleri bozulmasın diye bina kendi eksenlerinde kalır, arsa ve kuzey ters yönde döner: sonuç aynıdır.
  "Girişi güneye çevir" en yakın çeyrek dönüşü seçer, sapma varsa söyler.
- **Bina değişikliğinde "kendi kendine güzelleştirme" kapatıldı.** FRIDAY sonuca bakıp puan verir ama söylenmeyeni
  değiştirmez. Yeni bina kurarken eskisi gibi düzeltmeye devam eder.

- **Denemeler kullanıcının verisine dokunmaz.** Ayrı süreçte, FRIDAY'ın geçici kopyasında, internet kapalıyken çalışır.
- **pynvml adı kaldı.** nvidia-ml-py yapılmıştı; geri alındı, çünkü paket adı değişince laptoptaki sürüm güncellemeyi reddediyor. pandas ve pydub artık gerekmiyor.

## Kullanıcıya sorular

- **383 eski dal silinsin mi?** Bugünkü main ile ortak geçmişleri yok, birleştirilemezler (DALLAR.md). Silmek geri alınamaz;
  siz söylemeden silinmez.

- Ortak hafıza şifrelenip bütün cihazlar yeni QR ile bağlandıktan sonra **eski, şifresiz gist silinsin mi?**
  (Silme kalıcıdır; siz söylemeden silinmez.)
