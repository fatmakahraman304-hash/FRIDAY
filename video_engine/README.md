# FRIDAY Video Stüdyosu motoru

Remotion (https://www.remotion.dev) ile React bileşenlerinden MP4 üretir.
FRIDAY bu klasörü kullanıcının `Belgeler/FRIDAY/Video Stüdyosu/.motor` klasörüne
kopyalar ve kullanıcının onayıyla `npm ci` ile kurar (yaklaşık 220 MB).
Her videonun sahnesi (`src/Scene.jsx`) modelden gelir ve yalnız `react` ile
`remotion` kullanabilir; `core/video_studio.py` bunu çalıştırmadan önce denetler.
Tarayıcı olarak bilgisayardaki Chrome kullanılır (pencere açmadan), ayrıca indirme yapılmaz.

Lisans: Remotion bireyler ve en fazla 3 kişilik şirketler için ücretsizdir.
