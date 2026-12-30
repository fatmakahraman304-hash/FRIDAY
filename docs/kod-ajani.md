# Kod Ajanı

FRIDAY'de kod yazılan tek yer. Alt çubuktaki `</>` düğmesiyle, "kod ajanını aç" diyerek ya da FRIDAY açık değilken `KOD_AJANI.cmd` ile açılır.
Sesle istenen kod işi de aynı ekrandaki sohbete yazılır.

| Dosya | İşi |
|---|---|
| `code_chat/engine.py` | Sohbet: hafıza, adımlar, onay, durdurma, geri alma. Qt kullanmaz |
| `code_chat/wire.py` | Modelle konuşma: yazılırken gelen yanıt, resimler |
| `code_chat/extras.py` | Ekler, eklentiler (`SKILL.md`), bağlantılar (MCP ve uygulamalar) |
| `code_chat/studio.py` | Sayfaya bakma ve gösterme, dosya verme, uygulamayı açık tutma, web araması, resim, seçenekli soru |
| `code_chat/preview.py`, `beside.py` | Sohbetin yanındaki canlı önizleme; altındaki kod; göster ve söyle |
| `code_chat/arena.py` | Arena ve Gemini'nin yaptığı siteler; kodunu indirme |
| `code_chat/git_side.py` | Git ekranı |
| `code_chat/laptop.py` | Laptopta deneme: kabuk, konsol, ekran, fare ve klavye |
| `code_chat/workbench.py` | Dosya ağacı, editör, terminal sekmeleri, bulucu |
| `code_chat/web/` | Editör ve terminal sayfaları. `tools/kod_editoru` içinde `npm install && npm run build` ile üretilir; FRIDAY'in çalışması için gerekmez |
| `code_chat/pty.py` | Gerçek terminal: Windows'ta ConPTY, öbürlerinde pty |
| `code_chat/index.py` | Proje dizini: dosyalar, işlevler, bağlantılar, adresler, tablolar |
| `code_chat/insight.py` | Proje haritası, sembol bulma, inceleme, projenin kendi denetimleri, hatanın yeri |
| `code_chat/memory.py` | Proje proje kalıcı hafıza |
| `code_chat/crew.py` | Aynı anda çalışan uzman ajanlar |
| `code_chat/project.py` | Projenin ve senin izin kuralların, kancalar, `.claude/agents`, `CLAUDE.md` |
| `code_chat/control.py` | Geri dönme, dal, özetleme, arka plan işleri, `!`, hedef, yan soru |
| `code_chat/commands.py`, `steer.py` | `/` komutları ve kısayollar; ekrandaki karşılıkları |
| `code_chat/cli.py` | Penceresiz çalışma |
| `code_chat/hub.py` | Açık sohbetler; ekran ile ses aynı sohbeti kullanır |
| `code_chat/view.py`, `look.py` | Ekran; renkler, yazı, simgeler |
| `code_chat/settings.py`, `settings_page.py` | Ayarlar, hafıza notları, kullanım sayacı; Ayarlar sayfası |
| `code_chat/github.py` | GitHub hesabı ve depolar, GitHub'ın kendi programı `gh` ile |
| `core/friday_agent.py` | Dosya ve komut araçları, model sırası |
| `actions/dev_agent.py` | Sesle iş verme, durum, durdurma, yarım işi sürdürme |

## Tasarım ve dosyalar

- Ajan bir sayfa yazınca onu gizli bir tarayıcıda masaüstü ve telefon boyunda açar; hata, taşma ve açılmayan dosya varsa önce düzeltir.
- Sonra sayfa sohbetin yanında canlı açılır: **Beğendim, devam et**, **Değiştir…**, **Baştan yap**. Model göstermeyi unutsa da turun sonunda gösterilir.
- **İndir** dosyayı, birden çok dosyada bütün projeyi `.zip` olarak İndirilenler'e koyar. Anahtar dosyaları, gizli dosyalar ve `node_modules` pakete girmez.
- Word, Excel, sunum ve PDF için `belge`, görünen işler için `tasarla`, oyunlar için `oyun` eklentisi hazırdır.
- Sayfalar yalnız bu bilgisayardan açılır (127.0.0.1); kaynak kod ve gizli dosyalar sunulmaz.

