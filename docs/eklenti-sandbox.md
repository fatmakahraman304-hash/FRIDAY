# FRIDAY eklenti yalıtımı (sandbox)

Kullanıcının kurduğu her Python eklentisi FRIDAY'in dışında, işletim sisteminin yalıttığı ayrı bir
süreçte çalışır. Kullanıcı onaylamış olsa bile kötü niyetli bir eklenti FRIDAY'in sürecine,
anahtarlarına, izin verilmemiş dosyalara, ağa ya da başka süreçlere ulaşamaz. Bu iddia
`tests/test_plugin_sandbox.py` ile her platformda gerçek eklentiler çalıştırılarak sınanır.
CI'da yalıtım kurulamazsa testler başarısız sayılır, atlanmaz.

## Kapsam

| Kod | Nerede çalışır | Neden |
| --- | --- | --- |
| Kullanıcı eklentileri (`~/.friday/user_plugins/*.py`) | **Sandbox** | Üçüncü taraf kodu; tehdit modelinin konusu |
| Yerleşik eklentiler (`plugins/*.py`, 67 adet) | FRIDAY süreci | FRIDAY'in kendi kodu: Qt, dosya, donanım erişimi gerekir; uygulamayla birlikte güncellenir |
| "Yeni yetenek öğrenme" ile yazılan araçlar | FRIDAY süreci (`plugins/`) | **Bilinen risk**, aşağıda "Bilinen sınırlar" bölümünde |

## Mimari

```
FRIDAY süreci                                   Yalıtılmış süreç (eklenti başına bir tane)
┌───────────────────────────────┐   boru (pipe)  ┌────────────────────────────────────┐
│ plugin_loader                 │  JSON satırlar │ worker.py (yalnız standart kütüphane)│
│  └ eklentiyi ÇALIŞTIRMADAN    │ ─────────────▶ │  ├ eklenti kaynağı borudan gelir     │
│    okur (ast), kaydeder       │                │  ├ Linux'ta seccomp kurar            │
│ sandbox.manager (yaşam döngüsü│ ◀───────────── │  └ `friday` nesnesi: tek dış kapı    │
│ sandbox.host  (doğrulama,     │   her mesaj    │       read_text, list_dir,           │
│   sınırlar, karantina, kayıt) │   doğrulanır   │       write_text, http_get,          │
│ sandbox.permissions (izinler) │                │       call_tool, show, log           │
│ Broker: işi FRIDAY yapar      │                │                                      │
└───────────────────────────────┘                └────────────────────────────────────┘
```

Eklenti dosya, soket, anahtar ya da tanıtıcı tutmaz. İzin verilen her işi FRIDAY'den ister; FRIDAY
izni denetler, işi kendi koduyla yapar ve yalnız sonucu geri yollar.

## Tehdit modeli

**Korunanlar:** API anahtarları ve ayarlar (`config/api_keys.json`), hafıza ve veri klasörü,
Chrome profili ve Google oturumu, SSH/GPG/bulut anahtarları, kullanıcının dosyaları, FRIDAY'in
belleği ve süreci, yerel ağ, diğer cihazlar.

**Saldırgan:** Kullanıcının onayladığı ama kötü niyetli (ya da sonradan değişmiş) bir eklenti.
Python'da her şeyi yapabilir: `ctypes`, `os`, `socket`, ham sistem çağrıları.

