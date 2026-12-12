# FRIDAY · MARK HUD tasarımı ve sistem denetimi

## Tasarım
Eski "Rose" (pembe/mor) tasarımı tamamen kaldırıldı. Yeni görünüm Iron Man'deki
JARVIS arayüzünden esinlenen holografik bir HUD'dur:

- **Renkler:** derin uzay siyahı `#02070d`, buz camgöbeği ışık `#35d4ff`,
  uyarı ve "düşünüyor" durumu için kehribar `#ffb341`.
- **Çekirdek:** farklı hızlarda dönen bölümlü halkalar, ölçek halkası, sesle
  büyüyen dairesel spektrum ve ortada nefes alan ark reaktörü üçgeni. Masaüstünde
  `gui/reactor.py`, web'de `web/reactor.js` (ikisi aynı geometriyi çizer).
- **Web kabuğu:** `web/stark.js` köşe çerçeveleri, canlı saat/ağ/güç
  göstergeleri, açılı komut satırı ve 4 bölümlü gezinme (Konuş, Çalışma,
  Cihazlar, Denetim) kurar. Yalnız mevcut öğeleri taşır; `app.js` aynı kalır.
- Kayıtlı eski Rose vurgu rengi artık yeni temayı boyamaz (`ui_design`
  anahtarı `mark-hud-v1`).

## Sistem denetimi (`denetim.html`)
Web uygulamasında **04 DENETİM** düğmesi ya da doğrudan
`https://<kullanıcı>.github.io/JARV-S/denetim.html` açılır. Sayfa kendini
otomatik dener:

1. Bütün dosyalar ve yayın sürümü
2. Her JavaScript modülünün sözdizimi, manifest, tema, çevrimdışı önbellek
3. Gerçek uygulamayı gizli bir çerçevede **boş, geçici bir profille**
   (`?selftest=1`) açar: modüller, kimlik, çekirdeğin çizimi, kontroller
4. Bütün panelleri tek tek açıp kapatır; satranç motoru, röle, durum geçişleri
5. Telefon, tablet, TV, projeksiyon ve saat görünümlerinde taşma/mikrofon/düzen
6. Bu tarayıcının yetenekleri (HTTPS, mikrofon izni, Türkçe ses, WebGL…)
7. Ağ servisleri (Gemini, GitHub, Open-Meteo, Frankfurter, ntfy)
8. Kişisel kurulum: Gemini anahtarı geçerli mi, beyin gerçekten cevap veriyor mu,
   ortak hafıza (gist) açılıyor mu — anahtarlar ekrana yazılmaz
9. Bilgisayardaki panelden (`/assets/denetim.html`) açılınca masaüstü FRIDAY'in
   12 Python bileşen denetimi de `POST /api/selftest` ile çalışır

Sonuç `window.FRIDAY_SELFTEST` nesnesinde de durur; **Raporu kopyala** düz
metin rapor verir. Denetim kayıtlı ayarlara hiçbir şey yazmaz.