- Ajan bir sayfa ya da oyun yazınca hemen yanda açılır; altında dosyaları durur. Kodu değiştirirsen kaydolur ve sayfa yenilenir. **Kod** düğmesi gizler.
- **Göster ve söyle:** sayfada bir yere tıkla, neyin değişeceğini yaz. Ajana o yerin adı ve resmi gider. Oyun çiziminde (canvas) tıkladığın nokta gider.
- Kullanırken çıkan JavaScript hatası altta görünür; **Düzelt** onu ajana verir.

## Site ve oyunları Arena yapar

Baştan istenen siteyi ve oyunu, yazarak ya da sesle, Arena senin Chrome'unda yapar (`code_chat/arena.py`, `core/arena_web.py`). FRIDAY'in ana ekranında ayrı bir web paneli yoktur.

- İki model aynı isteği yapar. İkisi de yanda açılır; **A** ve **B** arasında geçip beğendiğini seçersin. Değişiklik istersen aynı Arena sohbetinde yapılır.
- Kodu `tasarim-a`, `tasarim-b` klasörlerine iner. İnen kopya tarayıcıda denenir; tek başına çalışmıyorsa tutulmaz, canlı sayfa gösterilir ve nedeni yazılır.
- İnen dosyayı sen ya da ajan burada değiştirdiyse Arena'ya gidilmez, üstüne yazılmasın; değişikliği ajan dosyada yapar.
- Arena çalışmazsa nedeni yazılır ve Kod Ajanı'nın modelleri sürdürür. "Gemini ile yap" dersen Gemini yapar. Ayarlar → Genel'den Arena'yı kapatabilirsin.
- İsteğin arena.ai'ye gider. Giriş ya da doğrulama isterse pencere öne gelir, onu sen yaparsın.

## Git ekranı (/git)

Dal, değişen dosyalar ve farkları, kaydetme, son kayıtlar, getirme ve gönderme. Gönderirken sorar. `.env` gibi gizli dosyalar seçilemez.

## GitHub'dan eklenti

Ayarlar → Eklentiler ya da `/skills add sahip/depo`. Depo indirilir, içindeki eklentiler listelenir, seçtiğin kurulur; hiçbir betik kendiliğinden çalışmaz.

## Ne denendi

Her işin altındaki **Denendi** satırı ajanın sözünden değil, gerçekten çalışan adımlardan yazılır. Denenmesi gerekip denenemeyen iş **Gerçek denemesi yapılmadı** diye, nedeniyle yazılır.

## Kendi işini dener

Kod değişince ajan, son değişiklikten sonra işin türüne uyan gerçek denemeyi yapmadan bitiremez (`code_chat/proof.py`):

| Yazdığı | Nasıl dener |
|---|---|
| Düğmesi, formu ya da betiği olan sayfa, web oyunu | `try_page`: açar, basar, doldurur, sonucu görür |
| Pencereli program (tkinter, PyQt, pygame, WPF…) | Açar, `use_computer` ile ekranda kullanır |
| Soru soran konsol programı | `console` ile cevap yazar |
| Diğer kod | Çalıştırır ya da projenin testlerini çalıştırır |

Hata çıkarsa düzeltip yeniden dener; en çok üç kez geri gönderilir. Ayarlar → İzinler → **Kendi işini denesin**: *Kendiliğinden dene* (varsayılan), *Dene, ama her seferinde sor*, *Yalnız çalıştır*.

Kendiliğinden denerken:

- Yalnız projenin kendi programını ve testini sormadan başlatır. Paket kurma, gönderme, silme ve kabuk komutları eskisi gibi sorulur; "Her adımda sor" kipi ve "hep sor" kuralı bunun üstündedir.
- Boş klasörde burada başlayan proje senindir. Başka yerden gelen klasörde ilk seferde sorar; "bir daha sorma" yalnız o proje içindir.
- Fareyi almadan 5 saniye önce **Durdur** düğmeli çubukta haber verir. Sen fareyi ya da klavyeyi kullanıyorsan elin durana kadar bekler (en çok 90 saniye, sonra sorar).
- Fareyi sormadan yalnız kendi yazdığı ve başlattığı program çalışırken alır. Bütün ekranın görüntüsü FRIDAY'in Gemini modeline gider.

Kapanış mesajı çok kısa ya da teknikse gerçek adımlara bakılarak gündelik Türkçeyle yeniden yazılır (Ayarlar → Kişiselleştirme).

## Yarış ve ayrı kopya