| Saldırı | Savunma | Kanıt (test) |
| --- | --- | --- |
| İzinsiz dosya okuma | Linux: dosya sisteminde yalnız sistem kütüphaneleri ve Python standart kütüphanesi (salt okunur) · Windows: AppContainer (kullanıcı dosyalarına erişim yok) · macOS: deny-default profil | `test_cannot_read_a_file_it_was_not_given` |
| FRIDAY'in gizli bilgileri | Ortam değişkenleri boş; FRIDAY klasörü ve gizli klasörler izin olarak bile verilemez; broker her yolu gizli yerlere karşı denetler | `test_gets_no_secret_from_friday`, `test_secret_folders_cannot_even_be_granted` |
| FRIDAY belleğini okuma | Ayrı süreç + PID ad alanı (Linux), AppContainer (Windows); `/proc/<pid>/mem`, `OpenProcess` ve sinyal reddedilir | `test_cannot_reach_friday_process_memory` |
| Kendi ağ bağlantısı | Linux: ağ ad alanında ağ aygıtı yok + seccomp `socket` yasak · Windows: AppContainer'a hiçbir yetenek verilmez (internetClient yok) · macOS: `deny network*` | `test_no_network_of_its_own` |
| FRIDAY üzerinden yerel ağa ulaşma (SSRF) | Yalnız izinli alan adları, yalnız HTTPS/443; adres çözülür, özel/yerel/bulut meta veri IP'leri reddedilir, yönlendirme izlenmez | `test_fetches_only_granted_hosts_and_never_the_local_network` |
| Alt süreç başlatma | Linux: seccomp `execve/fork/vfork/clone(süreç)` yasak · Windows: Job Object en çok 1 süreç + çekirdek alt süreç politikası · macOS: `deny process-fork` | `test_cannot_start_a_process` |
| Kaynak tüketme | Bellek, işlemci, süre, dosya boyutu, istek sayısı sınırı (bkz. Kaynak sınırları) | `test_memory_limit_…`, `test_time_limit_…`, `test_request_count_limit` |
| Çökme ile FRIDAY'i düşürme | Çökme yalnız eklenti sürecini bitirir; çağrı hata metni döner, sonraki çağrıda süreç yeniden başlar | `test_a_crash_is_a_failed_call_not_a_dead_friday` |
| Sahte / bozuk / tekrar mesaj | Kesin şema (fazladan alan da ihlal), oturum anahtarı, birer artan sıra numarası, çağrı kimliği eşleşmesi, satır boyutu sınırı; ihlal → durdurma + karantina | `test_forged_or_broken_messages_stop_and_quarantine_it` |
| Onay geri çekilince çalışmaya devam | Geri çekme süreci anında öldürür; her çağrıda onay yeniden denetlenir | `test_revoked_approval_stops_it_at_once` |
| Kod/izin değişikliğiyle sessiz yükseltme | Onay kaynağın SHA-256'sına ve izinlere bağlı; değişince yeniden onay | `test_changed_code_or_permissions_need_new_approval` |
| Başka eklentiyi zincirleme çağırma | Kullanıcı eklentisi başka kullanıcı eklentisini çağıramaz; yetki veren araçlar (bilgisayar kontrolü, kod ajanı, mesaj gönderme, paket kurma…) hiç verilemez | `test_granted_tool_only`, `test_unsupported_permissions_cannot_be_approved` |
| FRIDAY'in içinde içe aktarma yan etkisi | Yükleyici eklentiyi çalıştırmadan okur (`ast.literal_eval`) | `test_loader_never_runs_user_code_in_friday` |
| Sandbox yokken çalışma | Yalıtım denetimi gerçekten bir sandbox başlatarak yapılır; olmazsa eklenti başlatılmaz | `test_without_a_sandbox_the_plugin_is_refused` |
| Sonuç metniyle modeli yönlendirme (prompt injection) | Eklenti çıktısı modele `UNTRUSTED` olarak işaretlenmiş veri diye gider | `core/sandbox/manager.py` (`outcome.untrusted`) |

**Kapsam dışı:** işletim sistemi çekirdeğindeki açıklar, bilgisayarda yönetici yetkisiyle çalışan
başka yazılımlar, yerleşik eklentiler.

## Platform durumu

| Platform | Yalıtım | Durum |
| --- | --- | --- |
| Linux | bubblewrap: kullanıcı, mount, PID, ağ, IPC, UTS, cgroup ad alanları; bütün yetkiler (capabilities) düşürülür; salt okunur sistem + Python; 4 MB `/tmp`; seccomp; rlimit (adres alanı, CPU, dosya boyutu, açık dosya) | **Doğrulandı** — yerelde ve GitHub Actions `ubuntu-latest`, 26/26 test |
| Windows | AppContainer (yeteneksiz); Job Object (bellek, %50 CPU sınırı, CPU süresi, 1 süreç, pano/sistem ayarı/oturum kapatma yasağı, FRIDAY kapanınca öldür); çekirdek alt süreç politikası; konsolsuz başlatma | **Doğrulandı** — GitHub Actions `windows-latest`, test raporu aşağıda |
| macOS | sandbox-exec deny-default profil (sistem + Python okuma, yazma yok, ağ yok, fork yok); rlimit (CPU, dosya boyutu); bellek dışarıdan izlenir | **Doğrulanmadı, kapalı** — CI'daki macOS makinesi henüz çalışmadı. Doğrulanana kadar FRIDAY macOS'ta kullanıcı eklentisi **başlatmaz** (`posix.MACOS_VERIFIED = False`) |

