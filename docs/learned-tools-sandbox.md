# Öğrenilen araçlar ve sandbox

FRIDAY'in "yeni yetenek öğrenme" özelliğiyle kod modelinin yazdığı her araç, kullanıcı
eklentileriyle **aynı** sandbox'ta çalışır (PR #324, `docs/eklenti-sandbox.md`). İkinci bir sandbox
yoktur. Çalışmadan önce iki koşul aranır: kullanıcının FRIDAY penceresinde tıklayarak verdiği onay ve
işletim sistemi düzeyinde yalıtım. Biri yoksa araç çalışmaz.

## Önceki durum (bu değişiklikten önce)

| Yol | Ne oluyordu | Risk |
| --- | --- | --- |
| `learn_new_skill` | Kod ajanı aracı FRIDAY'in kendi `plugins/` klasörüne yazıyordu; araç incelenmeden ve onaysız, yerleşik eklenti gibi FRIDAY sürecinde çalışıyordu | Modelin yazdığı kod anahtarlara, dosyalara ve belleğe tam erişiyordu; isteğe gizlenmiş talimat (prompt injection) zararlı kod yazdırabilirdi |
| Kod ajanının doğrulama adımı | Araç yazılırken testleri ve içe aktarma denetimi kullanıcı yetkisiyle çalışıyordu | Onaydan önce kod çalışıyordu |
| `plugin_loader` / `action_loader` | `plugins/` ya da `actions/` klasörüne konan her `.py` FRIDAY'in içinde içe aktarılıyordu | Oraya bırakılan herhangi bir dosya FRIDAY'in içinde çalışıyordu |
| `core/cloud.py` | `plugins/telegram_remote.py` varsa sunucu sürecinde yüklüyordu | Aynı |
| `code_helper` "build" | Modelin yazdığı program kullanıcı yetkisiyle alt süreçte çalıştırılıyordu | Anahtarlara ve dosyalara erişebiliyordu |

## Şimdiki mimari

```
kullanıcının isteği
   │
   ▼
learn_new_skill ──► learned.generate     kod modeli TEK dosya yazar; yalnız sandbox kılavuzunu görür.
   │                                     Dosya FRIDAY klasörüne yazılmaz, hiçbir şey çalıştırılmaz.
   ▼
learned.validate / analyze              çalıştırmadan okur: sözdizimi, PLUGIN + run, yalnız standart
   │                                     kütüphane, FRIDAY modülü yok, verilebilen izinler;
   │                                     sorun varsa model en çok 2 kez daha dener
   ▼
learned.install                         kullanıcı eklenti deposuna ONAYSIZ girer; kaynak, ajan,
   │                                     istek, sürüm, SHA-256 kaydı (<ad>.origin.json)
   ▼
FRIDAY penceresi: onay iletişim kutusu  yalnız bir kişinin "Onayla" tıklaması onaylar
   │                                     (konuşma modelinin onaylama yolu yoktur)
   ▼
core/sandbox (ortak motor)              ayrı süreç, izin denetimi, IPC doğrulaması, sınırlar,
                                        karantina, ortak denetim kaydı
```

FRIDAY'in kendi sürecinde artık yalnız FRIDAY'le gelen kod çalışır: `plugins/_shipped.txt` ve
`actions/_shipped.txt`. Listede olmayan bir dosya içe aktarılmaz. `plugins/` içindekiler, örneğin
sandbox öncesinde öğrenilmiş eski araçlar, kullanıcı deposuna **taşınır**, "eski öğrenilen araç" diye
işaretlenir ve onay bekler. Bir test bu listeleri depodaki dosyalarla eşit tutar.

## Tehdit modeli

**Saldırgan:** zararlı kod yazan model. Sebep ister bir hata olsun, ister kullanıcının isteğine ya da
okuduğu bir sayfaya gizlenmiş bir talimat. Saldırgan ayrıca kendi yazdığı açıklamayla kullanıcıyı
yanıltmaya çalışabilir.

