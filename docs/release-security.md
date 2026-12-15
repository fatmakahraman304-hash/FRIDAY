# Yayın güvenliği

## Kaynak yayını (`.github/workflows/release-sign.yml`)

1. **build** (yetki: yalnız okuma, gizli yok): `main`'deki tam commit iki kez paketlenir ve bayt bayt
   karşılaştırılır (yeniden üretilebilir derleme). Paketleyici bağlantı/alt modül, özel dosya ve anahtar
   benzeri içerik bulursa durur (gizli tarama). SBOM (CycloneDX 1.5, `tools/sbom.py`) üretilir.
2. **sign** (ortam `friday-release`, yalnız `main`'e push, yalnız `FRIDAY_RELEASE_SIGNING=on`):
   manifest v2 imzalanır, yayınlanmadan önce istemcinin yaptığı kontrolle doğrulanır, GitHub OIDC ile
   provenance attestation üretilir, sonra `friday-source-<commit>` yayını oluşturulur:
   `friday-source.zip`, `friday-release.signed.json`, `friday-keyring.json`, `friday-sbom.json`.

Pull request'ler imzalama işine ulaşamaz: iş akışı `pull_request` ile tetiklenmez ve imza işi
korumalı ortamdadır.

## Manifest v2 alanları

`format, product, channel, version, release_id, source_commit, platform, architecture,
min_supported_version, security_version, artifact{name,size,sha256}, dependencies_sha256, key_id,
timestamp, expires, recovery?, security?` — bilinmeyen alan reddedilir. Sürüm = `main`'deki commit sayısı.

## Alıcı APK

`android-receiver.yml` imza işi (elle, onaylı) APK'yı Android anahtarıyla imzalar; `FRIDAY_RELEASE_KEY`
varsa ayrıca `friday-alici.signed.json` (sertifika parmak izi dahil) yayınlar.

## İş akışı sertleştirmesi

- Tüm `uses:` satırları commit SHA'sına sabit (yorumda sürüm etiketi). Test: `test_40`.
- Her iş akışında `permissions:` (öntanım `contents: read`). Test: `test_41`.
- `checkout` adımları `persist-credentials: false` (yeni iş akışlarında).
- Yazma yetkisi yalnız korumalı ortamdaki yayın işlerinde.

SHA güncellemek için: `git ls-remote https://github.com/<eylem>.git refs/tags/<etiket>` ile yeni commit'i
alın, satırı ve yorumu birlikte değiştirin.
