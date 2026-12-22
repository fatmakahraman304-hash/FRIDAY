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

## Kalan sınır

Aynı Windows hesabında zaten çalışan zararlı bir program `pairing.json` dosyasını okuyabilir. Yerel hiçbir
düzen buna karşı tam koruma sağlamaz. Bu düzen; web sayfalarına, başka kullanıcılara ve FRIDAY'ı taklit eden
ya da onun yerine geçmeye çalışan bağlantılara karşı korur.