- `/race istek`: iki üç farklı model aynı işi projenin ayrı kopyalarında yapar. Her çözümün ekran görüntüsü, bulunan sorunları ve (kendi projende) test sonucu gösterilir. **Bunu al** dediğin projeye yazılır, sonra ajan onu gerçekten dener; "Geri al" ile döner. En temiz çıkan işaretlenir, güzelliğe sen karar verirsin. Her model kendi ücretsiz hakkını harcar.
- `/worktree`: projenin kopyasında yeni bir sohbet açar. `/worktree al` değişenleri asıl projeye alır, `/worktree sil` kopyayı atar. Kopyada silinen dosya asıl projede silinmez.
- İkisinde de gizli dosyalar ve kurulu paketler kopyalanmaz; asıl projede bu arada değişen dosyanın üstüne yazılmaz, adı söylenir. En çok 6000 dosya, 300 MB.

## Siteyi yayınlama

"Bunu internete koy" de. Ajan sayfanın dosyalarını GitHub hesabında o iş için açtığı depoya koyar ve GitHub Pages adresini verir. **Adres herkese açıktır**, o yüzden her kipte sorulur. Yalnız sayfa dosyaları gider; `.env`, anahtar ve sunucu kodu gitmez, içinde API anahtarı görünen sayfa hiç yayınlanmaz, not, tablo, PDF ve JSON dosyası ancak sayfada adı geçiyorsa gider. Kendi açmadığı bir depoya yazmaz. Önce Ayarlar → GitHub'dan bağlanman gerekir.

## İsteği yazmak

- **Yıldız**: kısa yazdığını açık bir işe çevirir. **Mikrofon**: konuştuğunu kutuya yazar; ses Gemini'ye gider, saklanmaz, FRIDAY o sırada dinlemez. İkisi de göndermez, önce okursun.
- Değişiklikler panelinde **Yorum yaz** ile yer yer not düş, hepsini birlikte gönder.
- `/watch` açıkken koda `# AI! şunu düzelt` yazıp kaydedersen yapar, `# neden böyle AI?` yazarsan cevaplar.

## Yazarken denetim

