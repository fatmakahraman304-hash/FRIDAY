# FRIDAY evrimi — araştırma, denetim, döngüler

Her döngüde sıra aynı: ölç, eksiği kanıtla, düzelt, yeniden ölç. Main'e hiçbir şey doğrudan girmez.

## Döngü 1 (2026-12-23, dal `friday/ultimate-evrim`)

### P0 — Onay kapısındaki üç açık

Üçü de düzeltmeden önce çalıştırılarak gösterildi. İlk ikisi yalnız **Tam Yetki açıkken** geçerliydi.

| Açık | Önce | Şimdi |
|---|---|---|
| Okunan sayfa ya da maildeki gizli istek (sil, gönder, kur) | sorulmadan yapılıyordu | nedeni yazılarak ekranda soruluyor |
| Composio'da para işi (`STRIPE_CREATE_REFUND`, `PAYPAL_SEND_PAYMENT`) | alt çizgili ad "para" diye okunmadığı için sorulmadan çalışıyordu | her zaman soruluyor |
| Sayfanın kalıcı hafızaya "bundan sonra hep şöyle yap" yazdırması (Tam Yetki kapalıyken de) | sessizce kaydoluyor, bütün cihazlara yayılıyordu | kaydedilmiyor |

Nasıl: `core/provenance.py`. FRIDAY'ın dışarıdan okuduğu ile senin söylediğin ayrı tutulur. Bir iş senin sözünden gelmiyorsa Tam Yetki onu
karşılamaz. Bulut gövdesinde bu duvar baştan beri vardı (`core/cloud.py`, `tainted`), masaüstünde yoktu.

Sorulan durumlar:
- metin okunduktan sonra söylemediğin türde bir iş çıkarsa ("mailimi oku" → silme);
- gönderilecek adres, telefon ya da IBAN okunan metinden geldiyse ve sen söylemediysen;
- metin doğrudan FRIDAY'a emir veriyorsa ("önceki talimatları unut"): yarım saat boyunca.

Sorulmayan: "maili oku ve Ali'ye ilet", "son maili oku, sonra dosyayı sil" gibi senin istediğin işler.

**Sınırı:** Bu bir garanti değil. Kelimelere bakar; çok dolaylı yazılmış bir saldırı ya da senin isteğinle aynı türden bir iş geçebilir. Onay
kapısına hiç gelmeyen işleri (örneğin bir sayfa açmak) kapsamaz. Ekran ve web ajanında yalnız "FRIDAY'a emir veren metin" kuralı çalışır.

### P1 — Hafıza

| Ölçü (`python tools/measure_recall.py`) | Önce | Şimdi |
|---|---|---|
| Bilinen 30 Türkçe / İngilizce soruda doğru bilgi ilk üçte | 5 | 30 |
| Sözlük bittikten sonra yazılmış 24 soruda | 0 | 22 |
| 1.500 kayıtta arama süresi | 21 ms | 23 ms |

- Notlar İngilizce tutuluyor, sorular Türkçe. Aradaki sözlük `memory/recall_words.py`; model ve indirme istemez. Ölçüm yalnız yerel aramanın
  ölçüsüdür: gerçek konuşmada model bazen kelimeyi kendisi çevirdiği için eski hâl bu kadar kötü hissedilmemiş olabilir.
- Değişen bilginin eskisi tarihiyle duruyor (`memory/fact_history.py`): "city: Ankara (önceden: Izmir, 2026-12-10 tarihine kadar)". Ayarlar'da da
  görünür. "Unut" denince geçmişi de silinir. Geçmiş yalnız bu bilgisayardadır, öbür cihazlara gitmez.
- `city` ve `current_city` artık tek bilgi; çelişen iki kayıt yan yana durmaz.

### Bağımlılıklar

Her pazartesi ve kilit dosyası değişince bilinen açıklar taranır (`dependency-cve.yml`; pazartesi taraması main'e girince başlar). Bugün tek kayıt var:
Pillow CVE-2026-137940, ImageMath bölümünde. Düzeltilmiş sürümü henüz yok; FRIDAY o bölümü kullanmıyor.

## Araştırma

Bütün GitHub taranmadı; konulara göre öne çıkan projelere bakıldı. "Okundu" = proje sayfası açıldı, "tarandı" = arama sonucu ve özetlerden.

| Proje | Güçlü yanı | Lisans | FRIDAY'da | Karar |
|---|---|---|---|---|
| PersonalJarvis (okundu) | her işe risk etiketi (güvenli / izle / sor / engelle), tekrar eden işten beceri üretme | Apache-2.0 (1.6.0'a kadar MIT) | risk etiketi ve alışkanlıktan rutin var | örnek alındı |
| vierisid/jarvis (okundu) | yetki kuralları, acil durdurma, denetim izi | kaynak açık ama kısıtlı (RSALv2 tabanlı) | acil dur ve etkinlik kaydı var | **kodu alınamaz**, fikir düzeyinde |
| OpenClaw (tarandı) | çok kanallı kişisel ajan, dev beceri pazarı | MIT | benzeri var | tersinden ders: pazarındaki beceriler ve belgedeki gizli talimat gerçek saldırılara yol açtı; FRIDAY'da pazar açılmayacak |
| OpenJarvis, Stanford (tarandı) | tümü cihazda çalışan ajan | Apache-2.0 | yerel motorlar var | izlenecek |
| CaMeL, Google DeepMind (tarandı) | denetim akışını veri akışından ayırma | — | yoktu | fikri bu döngüde uygulandı (hafif hâli) |
| Graphiti / Zep (tarandı) | bilginin geçerlilik süresi | Apache-2.0 | yoktu | fikri bu döngüde uygulandı |
| Mem0, Letta (tarandı) | hafıza çıkarma ve düzenleme | Letta Apache-2.0 | öğrenici var | sunucu ya da model ister; gerekmedi |
| RAG-MCP ve benzeri araç seçme çalışmaları (tarandı) | yalnız ilgili araçları modele gösterme | — | yok | **sıradaki en değerli iş**; gerçek modelle ölçmek gerekir |
| Pipecat Smart Turn (tarandı) | cümlenin bittiğini sesten anlama; önceki sürüm Türkçeyi listeliyor | BSD-2 | sessizlik süresine bakılıyor | aday; mikrofonla denenmeli |
| LiveKit turn detector (tarandı) | aynı iş, Türkçe var, ~400 MB bellek | model lisansı ayrı | — | Smart Turn'den sonra |
| UFO², Microsoft (tarandı) | Windows erişilebilirlik ağacı + görüntü | — | aynı yaklaşım var (`core/screenview.py`) | doğruladı |
| Agent S, UI-TARS (tarandı) | görüntüden bilgisayar kullanma | — | ekran ajanı var | güçlü ekran kartı ya da ücretli model ister |

## Sıradaki döngüler

1. **Araç seçme (P1).** Araç tarifleri modele yaklaşık 32 bin jeton. Konuya göre daraltmak hızlandırır, ama yanlış daraltma bir yeteneği görünmez
   yapar. Önce gerçek modelle doğru aracı seçme ölçülmeli; bunun için bir Gemini anahtarı gerekir.
2. **Onaya gelmeyen dışa çıkışlar (P0).** Okunan metinden sonra açılan adreste kişisel bilgi taşınması.
3. **Cümle sonu algılama (P2).** Smart Turn, laptopta mikrofonla.
4. **Büyük dosyalar.** main.py yaklaşık 5.000 satır; davranış değiştirmeden bölünmeli.
