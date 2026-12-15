# Yayıncı anahtarları

Bu belgede hiçbir gizli anahtar, parola ya da gizli değer yoktur ve olmamalıdır.

## Anahtarlar

| Anahtar | Nerede | Ne imzalar | Kaybolursa / çalınırsa |
|---|---|---|---|
| Kök (root) | Sahibin bilgisayarı dışında, parolalı dosya (USB + ikinci yedek) | Yalnız anahtar listesini | Yedekten; çalınırsa: docs/update-recovery.md "kök ele geçirildi" |
| Sürüm (release) | GitHub `friday-release` ortamının `FRIDAY_RELEASE_KEY` gizlisi | Yalnız sürüm manifestlerini | İptal + yeni anahtar (aşağıda) |

Anahtar kimliği (`key_id`): açık anahtarın `sha256("friday-key\n" + 32 bayt)` değerinin ilk 24 hanesi.
Parmak izi: açık anahtarın SHA-256'sı (64 hane) — bilgisayarlara kök kaydederken bu kullanılır.

## İlk kurulum (bootstrap) — sahip yapar

FRIDAY ya da Claude bu adımları sizin yerinize yapmaz; özel anahtarlar sohbetten geçmez.

1. Kendi bilgisayarınızda, depo **dışında** bir klasörle:
   `python tools/publisher_keys.py init --out D:\friday-anahtarlar`
   Kök parolası sorulur (en az 12 karakter). Çıktı: kök açık anahtarı ve **parmak izi**.
2. `friday-keyring.json` dosyasını depoda `security/friday-keyring.json` olarak commit edin (imzalı, gizli değil).
3. GitHub → Settings → Environments → `friday-release` ortamını oluşturun (gerekli onaylayıcı: siz).
   Gizli: `FRIDAY_RELEASE_KEY` = `release-1.key.pem` dosyasının içeriği. Sonra o dosyayı silin.
   Alıcı APK manifesti için aynı gizliyi `android-release` ortamına da ekleyin.
4. Depo değişkeni `FRIDAY_RELEASE_SIGNING` = `on`. Bundan sonra `main`'e her birleşmede imzalı yayın çıkar.
5. Her FRIDAY bilgisayarında (parmak izini siz söyleyin, indirilen bir dosyadan okumayın):
   `python tools/publisher_keys.py enroll-root --public <kök açık anahtar> --fingerprint <parmak izi>`
   Bundan sonra o bilgisayar imzasız ya da doğrulanamayan güncellemeyi **kurmaz**.

Sıra önemli: bilgisayara kök kaydetmeden önce en az bir imzalı yayın çıkmış olsun, yoksa güncellemeler
(doğru biçimde) durur.

## Sürüm anahtarını döndürme

```
python tools/publisher_keys.py release-key --out D:\friday-anahtarlar\release-2.key.pem
python tools/publisher_keys.py keyring --root-key D:\friday-anahtarlar\root-1.key.pem \
   --previous security\friday-keyring.json --add-release <yeni açık anahtar> \
   [--revoke <eski key_id>] --out security\friday-keyring.json
```
Yeni anahtar listesini commit edin, `FRIDAY_RELEASE_KEY` gizlisini değiştirin. İstemciler yeni listeyi
gördüğünde sürümünü kaydeder; eski liste bir daha kabul edilmez (iptaller geri alınamaz).

## Kök anahtarı döndürme

Yeni kök oluşturun, eski kökle imzalı listeye `--next-root <yeni kök açık anahtarı>` ekleyin. İstemci bu
listeyi kabul ettiği anda kökü yenisiyle değiştirir; sonraki listeler yeni kökle imzalanmalıdır.

## En düşük güvenli sürüm

Güvensiz bir sürüm çıktıysa: `keyring ... --min-secure-version <N>`. N'den eski sürümler — kurtarma
manifestiyle bile — kurulmaz.

## Süreler

Anahtar listesi 365 gün, sürüm anahtarı 400 gün, kaynak manifesti 30 gün, Alıcı manifesti 3650 gün
(öntanımlar). Süresi dolan liste yenilenmezse güncellemeler durur — kasıtlı (fail closed).
