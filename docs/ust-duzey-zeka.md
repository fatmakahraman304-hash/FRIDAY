# İsteğe bağlı ücretli zekâ: GPT-6 Astra ve Claude Opus

> **FRIDAY varsayılan olarak tamamen ücretsizdir.** Kod ajanı ücretsiz NVIDIA
> Build ve Gemini modelleriyle çalışır; plan, geniş düşünme ve kendi farkını
> gözden geçirme özellikleri bu ücretsiz modellerde de çalışır. Aşağıdaki iki
> model ücretlidir ve yalnızca kullanıcı kendi anahtarını Ayarlar'a girerse
> kullanılır. Ortam değişkenindeki anahtarlar bilerek okunmaz.

FRIDAY'ın kodlama ajanı ve zor soruları yanıtlayan kısmı, kullanıcı anahtar
girdiğinde dünyanın en güçlü iki modelini önce kullanır:

| Model | Sağlayıcı | API | Düşünme |
|---|---|---|---|
| `gpt-6-astra` | OpenAI | `/v1/responses` (araç çağrısı yalnız Responses'ta) | `reasoning.effort` (varsayılan `high`) |
| `claude-opus-5-5` | Anthropic | `/v1/messages` | `thinking: adaptive` + `output_config.effort` |

**Ayar:** Ayarlar → Zekâ ve hafıza → *Üst düzey zekâ*. Anahtarlar
`plugin_config.coding.openai_api_key` / `anthropic_api_key` olarak saklanır ve
`secret_storage` tarafından şifrelenir.

**Sıra:** GPT-6 Astra → Claude Opus (`frontier_first: "anthropic"` ile ters)
→ NVIDIA Build → Gemini. Bir model hata verirse (kota, anahtar, kesinti) iş
geçmişiyle birlikte sıradakine geçer.

**Kod ajanı nasıl daha geniş düşünür** (`core/aether_agent.py`):
- Sistem talimatı: amacı ve söylenmeyen beklentileri belirle, en az iki yaklaşımı
  tart, kök nedeni düzelt, sınır durumlarını düşün.
- `plan` aracı: çok adımlı işte plan yazılır, ilerledikçe güncellenir (kayıtta görünür).
- `review_changes` aracı: görevde değişen dosyaların birleşik farkı. Ajan
  `finish`'ten önce bir kez buna yönlendirilir; kıdemli bir mühendis gibi kendi
  farkını okur.
- **İkinci görüş:** `finish`'ten önce sıradaki, farklı bir model (ücretsizde
  örneğin Kimi K2.6 veya Gemini) farkı soğuk gözle inceler; ciddi sorun
  bulursa ajan düzeltir. İnceleyenin hatası işi asla durdurmaz.
- Testsiz bitirme ve sözdizimi hatalı bitirme eskisi gibi engellenir.
- Modellerin düşünme blokları / reasoning öğeleri araç turları arasında
  değiştirilmeden geri gönderilir; böylece düşünce zinciri kopmaz.

**Zor sorular** (`core/frontier.py`): `core/gemini.py`'nin SMART katmanındaki
yalnız-metin istekleri önce bu modellere gider (`thinking_effort`, varsayılan
`medium`). FAST kararlar, görsel ve ses Gemini'de kalır. *Zor soruları da üst
düzey zekâya sor* anahtarıyla kapatılabilir.

Testler: `tests/test_frontier_brains.py`.