Dosya yazıldığı anda çalışmasını engelleyecek hatalara bakılır (Python: ruff ya da Python'un kendisi; JavaScript ve sayfa içi betik: `node --check`; JSON, TOML) ve ajana satırıyla söylenir. Dil sunucusu (LSP) bunun yerine kullanılmadı: her dil için yüzlerce MB bellek ister. Projede ruff, black, prettier, gofmt ya da rustfmt ayarlıysa dosya onun biçimine sokulur. İkisi de Ayarlar → İzinler'den kapanır.

## İş yarım kalmasın

| Ne olursa | Ne yapar |
|---|---|
| Bir araç hata verir | Hata ajana sonuç olarak döner, iş sürer |
| Bütün modeller dolu, sunucu yoğun ya da internet kopuk | Bekler, sayacı gösterir, kendiliğinden sürer (en çok 20 dakika; Ayarlar → Modeller). Geçersiz anahtar için beklemez |
| Yanıt uzunluk sınırında kesilir | Aynı modelden dosyayı 150'şer satır yazmasını ister (`write_file append=true`) |
| Model aynı adımı tekrarlar | Üçüncüde uyarır, sonra başka modele geçer |
| `old` metni birebir tutmaz | Satır numarası, girinti, satır sonu boşluğu ve kıvrık tırnak farkını tanır; **yalnız tek yere uyuyorsa** yazar, yoksa dosyadaki en yakın yeri gösterir |
| Kod yerine “… existing code …” yazılır | Reddeder, dosya değişmez |
| Okunmamış ya da bu arada değişmiş dosyanın üstüne yazılacak | Reddeder, önce okutur |

İş bitmeden değişen bütün dosyalara yeniden bakılır (bozuk kod, sayfanın istediği ama projede olmayan ya da harf büyüklüğü tutmayan dosya). Düzelmeyen hata sonuç kartında yazar. Sohbet iş sırasında da kaydedilir. Kodları `code_chat/edits.py`, `tidy.py` ve `engine.py` içindedir.

## Zamanlanmış işler

`/schedule hafta içi 09:00 testleri çalıştır, bozulanı düzelt`, `/schedule pzt cum 18:30 …`, `/schedule 3 saatte bir …`. Liste: `/schedule` ya da Ayarlar → Zamanlanmış işler. FRIDAY açık olmalı; o saatte kapalıysa aynı gün açılınca bir kez yapılır. İzin isteyen adım seni bekler.

## Ücretsiz modeller

Ayarlar → Zekâ → Beyinler'e anahtarı yapıştırman yeter; en iyisi önce denenir, yanıt vermezse sıradaki sürdürür.

| Servis | Kod için | Bilmen gereken |
|---|---|---|
| NVIDIA Build | Kimi K3.1 Pro, GLM, Step 5, MiniMax M3.1 Flash | Deneme içindir; sınırı hesap sayfanda yazar |
| Google Gemini | Gemini Helium, Hydrogen, Flash | Ücretsiz kullanımda yazdıkların Google'ın ürünlerini geliştirmede kullanılabilir |
| OpenRouter | O gün ücretsiz ve araç kullanabilen modeller; liste 6 saatte bir okunur | Günde 50 istek; bazı modeller yazdıklarını eğitimde kullanır |
| Mistral | Hesabının gördüğü en güçlü model | Eğitimde kullanımı Mistral'in Privacy sayfasından kapatırsın |
| Z.ai | GLM-4.7-Flash | Aynı anda tek istek; yedek |

## Laptopta deneme

| Araç | Ne yapar |
|---|---|
| `run`, `check_project` | Derleme, test, program çalıştırma |
| `shell` | Gerçek PowerShell, CMD ya da bash komutu |
| `console` | Soru soran ya da menülü konsol programına cevap yazar |
| `try_page` | Sayfayı tıklar, form doldurur; istenirse görünür pencerede yavaşça |
| `look_at_screen` | Açılan pencereye bakar |
| `use_computer` | FRIDAY'in ekran ajanıyla (`core/screen_agent.py`) fare ve klavyeyi kullanır |

- Ekran ve fare her sohbette ilk kullanımda sorulur, Tam yetkide de; kendi yazdığı programı denemesi bunun dışındadır (yukarıda). Kod Ajanı'nın penceresi kenara çekilir, altta **Durdur** düğmeli bir çubuk kalır. Fareyi oynatınca bırakır.
- Görüntü ekranı yorumlayan modele gider. Şifre ve kart alanları karartılır; öndeki pencerenin dışı kod modeline gönderilmez. Fareyi kullanırken bütün ekran FRIDAY'in Gemini modeline gider.
- Silen, gönderen, kuran, ayar değiştiren ve klasör dışına uzanan kabuk komutu her kipte sorulur. Bu, komutun sözlerine bakan bir denetimdir, yalıtılmış ortam değildir: izin verdiğin program senin yetkinle çalışır.

## Editör (Ctrl+E)

- Solda dosyalar, ortada editör, altta terminal, sağda sohbet. Ajanın değiştirdiği açık dosya kendiliğinden yenilenir; kaydedilmemiş yazın varsa üstüne yazılmaz, sorulur.
- **Ctrl+P** dosya, **Ctrl+Shift+P** komut, **Ctrl+Shift+F** projede arama, **Ctrl+`** terminal, **F12** tanım, **Shift+F12** kullanıldığı yerler, **F2** adını her yerde değiştirme.
- Kodu seçip sağ tıkla: düzelt, açıkla, iyileştir, test yaz… **Ctrl+K** ile kendi sözlerinle söyle. **Alt+\\** imleçte öneri ister; Tab alır, Esc bırakır.
- Değişiklikler panelinde her dosya ve dosyanın her parçası ayrı ayrı kabul ya da reddedilir.
- Terminal senindir: orada yazdığın hiçbir şey sorulmaz. FRIDAY'in anahtarları terminalin ortamında yoktur.

## Komutlar ve kısayollar

Claude Code'daki adlarla. `/` yazınca liste açılır, `/help` hepsini gösterir.

- **Sohbet:** `/clear` `/resume` `/rename` `/branch` `/rewind` `/compact` `/context` `/copy` `/export` `/btw` `/recap`
- **İş:** `/race` `/worktree` `/fork` `/improve` `/plan` `/goal` `/loop 10m …` `/schedule` `/watch` `/autofix-pr` `/tasks` `/diff` `/stop` ve hazır akışlar: `/init` `/review` `/security-review` `/simplify` `/verify` `/debug` `/commit` `/ship` `/fix-ci` `/batch` `/deep-research` `/spec` `/veri` `/guncelle` `/hizlandir` `/erisim` `/pr-incele`
- **Ayar:** `/model` `/effort` `/permissions` `/hooks` `/agents` `/skills` `/mcp` `/memory` `/config` `/usage` `/insights` `/status` `/doctor` `/theme` `/output-style` `/statusline` `/keybindings` `/changelog` `/add-dir`
- Kısayolları Ayarlar → Kısayollar'dan değiştirirsin. `/add-dir` başka bir klasörü yalnız okumaya açar.
- `!komut` komutu senin adına çalıştırır, ajan çıktısını görür. `# not` proje hafızasına yazar. `@` dosya gösterir.
- **Shift+Tab** izin kipi (Tam yetki bu sırada yoktur), **Esc Esc** eski mesaja dön, **↑ ↓** ve **Ctrl+R** eski mesajlar, **Ctrl+O** ayrıntı, **Ctrl+T** yapılacaklar, kutu boşken **Shift+↑ ↓** çaba, **1 2 3** izin sorusuna cevap.

Eski mesaja dönmek yalnız ajanın dosya araçlarıyla yaptığı değişikliği geri alır; bir komutun değiştirdiği dosyayı almaz.

## Kurallar, kancalar, kendi ajanların

- Kural: `Bash(npm test:*)`, `Edit(src/**)`, `Read(gizli/**)`, `WebFetch(domain:ornek.com)`, `mcp__sunucu__araç`. Sıra: yasak, sor, izin. `git push` izin kuralı olsa da sorulur.
- Dosya kuralı dosya araçları içindir. Bir komutun aynı dosyaya dokunmasını `Bash` kuralı durdurur.
- Kancalar `kancalar.json` içinde, Claude Code'un biçimiyle: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, Stop. 2 ile biten kanca adımı durdurur.
- Projenin `.claude/settings.json` dosyası yasak koyabilir. Kancaları ve izinleri ise Ayarlar → Kancalar'da okuyup güvenmeden geçerli olmaz; dosya değişirse güven düşer.
- Kendi uzmanın: `ajanlar/ad.md` ya da projede `.claude/agents/ad.md`.

## Penceresiz

`python -m code_chat -p "testleri çalıştır, bozuk olanı düzelt" --folder PROJE [--mode plan|edits|full] [--continue] [--json]`

Onay isteyen adım reddedilir; `--mode full` ya da izin kuralı verirsen yapılır. GitHub'a gönderme bu kipte hep kapalıdır.

## Nasıl çalışır

1. Proje dizini tazelenir; modele kısa harita, isteğe uyan dosyalar ve proje hafızasından ilgili kayıtlar verilir. Bütün proje gönderilmez.
2. Ajan okur, değiştirir, projenin **kendi** testlerini ve denetimlerini çalıştırır (`check_project`). Olmayan denetim "yok" diye yazılır.
3. Hata çıkarsa çıktıdan dosya ve satır bulunur, o satırlar modele gösterilir. Büyük değişikliği ikinci bir model okur.
4. Büyük işte sekiz uzmandan en çok dördü aynı anda çalışır: mimar, önyüz, arkayüz, hata, test, güvenlik, inceleme, belge. Yazanlar projenin kopyasında yazar; aynı dosyayı iki kişi değiştirirse yazılmaz, ana ajan karar verir. Hiçbiri komut çalıştıramaz.
5. Yapılan iş ve kalıcı kararlar proje hafızasına yazılır: Ayarlar → Proje hafızası (düzelt, sil). Şifre ve anahtar yazılmaz.

Verdiğin her evet ve hayır `onaylar.jsonl` dosyasına yazılır. Bir komut bilgisayarın belleğinin yarısını (en çok 6 GB) geçerse durdurulur.

## Ne sorulur

- **Düzenlemeleri kabul et** (varsayılan): dosyaları düzenler, komuttan önce sorar; burada başlayan projede kendi programını ve testini sormadan çalıştırır.
- **Her adımda sor / Tam yetki / Yalnız plan**: seçilebilir. Tam yetki sohbet kapanınca kalkar.
- Dosya silmek ve uygulama başlatmak Tam yetki dışında sorulur. Silinen dosya "Geri al" ile döner.
- `git push` ve veri gönderen ya da değiştiren bağlantılar Tam yetkide de her seferinde sorulur.
- Geçmişi ya da değişiklikleri silen git komutları, `.env` gibi gizli dosyalar kapalıdır. Dosya araçları proje klasörünün dışına çıkmaz.

Sohbetler, ekler ve geri alma kopyaları `%LOCALAPPDATA%\FRIDAY-KodAjani` içindedir; depoya girmez.
