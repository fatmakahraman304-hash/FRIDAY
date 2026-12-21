# Kararlar ve kullanıcıya kalan sorular

## Verilen kararlar

- **PR'lar elle açılacak.** Bu ortamdaki GitHub anahtarı geçersiz; dallar gönderilebiliyor ama PR
  açılamıyor. Her dal için hazır "compare" bağlantısı ILERLEME.md'de.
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

## Kullanıcıya sorular

- (şimdilik yok)
