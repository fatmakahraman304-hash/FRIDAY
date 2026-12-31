# FRIDAY

Kendi bilgisayarında çalışan, Türkçe konuşan yardımcı. Konuşursun; o anlar, cevap verir ve işi yapar: bilgisayarı kullanır,
çizim yapar, mesaj yazar, araştırır, hatırlatır. Telefon, tablet, televizyon ve projeksiyon da aynı FRIDAY'e bağlanır.

![FRIDAY](config/friday.png)

## Kurulum

1. Windows 10/11 ve [Python 3.13](https://www.python.org/downloads/) gerekir.
2. Kaynağı bir klasöre çıkar (ya da `git clone https://github.com/fatmakahraman304-hash/FRIDAY.git`).
3. `FRIDAY_BASLAT.cmd` dosyasını çalıştır. İlk açılış gerekenleri kurar; sonrakiler doğrudan açar.
4. Açılınca [ücretsiz Gemini anahtarını](https://aistudio.google.com/app/apikey) gir.

macOS ve Linux: `python setup.py`, sonra `python main.py`. Linux'ta fare, klavye ve ekran işleri yalnız X11'de çalışır.

## Neler yapar

Bütün özelliklerin listesi: [docs/FRIDAY_OZELLIKLER.md](docs/FRIDAY_OZELLIKLER.md). Öne çıkanlar:

| | Örnek söz |
|---|---|
| **Skydive** — sen konuşurken bilgisayarı kullanır, yazar, çizer, boyar | "Skydive aç", "bunu özetle", "bana bir ev çiz" |
| **Dünya** — depremler, uçaklar, yangınlar, yol tarifi | "Mağusa'dan Lefkoşa ne kadar?", "son depremleri göster" |
| **Mimarlık** — plan, kesit, görünüş, AutoCAD, Revit, SketchUp, Blender | "Bu arsaya iki katlı villa çiz" |
| **Mesaj ve arama** — WhatsApp ve öteki uygulamalar | "Ahmet'e geç kalacağımı yaz" |
| **Kod Ajanı** — proje yazar, düzeltir, dener ([belge](docs/kod-ajani.md)) | "Kod ajanını aç" |
| **Holo Masa** — ne istersen gerçek 3D modeliyle gelir; parçala, kesit al, ölç, ellerinle çevir ([belge](docs/holo-masa-tr.md)) | "Masaya bir uçak motoru getir" |
| **Rutin, hatırlatma, takvim, harcama, notlar** | "Her cuma 17:00'de raporu hatırlat" |

Görünüm (üç çekirdek, hologram yüz, HUD kartları) ve sistem denetimi: [docs/gorunum-ve-denetim.md](docs/gorunum-ve-denetim.md).

## Beyinler

Konuşma Gemini Live ile yapılır. Arka plandaki düşünme işleri Ayarlar → Zekâ'daki sıraya göre gider: FreeLLMAPI, NVIDIA, Groq,
Cloudflare, OpenRouter, Ollama, en sonda Gemini. Hepsi ücretsiz kullanılabilir; biri dolunca sıradakine geçer.

## Verilerin

FRIDAY'in sunucusu, izleme sistemi ve hesabı yoktur.

| Ne | Nerede |
|---|---|
| Anahtarlar ve ayarlar | `config/api_keys.json` ([Windows korumasını aç](docs/development/credential-storage.md)) |
| Hafıza: yalnız "bunu hatırla" dediklerin | `memory/long_term.json`, Ayarlar → Hafıza'dan silinir |
| Arka plan işleri ve raporları | `memory/tasks/`, `reports/` |
| Rutinler | `memory/routines.json` |
| Yaptıkları (çizim, video, oyun, resim, proje) | kullanıcı klasöründeki `FRIDAY/` |
| Konuşma geçmişi, hatırlatıcılar, eklentiler, kayıtlar | `FRIDAY/.sistem/` |
| Cihazlar arası ortak hafıza | kendi GitHub hesabında, [cihazda şifrelenmiş](docs/security-shared-memory.md) |

Açık olduğu sürece sesin Google'ın Gemini Live hizmetine gider; mikrofonu kapatınca durur. Skydive ve ekran işleri ekran görüntüsünü
yalnız iş sürerken seçtiğin beyne gönderir. Uçaklar açıkken haritanın ortası adsb.lol ve OpenSky'a, yol ve yer aramaları OpenStreetMap'e gider.

## Geliştirenler için

Kurallar: [AGENTS.md](AGENTS.md). Pencere `gui/`, araçlar `actions/` ve `plugins/`, çekirdek `core/`, telefon ve web `web/`, Android alıcı
`android-receiver/`, Chrome köprüsü `browser_bridge/`. Testler: `python -m unittest discover -s tests`.
Güncelleme ve yayın: [docs/guncelleme-tr.md](docs/guncelleme-tr.md), [docs/release-security.md](docs/release-security.md).

## Lisans

Kişisel ve ticari olmayan kullanım: [LICENSE](LICENSE) (CC BY-NC 4.0). Yüz resimleri [MakeHuman](https://github.com/makehumancommunity/makehuman)
kafasından yapıldı (CC0 1.0); `core/face_model.obj` [MediaPipe](https://github.com/google-ai-edge/mediapipe) yüz modelidir (Apache 2.0).
