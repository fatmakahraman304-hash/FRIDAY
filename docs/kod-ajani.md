# Kod Ajanı

FRIDAY'de kod yazılan tek yer. Alt çubuktaki `</>` düğmesiyle, "kod ajanını aç" diyerek ya da FRIDAY açık değilken `KOD_AJANI.cmd` ile açılır.
Sesle istenen kod işi de aynı ekrandaki sohbete yazılır.

| Dosya | İşi |
|---|---|
| `code_chat/engine.py` | Sohbet: hafıza, adımlar, onay, durdurma, geri alma. Qt kullanmaz |
| `code_chat/wire.py` | Modelle konuşma: yazılırken gelen yanıt, resimler |
| `code_chat/extras.py` | Ekler, eklentiler (`SKILL.md`), bağlantılar (MCP ve uygulamalar) |
| `code_chat/studio.py` | Sayfaya bakma ve gösterme, dosya verme, uygulamayı açık tutma, web araması, resim, seçenekli soru |
| `code_chat/preview.py` | Sohbetin yanındaki canlı önizleme |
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

## Ne sorulur

- **Düzenlemeleri kabul et** (varsayılan): dosyaları düzenler, komuttan önce sorar.
- **Her adımda sor / Tam yetki / Yalnız plan**: seçilebilir. Tam yetki sohbet kapanınca kalkar.
- Dosya silmek ve uygulama başlatmak Tam yetki dışında sorulur. Silinen dosya "Geri al" ile döner.
- `git push` ve veri gönderen ya da değiştiren bağlantılar Tam yetkide de her seferinde sorulur.
- Geçmişi ya da değişiklikleri silen git komutları, `.env` gibi gizli dosyalar ve proje klasörünün dışı kapalıdır.

Sohbetler, ekler ve geri alma kopyaları `%LOCALAPPDATA%\FRIDAY-KodAjani` içindedir; depoya girmez.
