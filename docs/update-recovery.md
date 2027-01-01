# Güncelleme kurtarma

## Yarım kalan güncelleme
Açılışta `core/startup_guard.py` kilit günlüğünü doğrular, yedeklerden geri yükler ve temiz süreçle
yeniden başlar. Doğrulanamazsa açılış durur; kilidi silmeyin:
`python -m core.app_updater --recover` (FRIDAY kapalıyken).

## Yeni sürüm sorunlu — yerel geri dönüş
ZIP kurulumu: `python -m core.app_updater --rollback` (son yedeği geri yükler).
Git kurulumu: `friday-backup/<zaman>` dalına dönülebilir.
Not: bu bilgisayar o sürümü "kuruldu" olarak hatırlar; aynı sürüm tekrar kurulmaz, bir sonraki sürüm
ya da kökle imzalı kurtarma manifesti gerekir.

## Kurtarma manifesti (yayıncı tarafı, eski sürüme bilinçli dönüş)
Tek izinli sürüm düşürme yolu; **kök anahtarla** imzalanır, sürüm anahtarıyla imzalanamaz:
```
python tools/publisher_keys.py sign-recovery --key <kök anahtar dosyası> --artifact friday-source.zip \
   --version <eski sürüm> --commit <eski commit> --out friday-release.signed.json
```
`min_secure_version` altına kurtarma bile yapılamaz.

## Sürüm anahtarı ele geçirildi
1. Yeni sürüm anahtarı oluşturun; kökle yeni anahtar listesi imzalayın: eskiyi `--revoke`, kötü
   sürümler çıktıysa `--min-secure-version` yükseltin. 2. Listeyi commit edin, gizliyi değiştirin.
3. İstemciler yeni listeyi ilk gördüklerinde eski anahtar kalıcı olarak geçersiz olur.

## Kök anahtar ele geçirildi
Yedek kökünüz varsa: yedekle imzalı, `--next-root` ile yeni kök bildiren liste. Yoksa: her bilgisayarda
güven deposunu (kullanıcı klasöründeki `FRIDAY\.sistem\guncelleme-guven\roots.json` ve `state.json`) sahip olarak elle
silip yeni kökü `enroll-root` ile kaydedin. Bu elle ve bilinçli yapılmalıdır; FRIDAY bunu kendiliğinden yapmaz.

## Durum dosyası kayboldu
`state.json` silinirse FRIDAY güncellemeyi durdurur (eski sürüme düşürme koruması sessizce
sıfırlanmasın diye). Onarım: `python tools/publisher_keys.py repair-state --installed-version <kurulu sürüm>`.

## Güven deposu bozuldu
FRIDAY güncellemeyi durdurur ("güven deposu bozuk"). Dosyayı sahip olarak inceleyin; gerekirse silip kökü
yeniden kaydedin. Kayıtlar: `update_security.jsonl`.