Linux notu: bubblewrap kurulu değilse ya da çekirdek kullanıcı ad alanlarını kapatmışsa (Ubuntu
24.04'te AppArmor varsayılanı) FRIDAY kullanıcı eklentilerini **başlatmaz** ve nedenini söyler.

Windows notu: AppContainer kullanıcının Python kurulumunu okuyamaz. Bu yüzden FRIDAY ilk kullanımda
yorumlayıcıyla standart kütüphaneyi `%LOCALAPPDATA%\FridaySandbox` altına bir kez kopyalar (yaklaşık
35 MB). Okuma iznini yalnız bu klasöre, "ALL APPLICATION PACKAGES" için verir. Kullanıcının hiçbir
dosyasının izni değişmez. Her eklentinin kendi AppContainer profili vardır; kaldırınca o da silinir.

## İzin sistemi

Eklenti `PLUGIN["permissions"]` içinde ister; istemediği hiçbir şey verilmez (varsayılan: yalnız hesap).

| İzin | Örnek | Nasıl kullanılır | Sınır |
| --- | --- | --- | --- |
| `read` | `["~/Belgeler/notlar"]` | `friday.read_text(yol)`, `friday.list_dir(yol)` | En çok 16 klasör; disk kökü, ev klasörünün tamamı ve gizli klasörler verilemez |
| `write` | `["~/Belgeler/notlar"]` | `friday.write_text(yol, metin)` | Aynı kurallar; boyut sınırı |
| `network` | `["api.frankfurter.app"]` | `friday.http_get(url)` | Yalnız alan adı, HTTPS, 443; IP adresi, `localhost` ve `.local` reddedilir |
| `tools` | `["weather_report"]` | `friday.call_tool(ad, parametreler)` | Yetki veren araçlar listesi hiçbir zaman verilmez |
| `limits` | `{"memory_mb": 256}` | — | Üst sınırlar: 1024 MB, 300 sn CPU, 300 sn süre |

Verilemeyen istekler onay aşamasında reddedilir, sessizce yok sayılmaz:
`commands`, `subprocess`, `camera`, `microphone`, `screen`, `keyboard`, `mouse`, `clipboard`,
`devices`, `shell`, `env`, `secrets`.

Her zaman açık: `friday.show(başlık, metin)` (FRIDAY ekranında içerik paneli) ve `friday.log(metin)`
(denetim kaydına bir satır).

## Kaynak sınırları

| Sınır | Varsayılan | Linux | Windows | macOS |
| --- | --- | --- | --- | --- |
| Bellek | 256 MB | `RLIMIT_AS` + dışarıdan izleme | Job `ProcessMemoryLimit` + izleme | dışarıdan izleme (macOS adres alanı sınırını uygulamaz) |
| İşlemci süresi | 20 sn | `RLIMIT_CPU` | Job `PerProcessUserTimeLimit` | `RLIMIT_CPU` |
| İşlemci oranı | — | `nice 10` | Job sert sınır %50 | `nice 10` |
| Çağrı süresi | 30 sn | FRIDAY süreci öldürür | aynı | aynı |
| Dosya boyutu | 4 MB | `RLIMIT_FSIZE` + 4 MB `/tmp` | yazılabilir klasör yok | yazma yok |
| Alt süreç | yasak | seccomp | Job 1 süreç + politika | `deny process-fork` |
| İstek sayısı | 200 / çağrı | FRIDAY sayar; aşılırsa karantina | aynı | aynı |
| Ağ | kapalı | ağ ad alanı + seccomp | yetenek yok | `deny network*` |

## IPC

Her yönde satır başına bir JSON nesnesi. FRIDAY'e gelen her mesajda şunlar bulunur: `v` (protokol),
`seq` (birer artar), `session` (eklenti başına rastgele 128 bit) ve `type`. Ayrıca türüne göre
**tam olarak** şu alanlar:

| type | Alanlar | Kural |
| --- | --- | --- |
| `ready` | `notes` | yalnız başlangıçta |
| `call` | `id`, `op`, `args` | `id` artan; `op` bilinen yedi istekten biri; `args` sözlük |
| `result` | `id`, `ok`, `text` | `id` = bekleyen çağrı |
| `fatal` | `error` | yükleme hatası |

Eksik ya da fazla alan, yanlış oturum, atlanan veya tekrarlanan sıra numarası, bozuk JSON ya da
1 MB'tan uzun satır bir **ihlaldir**: süreç öldürülür ve eklenti karantinaya alınır.

## Yaşam döngüsü

`core/sandbox/manager.py`: `install` → `inspect` → `approve` → `start` / `stop` / `restart` → `revoke` → `uninstall`.

- `inspect`: eklentiyi çalıştırmadan okur. Ad, SHA-256, izin listesi, kodda dikkat çeken
  örüntüler (`plugin_review`), bu bilgisayarın yalıtım durumu ve eski biçim olup olmadığı.
- `approve`: o baytlara ve o izinlere verilen evet. Onay kaydında `sandbox: 1` ve izinler saklanır.
- Kod ya da izin değişirse yeniden onay gerekir.
- Karantinadaki eklenti incelenip yeniden onaylanana kadar çalışmaz. Karantinanın nedeni
  `<ad>.quarantine.json` dosyasında yazar.
- Eski onaylar, yani sandbox'tan önceki ve "FRIDAY sınırlandıramaz" uyarısıyla verilenler,
  **geçersizdir**. Eklenti "Eski onay" diye işaretlenir ve izinleri gösterilip yeniden onaylanana
  kadar çalışmaz. Uyumluluk için sandbox hiçbir zaman kapatılmaz.
- Denetim kaydı: `~/.friday/user_plugins/sandbox_audit.jsonl`. Başlatma, izin verilen ve reddedilen
  istekler, zaman aşımı, çökme, karantina, onay, geri çekme ve kaldırma yazılır. Eklentinin verisi
  yazılmaz, yalnız ne olduğu yazılır.

## Test raporu

`tests/test_plugin_sandbox.py`: 23 sandbox testi + 3 izin testi. `tests/test_user_plugin_approval.py`
yeni davranışa göre güncellendi.

| Ortam | Sonuç |
| --- | --- |
| Linux (yerel, Python 3.13, bubblewrap 0.9) | 26/26 geçti |
| GitHub Actions ubuntu-latest | geçti |
| GitHub Actions windows-latest | geçti |
| GitHub Actions macos-latest | henüz çalışmadı (kuyrukta) |
| Bütün FRIDAY test takımı (Linux) | geçti |

## Performans

`python tools/measure_sandbox.py` (5 başlatma × 20 çağrı):

| Ölçüm | Linux | Windows (CI) |
| --- | --- | --- |
| İlk başlatma | 82 ms | 349 ms |
| Çağrı | 1,1 ms | 1,9 ms |
| Bir izinli istekle çağrı | 2,2 ms | 4,7 ms |
| Eklenti süreci belleği | 23 MB | 23 MB |

Süreç ilk çağrıda başlar ve FRIDAY açık kaldıkça yeniden kullanılır. Windows'ta ilk kullanımda
yorumlayıcı kopyası bir kez birkaç saniye sürer.

## Bilinen sınırlar

- **"Yeni yetenek öğrenme" ile yazılan araçlar** hâlâ `plugins/` içine yazılıyor ve FRIDAY sürecinde
  çalışıyor. Kod ajanının yazdığı kod, isteğin içine gizlenmiş talimatlardan (prompt injection)
  etkilenebilir. Önerilen sonraki adım: bu araçları da kullanıcı eklentisi olarak sandbox'a koymak
  ve ilk çalışmadan önce izinlerini göstermek.
- Kamera, mikrofon, ekran ve komut çalıştırma için güvenli bir aracı yok; bunları isteyen eklenti onaylanamaz.
- macOS: profil yazıldı ama doğrulanmadı; doğrulanana kadar macOS'ta kullanıcı eklentileri çalışmaz.

## Geri alma

Değişiklik tek bir PR'dır; GitHub'da "Revert" ile geri alınır. Geri alındığında:

- Eklentiler yeniden FRIDAY'in içinde çalışır, yani güvensiz eski duruma dönülür. Bu nedenle önerilmez.
- Yeni biçim onaylar eski kodla da okunur: eski kod yalnız `name` ve `sha256` alanlarına bakar.
- `%LOCALAPPDATA%\FridaySandbox` klasörü elle silinebilir.

## Değişen dosyalar

- Yeni: `core/sandbox/__init__.py`, `core/sandbox/permissions.py`, `core/sandbox/worker.py`,
  `core/sandbox/host.py`, `core/sandbox/posix.py`, `core/sandbox/windows.py`,
  `core/sandbox/manager.py`, `tests/test_plugin_sandbox.py`, `tools/measure_sandbox.py`,
  `tools/diag_win_sandbox.py`, `.github/workflows/plugin-sandbox.yml`, `docs/eklenti-sandbox.md`
- Değişen: `core/plugin_loader.py` (kullanıcı eklentileri yalnız sandbox'ta),
  `core/user_plugin_approval.py` (izinli onay, eski onay, karantina), `gui/overlays.py` (onay
  penceresi izinleri ve yalıtımı gösterir), `tests/test_user_plugin_approval.py`
