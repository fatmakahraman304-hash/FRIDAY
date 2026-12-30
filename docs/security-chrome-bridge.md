# Chrome köprüsü — eşleştirme

FRIDAY, kullanıcının kendi Chrome'unu "FRIDAY Köprüsü" uzantısıyla kullanır (yalnız bu bilgisayarda,
`ws://127.0.0.1:47115/bridge`).

## Nasıl korunuyor

1. **Origin** yalnız uzantının sabit kimliğine izin verir (web sayfaları bağlanamaz). Bu artık yalnız ek bir
   kontroldür.
2. **Eşleştirme sırrı.** Uzantı ilk bağlandığında FRIDAY HUD'da "Chrome'u FRIDAY ile eşleştir" diye sorar.
   Kullanıcı onaylarsa 256 bitlik bir sır oluşturulur: FRIDAY tarafında korumalı ayarlarda, uzantı tarafında
   `browser_bridge/pairing.json` dosyasında (git'e girmez).
3. **İki yönlü doğrulama.** Her bağlantıda iki taraf da yeni rastgele sayılarla HMAC-SHA256 kanıtı gönderir.
   Uzantı, FRIDAY kendini kanıtlamadan hiçbir işlem yapmaz. Kanıtlamamış bir bağlantı çalışan bağlantıyı
   düşüremez.
4. **Site sınırları.** Çerezli `fetch` yalnız Gemini resimlerinin geldiği Google adreslerine; dosya ekleme ve
   okuma işlemleri yalnız Gemini / AI Studio sayfalarında (ve FRIDAY'ın kendi yerel test sayfalarında) çalışır.
   Kanal açma ve düzenleme adımları yalnız youtube.com'da çalışır; Google hesap sayfaları yalnız okunur, parola yazılmaz.
5. **Tek Chrome.** FRIDAY'in ayrı bir Chrome'u ya da profili yoktur; uzaktan kumanda kapısı (debug port) açmaz.
   Sayfadaki tıklama ve yazma onayla yapılır; onaydan sonra sayfa, hedef ya da kutular değişmişse yapılmaz.

## Kalan sınır

Aynı Windows hesabında zaten çalışan zararlı bir program `pairing.json` dosyasını okuyabilir. Yerel hiçbir
düzen buna karşı tam koruma sağlamaz. Bu düzen; web sayfalarına, başka kullanıcılara ve FRIDAY'ı taklit eden
ya da onun yerine geçmeye çalışan bağlantılara karşı korur.
