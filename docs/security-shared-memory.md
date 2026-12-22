# Ortak hafıza — cihazda şifreleme

GitHub'daki "gizli" gist özel değildir: adresini bilen herkes okuyabilir. Bu yüzden FRIDAY hafıza, konuşma, komut,
yanıt, hatırlatıcı, galeri, cihaz durumu ve arşiv dosyalarını cihazdan çıkmadan AES-256-GCM ile şifreler.

- Anahtar bilgisayarda korumalı ayarlarda, telefonda uygulamanın kendi deposunda, projeksiyonda Android Keystore ile
  şifreli durur. Diğer cihazlara yalnız kurulum karekoduyla geçer; GitHub'a hiç yazılmaz.
- Dosya adı da doğrulanır: şifreli bir dosya başka bir ada kopyalanırsa açılmaz.
- Bir dosya açılamazsa okuma bütünüyle başarısız sayılır ve hiçbir şey yazılmaz. Yanlış anahtar veriyi silemez.

## Geçiş ("ortak hafızayı şifrele")

1. Her şey okunur ve `FRIDAY/yedek` klasörüne okunabilir bir yedek alınır.
2. Yeni bir gist açılır, şifreli kopya yazılır, geri okunup karşılaştırılır.
3. Ancak ondan sonra bilgisayar yenisine geçer; eskisine "taşındı" notu düşülür. Eski gist **silinmez**.
4. Telefon, tablet ve projeksiyonda yeni karekod bir kez okutulur. Okutulana kadar o cihaz yazmayı durdurur ve bunu söyler.

Yarıda bir hata olursa eski hafıza aynen kullanılmaya devam eder.

## Bilinmesi gerekenler

- Eski gist ve sürüm geçmişi okunabilir kalır. Bütün cihazlar bağlanınca silmek kullanıcının kararıdır.
- Kurulum bağlantısı ve karekod anahtarı taşır: ele geçiren hafızayı açar. Kimseyle paylaşılmamalıdır.
- GitHub, dosya adlarını, boyutlarını ve yazılma saatlerini görür.
- GitHub anahtarını ele geçiren biri eski bir şifreli dosyayı geri koyabilir ya da dosyaları silebilir; okuyamaz.
- Bütün cihazlar ve kurtarma kodu kaybolursa hafıza açılamaz. "Kurtarma kodunu göster" deyip kâğıda yazın. Geri
  getirmek için kodu ve hafıza kimliğini kopyalayıp "ortak hafızayı geri getir" deyin.