| Saldırı | Savunma |
| --- | --- |
| Zararlı kod | İşletim sistemi sandbox'ı: dosya, ağ, süreç ve FRIDAY belleği yok (`docs/eklenti-sandbox.md`) |
| FRIDAY modüllerini içe aktarıp anahtar almak | Statik: FRIDAY modülü içe aktarma reddedilir. Çalışma anında: sandbox'ta FRIDAY klasörü yoktur, `import core` başarısız olur (test edildi) |
| Gizlenmiş davranış (`getattr`, `exec`, kodlanmış metin) | Statik analiz uyarır; uyarı sandbox'ın yerini tutmaz, asıl koruma çalışma anındaki yalıtımdır (sahte IPC testi statik denetimi bilerek atlatır) |
| Yanıltıcı açıklama | Pencere açıklamayı "yazanın iddiası, doğrulanmadı" diye gösterir; izinler ve riskler koddan çıkarılır |
| Kendini onaylatmak | Onay yalnız Qt penceresindeki tıklamayla verilir; `learn_new_skill` içinde `manager.approve` tek yerde ve yalnız kişinin "evet" cevabının içinde çağrılır (test edildi) |
| Onaydan sonra değişmek | Onay SHA-256'ya ve izinlere bağlı; değişen kod çalışmaz; güncelleme yeni sürümdür ve yeniden onay ister |
| Sandbox yokken çalışmak | Araç hiç üretilmez; üretilmişse reddedilir |

## İzin sistemi

Kullanıcı eklentileriyle aynıdır (`core/sandbox/permissions.py`, tek merkez):

- **Varsayılan:** yalnız hesap.
- **İstenebilenler:** `read` (klasör), `write` (klasör), `network` (HTTPS alan adı), `tools` (FRIDAY
  aracı), `limits` (bellek, işlemci, süre).
- **Hiç verilmeyenler:** komut çalıştırma, kamera, mikrofon, ekran, klavye/fare, pano. Bunları isteyen
  araç onaya sunulmaz. Bilgisayar kontrolü, kod ajanı, mesaj gönderme ve paket kurma gibi yetki
  büyüten araçlar da verilmez.
- **Analizin ek uyarıları:**
  - Araç bir kapıyı (`friday.http_get` gibi) izin istemeden kullanıyorsa uyarır.
  - Araç hem dosya okuyup hem internete çıkabiliyorsa "dosyalarını dışarı gönderebilir" diye uyarır.
  - FRIDAY araçlarını çağırabiliyorsa bunu belirtir.

## Onay penceresinde görünenler

Araç adı ve sürümü, yazan ajan, kullanıcının isteği, açıklama ("yazanın iddiası"), SHA-256, kod
özeti (satır, işlev, içe aktarma, kullandığı `friday.*` kapıları), istenen dosya/ağ/araç izinleri,
CPU/RAM/süre sınırları, statik analizin riskleri ve yalıtım durumu.

Pencere yalnız masaüstü FRIDAY'de açılır. Telefondan istenen öğrenme, araç yazıldıktan sonra
bilgisayardaki onayı bekler.

## Yaşam döngüsü

generate → inspect → validate → approve → sandbox → execute → monitor → stop / revoke / update / delete.
Güncelleme, aynı yetenek adı yeniden öğretildiğinde olur: sürüm artar, eski onay geçersizleşir.
Silme ve geri çekme Eklentiler ekranından yapılır. Bekleyen bir araç da oradan onaylanabilir.

## Kod yardımcısı ("build")

Modelin yazdığı Python programı artık aynı sandbox'ta, hiçbir izin verilmeden denenir. Dosya, internet
ya da başka program gerektiren kod orada tam çalışamaz; FRIDAY bunu söyler ve kodu kaydeder. Python
dışındaki diller kendiliğinden çalıştırılmaz. Kullanıcının açıkça "şu dosyayı çalıştır" dediği
`run` işlemi, kullanıcının kendi isteği olduğu için kullanıcı yetkisiyle çalışmaya devam eder.

