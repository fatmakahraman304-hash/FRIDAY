# Tedarik zinciri güvenliği

| Katman | Ne yapılıyor | Durum |
|---|---|---|
| Kaynak | Yalnız `main`'deki commit paketlenir; çalışma ağacı asla | UYGULANDI |
| Derleme | İki kez derleme + bayt karşılaştırma (yeniden üretilebilir) | UYGULANDI |
| Gizli tarama | Paketleyici anahtar/jeton desenleri ve özel dosyaları reddeder | UYGULANDI |
| İmza | Ed25519, kök → anahtar listesi → sürüm anahtarı → manifest | UYGULANDI (anahtarlar bootstrap bekliyor) |
| Provenance | GitHub OIDC attestation (`attest-build-provenance`, SHA sabit) | UYGULANDI, ilk çalıştırma bootstrap sonrası |
| SBOM | CycloneDX 1.5, yayınla birlikte | UYGULANDI |
| CI eylemleri | SHA sabit, en az yetki, imzalama korumalı ortamda | UYGULANDI |
| Python bağımlılıkları | Sürüm aralıkları; hash sabitleme yok | KISMEN |
| Kullanıcı kodu | Onay + işletim sistemi sandbox'ı | UYGULANDI (docs/eklenti-sandbox.md) |
| Android | Sertifika sürekliliği + (kök varsa) imzalı manifest ve sertifika sabitleme | KISMEN |
| Web (Pages) | HTTPS + hesap | UYGULANMADI (teknik sınır) |

## İlkeler
- Hiçbir indirme bağlantısı, GitHub hesabı, ZIP, CI çıktısı ya da kullanıcı onayı tek başına
  kriptografik doğrulamanın yerine geçmez.
- Güncellemeyle gelen anahtar kendini doğrulamak için güvenilir sayılmaz.
- Doğrulama yapılamıyorsa kurulum yapılmaz (kök kurulu bilgisayarlarda).
- Kök kurulmamış bilgisayarda geçiş sessiz değildir: her güncelleme "DOĞRULANMAMIŞ" diye işaretlenir ve
  otomatik kurulum yapılmaz.
- Paket kimliği `com.aether.alici` ve mevcut imzalar değiştirilmedi.
