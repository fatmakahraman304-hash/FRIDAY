# Kod Ajanı

FRIDAY'de kod yazılan tek yer. Alt çubuktaki `</>` düğmesiyle, "kod ajanını aç" diyerek ya da FRIDAY açık değilken `KOD_AJANI.cmd` ile açılır.
Sesle istenen kod işi de aynı ekrandaki sohbete yazılır.

| Dosya | İşi |
|---|---|
| `code_chat/engine.py` | Sohbet: hafıza, adımlar, onay, durdurma, geri alma. Qt kullanmaz |
| `code_chat/wire.py` | Modelle konuşma: yazılırken gelen yanıt, resimler |
| `code_chat/extras.py` | Ekler, eklentiler (`SKILL.md`), bağlantılar (MCP ve uygulamalar) |
| `code_chat/hub.py` | Açık sohbetler; ekran ile ses aynı sohbeti kullanır |
| `code_chat/view.py`, `look.py` | Ekran; renkler, yazı, simgeler |
| `code_chat/settings.py`, `settings_page.py` | Ayarlar, hafıza notları, kullanım sayacı; Ayarlar sayfası |
| `code_chat/github.py` | GitHub hesabı ve depolar, GitHub'ın kendi programı `gh` ile |
| `core/friday_agent.py` | Dosya ve komut araçları, model sırası |
| `actions/dev_agent.py` | Sesle iş verme, durum, durdurma, yarım işi sürdürme |

## Ne sorulur

- **Düzenlemeleri kabul et** (varsayılan): dosyaları düzenler, komuttan önce sorar.
- **Her adımda sor / Tam yetki / Yalnız plan**: seçilebilir. Tam yetki sohbet kapanınca kalkar.
- `git push` ve veri gönderen ya da değiştiren bağlantılar Tam yetkide de her seferinde sorulur.
- Geçmişi ya da değişiklikleri silen git komutları, `.env` gibi gizli dosyalar ve proje klasörünün dışı kapalıdır.

Sohbetler, ekler ve geri alma kopyaları `%LOCALAPPDATA%\FRIDAY-KodAjani` içindedir; depoya girmez.