## Kapsam dışı (bilerek)

- **Blender betikleri:** Blender'ın kendi sürecinde çalışır, FRIDAY'in değil. Blender'ın içinde ayrıca
  yalıtılmaları bu çalışmanın konusu değil.
- **Kod ajanının yazdığı projeler:** Kullanıcının kendi projesi için yazılan ve onun klasöründe test
  edilen projeler kullanıcının işidir; FRIDAY aracı değildir.

## Test sonuçları

`tests/test_learned_tools_sandbox.py` gerçek araçları gerçek yoldan çalıştırır: generate → validate →
install → approve → sandbox.

| # | Senaryo | Test |
| --- | --- | --- |
| 1 | FRIDAY belleğine erişemez | `test_cannot_reach_friday_memory` |
| 2 | API anahtarlarını okuyamaz | `test_cannot_read_api_keys` |
| 3 | İzin verilmeyen dosyaya erişemez; FRIDAY modüllerini içe aktaramaz | `test_cannot_read_unpermitted_files`, `test_cannot_import_fridays_own_modules`, `test_static_import_of_friday_is_rejected_before_anyone_sees_it` |
| 4 | İzin verilmeyen ağ bağlantısı kuramaz | `test_cannot_open_unpermitted_network` |
| 5 | Yetkisiz FRIDAY aracını çağıramaz | `test_cannot_call_unauthorised_friday_tools` |
| 6 | Alt süreç oluşturamaz | `test_cannot_start_a_process` |
| 7 | Kaynak sınırlarını aşamaz | `test_resource_limits_hold` |
| 8 | Çökünce FRIDAY çalışmaya devam eder | `test_a_crash_leaves_friday_running` |
| 9 | Onay geri çekilince durur | `test_revoking_approval_stops_it` |
| 10 | Kod değişince eski onay geçersiz | `test_changed_code_voids_the_approval_and_an_update_needs_a_new_one` |
| 11 | Sandbox yokken reddedilir | `test_without_a_sandbox_it_is_refused` |
| 12 | Sahte IPC kabul edilmez | `test_fake_ipc_is_not_accepted` |
| + | Onaysız araç hiç başlamaz; kişi karar verir; pencere yoksa bekler; model onaylayamaz; FRIDAY'le gelmeyen dosya yüklenmez ve taşınır | `test_unapproved_tool_never_runs`, `LearnFlow`, `OnlyShippedCodeRunsInFriday` |

| Ortam | Sonuç |
| --- | --- |
| Linux (yerel) | 22/22 geçti; bütün FRIDAY takımı geçti (1871) |
| GitHub Actions ubuntu-latest | 63/63 geçti (sandbox + onay + öğrenilen araç + öğrenme akışı testleri), atlanan yok |
| GitHub Actions windows-latest | 63/63 geçti, atlanan yok (AppContainer + Job Object) |
| macOS | Önceki politika geçerli: doğrulanana kadar kapalı (fail-closed) |

## Platform desteği

Kullanıcı eklentileriyle aynıdır: Linux'ta bubblewrap + seccomp, Windows'ta AppContainer + Job
Object, macOS'ta kapalı.

## Performans

| Ölçüm | Değer |
| --- | --- |
| Statik doğrulama + analiz (300 satır) | 4 ms |
| Sandbox açılışı / çağrısı | Linux 77–82 ms / 1–3 ms · Windows 248–349 ms / 1,5–1,9 ms (`tools/measure_sandbox.py`, CI ve yerel) |
| Üretim | Kod modelinin yanıt süresi kadar (birkaç saniye); onaya kadar hiçbir şey çalışmaz |

## Geri alma

Değişiklik tek bir PR'dır, "Revert" ile geri alınır. Geri alınınca öğrenilen araçlar yeniden FRIDAY
sürecinde, onaysız çalışır; bu yüzden önerilmez. Deposuna taşınmış eski araçlar
`<ad>.origin.json` içindeki `moved_from` yoluyla yerlerine geri konabilir.
