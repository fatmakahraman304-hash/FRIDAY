"""FRIDAY's brains: the free model services that think in the background, in one order.

The voice is always Gemini Live. Everything written — research, planning, code, summaries — goes down one list: the services the
user has connected (Ayarlar → Zekâ → Beyinler), first to last, then Gemini's own text models. A service is used when its key is
saved and it is not switched off; there is nothing else to choose. All of them speak OpenAI's /chat/completions, so one small
client serves them all.

Only the fixed addresses below are ever used. The models are the ones below too, but for code OpenRouter's and Mistral's free ones are read from
their own lists (core/free_models.py) and NVIDIA's from the account (core/nvidia_account.py). Keys stay in memory/config_manager (encrypted); no prompt and no key is
written to a log or to the usage numbers.
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from core import local_brain
from core.swallowed import note as _swallowed

PREFIX = "prov:"
JOBS = ("fast", "smart", "coding")


@dataclass(frozen=True)
class Service:
    """One service: where it answers, where its key comes from, and which of its free models does which job."""
    id: str
    name: str
    about: str
    url: str
    key_page: str = ""
    key_start: str = ""
    models: dict = field(default_factory=dict)
    local: bool = False


SERVICES = (
    Service("freellmapi", "FreeLLMAPI", "Bu bilgisayarda çalışan program: birçok ücretsiz servisi tek adreste toplar, kotası olanı kendi seçer.",
            "", "https://github.com/tashfeenahmed/freellmapi", "freellmapi-",
            {"fast": ("auto",), "smart": ("auto",), "coding": ("auto",)}),
    Service("nvidia", "NVIDIA Build", "Kod yazmada en güçlü ücretsiz modeller (Kimi K3.1 Pro, GLM, MiniMax, Step).",
            "https://integrate.api.nvidia.com/v1", "https://build.nvidia.com/settings/api-keys", "nvapi-",
            {"fast": ("nvidia/nemotron-3.5-lightning-30b-a3b",), "smart": ("nvidia/nemotron-3-super-120b-a12b",)}),
    Service("groq", "Groq", "En hızlı yanıt veren; kısa işler için.",
            "https://api.groq.com/openai/v1", "https://console.groq.com/keys", "gsk_",
            {"fast": ("openai/gpt-oss-20b", "qwen/qwen3.8-27b", "openai/gpt-oss-120b"),
             "smart": ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"),
             "coding": ("openai/gpt-oss-120b", "qwen/qwen3.8-27b")}),
    Service("cloudflare", "Cloudflare", "Her gün yenilenen ücretsiz hak. Anahtarın yanında hesap kimliği de ister.",
            "", "https://dash.cloudflare.com/profile/api-tokens", "",
            {"fast": ("@cf/openai/gpt-oss-20b",), "smart": ("@cf/openai/gpt-oss-120b",), "coding": ("@cf/openai/gpt-oss-120b",)}),
    Service("openrouter", "OpenRouter", "Tek anahtarla birçok ücretsiz model (GLM, Particle, Intellect). Günde 50 istek; bazı modeller yazdıklarını eğitimde kullanır.",
            "https://openrouter.ai/api/v1", "https://openrouter.ai/keys", "sk-or-",
            {"fast": ("openrouter/free",), "smart": ("openrouter/free",), "coding": ("openrouter/free",)}),
    Service("mistral", "Mistral", "Kart istemeyen ücretsiz kip. Yazdıkların eğitimde kullanılabilir; Mistral'in Privacy sayfasından kapatılır.",
            "https://api.mistral.ai/v1", "https://console.mistral.ai/api-keys", "",
            {"fast": ("mistral-small-latest",), "smart": ("mistral-small-latest",), "coding": ("mistral-small-latest",)}),
    Service("zai", "Z.ai", "GLM'in kendi sitesi; Flash modeli ücretsiz. Bir anda tek istek alır, yedek olarak iyidir.",
            "https://api.z.ai/api/paas/v4", "https://z.ai/manage-apikey/apikey-list", "",
            {"fast": ("glm-4.7-flash",), "smart": ("glm-4.7-flash",), "coding": ("glm-4.7-flash",)}),
    Service("yerel", "Bu bilgisayardaki hızlı model", "Qwen 4, internetsiz ve kotasız. Skydive'da basit işleri Gemini'yi beklemeden yapar. Bir kez yaklaşık 29 GB indirir; 8 GB ekran kartı ve 24 GB bellek ister.",
            "http://127.0.0.1:47871/v1", "https://github.com/ggml-org/llama.cpp", local=True),
    Service("ollama", "Ollama", "Bilgisayarında, internetsiz. Yazdıkların dışarı çıkmaz; hızı bilgisayarına bağlıdır.",
            "http://127.0.0.1:11434/v1", "https://ollama.com/download", local=True),
)
BY_ID = {s.id: s for s in SERVICES}
# For code the strongest come first; Groq's free tokens a minute are over after two or three steps of it.
_CODING_ORDER = ("nvidia", "openrouter", "freellmapi", "mistral", "cloudflare", "groq", "zai", "yerel", "ollama")


# ── what is connected ────────────────────────────────────────────────────────

def _slot(service: str) -> str:
    return "openai_compat@" + service                    # the name these settings have always been saved under


def saved(service: str) -> dict:
    from memory.config_manager import get_provider_config
    return get_provider_config(_slot(service))


def key(service: str) -> str:
    if service == "nvidia":
        from core import nvidia_account
        return nvidia_account.api_key()
    return str(saved(service).get("api_key") or "").strip()


def cloudflare_base(value) -> str:
    """The official address of one account, from its id or from the address itself; '' for anything else."""
    value = str(value or "").strip().rstrip("/")
    if re.fullmatch(r"[0-9a-fA-F]{32}", value):
        value = "https://api.cloudflare.com/client/v4/accounts/" + value + "/ai/v1"
    if re.fullmatch(r"https://api\.cloudflare\.com/client/v4/accounts/[0-9a-fA-F]{32}/ai/v1", value):
        return value
    return ""


def base(service: str) -> str:
    """Where this service answers. Never an address written into the settings by something else."""
    if service == "cloudflare":
        return cloudflare_base(saved(service).get("base_url"))
    if service == "freellmapi":
        from core import freellmapi
        return freellmapi.base_url("")
    return BY_ID[service].url


def connected(service: str) -> bool:
    """Its key (and what else it needs) is saved."""
    if service in ("ollama", "yerel"):
        return bool(str(saved(service).get("model") or "").strip())
    if service == "cloudflare" and not base(service):
        return False
    return bool(key(service))


def is_on(service: str) -> bool:
    return connected(service) and saved(service).get("off") is not True


def save(service: str, **values) -> None:
    """api_key, account (Cloudflare), model (Ollama), off, sees."""
    from memory.config_manager import save_provider_config
    if service not in BY_ID:
        raise ValueError("Bilinmeyen servis")
    if "account" in values:
        account = str(values.pop("account") or "").strip()
        values["base_url"] = cloudflare_base(account)
        if account and not values["base_url"]:
            raise ValueError("Hesap kimliği 32 harf ve rakamdan oluşur.")
    if service == "nvidia" and "api_key" in values:
        from memory.config_manager import get_plugin_config, save_plugin_config
        if get_plugin_config("coding").get("nvidia_key"):
            save_plugin_config("coding", {"nvidia_key": ""})             # one key, in one place
    save_provider_config(_slot(service), values)


def order() -> list[str]:
    """Which is asked first: the user's own order, the rest behind it."""
    from memory.config_manager import get_provider_order
    mine = [s for s in get_provider_order() if s in BY_ID]
    return mine + [s.id for s in SERVICES if s.id not in mine]


def move(service: str, by: int) -> list[str]:
    from memory.config_manager import save_provider_order
    row = order()
    i = row.index(service)
    j = max(0, min(len(row) - 1, i + by))
    row.insert(j, row.pop(i))
    save_provider_order(row)
    return row


def models(service: str, job: str) -> tuple[str, ...]:
    if service == "yerel":
        return (local_brain.NAME,) if local_brain.ready() else ()      # it runs only while Skydive does; closed it is not in the line
    if service == "ollama":
        name = str(saved(service).get("model") or "").strip()
        return (name,) if name else ()
    if service == "nvidia" and job == "coding":
        from core import nvidia_account
        return tuple(nvidia_account.available_models(key(service)))
    if service in ("openrouter", "mistral") and job == "coding":
        from core import free_models
        return free_models.coding(service, key(service))
    return BY_ID[service].models.get(job, ())


def specs(job: str = "smart") -> list[tuple[str, str, str, str]]:
    """(service, model, address, key) for one kind of job, first to last. Empty when nothing is connected."""
    from memory.config_manager import get_provider_order
    row = [s for s in (_CODING_ORDER if job == "coding" and not get_provider_order() else order()) if is_on(s)]
    if job != "coding" and len(row) > 1:
        row.sort(key=lambda s: s in ("ollama", "yerel") and s not in get_provider_order())      # the slow one on this computer last, unless placed
    out = []
    for service in row:
        address = base(service)
        if address:
            out += [(service, model, address, key(service)) for model in models(service, job)]
    return out


def rung(spec) -> str:
    return f"{PREFIX}{spec[0]}:{spec[1]}"


def spec_of(name: str):
    """The spec behind a ladder name, or None when it is not connected any more."""
    service, _, model = name[len(PREFIX):].partition(":")
    if service not in BY_ID or not is_on(service) or not base(service):
        return None
    return service, model, base(service), key(service)


# ── asking ───────────────────────────────────────────────────────────────────

def to_content(parts: list) -> Any:
    """Gemini `parts` -> an OpenAI message `content`.

    The app builds image payloads as `{"inline_data": {"mime_type", "data"}}`,
    with the data already base64 — see `_flush_pending_vision` in main.py and
    `_to_live_parts` in core/gemini.py. OpenAI wants the same bytes as a data
    URI, so this is a reshape rather than a re-encode.

    Text-only content is returned as a bare string, not a one-element list.
    Several local servers accept only the string form for plain text, and every
    server accepts it, so it is the safer of the two shapes.
    """
    out: list[dict] = []
    texts: list[str] = []
    for p in parts or []:
        if isinstance(p, str):
            texts.append(p)
            out.append({"type": "text", "text": p})
            continue
        if not isinstance(p, dict):
            mod = type(p).__module__ or ""
            if mod.startswith("PIL.") and hasattr(p, "size"):      # a picture handed over unconverted
                from core.gemini import image_part
                p = image_part(p)
            # An SDK Part object.
            blob = getattr(p, "inline_data", None)
            if blob is not None:
                data = getattr(blob, "data", None)
                mime = getattr(blob, "mime_type", None) or "image/png"
                if isinstance(data, bytes):
                    import base64
                    data = base64.b64encode(data).decode("ascii")
                out.append({"type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{data}"}})
                continue
            txt = getattr(p, "text", None)
            if txt:
                texts.append(txt)
                out.append({"type": "text", "text": txt})
            continue
        if "text" in p:
            texts.append(p["text"])
            out.append({"type": "text", "text": p["text"]})
        elif "inline_data" in p:
            blob = p["inline_data"]
            data = blob.get("data")
            mime = blob.get("mime_type") or "image/png"
            if isinstance(data, bytes):
                import base64
                data = base64.b64encode(data).decode("ascii")
            out.append({"type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{data}"}})

    if len(out) == len(texts):
        return "\n".join(texts)
    return out


def _json_schema(node: Any) -> Any:
    """Gemini's schema -> plain JSON Schema.

    Recursive because `properties`, `items` and the arrays inside them nest, and
    a type left upper case three levels down fails exactly as loudly as one at
    the top. Anything that is not a dict or list is returned untouched, so
    enums, descriptions, defaults and numbers pass through as they are.
    """
    if isinstance(node, list):
        return [_json_schema(v) for v in node]
    if not isinstance(node, dict):
        return node

    out: dict[str, Any] = {}
    for k, v in node.items():
        if k == "type" and isinstance(v, str):
            out[k] = v.lower()
        elif k in ("properties", "items", "any_of", "anyOf", "$defs"):
            out[k] = _json_schema(v)
        elif isinstance(v, (dict, list)):
            out[k] = _json_schema(v)
        else:
            out[k] = v

    # An OBJECT with no properties is legal in Gemini and several
    # OpenAI-compatible servers reject it, so give it the empty map it wants.
    if out.get("type") == "object" and "properties" not in out:
        out["properties"] = {}
    return out


def to_tools(decls) -> list[dict]:
    """FRIDAY's tool declarations in OpenAI's shape."""
    return [{"type": "function", "function": {"name": d["name"], "description": d.get("description", ""),
                                              "parameters": _json_schema(d.get("parameters") or {"type": "OBJECT", "properties": {}})}}
            for d in decls or () if d.get("name")]


@dataclass
class Call:
    """One tool the model asked for."""
    id: str
    name: str
    args: dict


def _calls(raw) -> list[Call]:
    out = []
    for i, c in enumerate(raw or ()):
        fn = (c or {}).get("function") or {}
        if not fn.get("name"):
            continue
        text = str(fn.get("arguments") or "{}").strip() or "{}"
        try:
            args = json.loads(text)
        except ValueError:                                  # the name is usually right and the object inside usually whole
            try:
                args = json.loads(text[text.find("{"):text.rfind("}") + 1])
            except ValueError:
                args = {}
        out.append(Call(c.get("id") or f"call_{i}", fn["name"], args if isinstance(args, dict) else {"value": args}))
    return out


def complete(spec, messages: list[dict], tools: list[dict] | None = None, *, timeout: float = 60.0,
             temperature: float | None = None) -> tuple[str, list[Call]]:
    """One answer of one service. Raises with the status in front ("429 …"), which core/gemini.py reads and rests that model by."""
    import httpx
    service, model, address, secret = spec
    body: dict[str, Any] = {"model": model, "messages": messages, "stream": False}
    if tools:
        body.update(tools=tools, tool_choice="auto")
    if temperature is not None:
        body["temperature"] = temperature
    if service == "yerel":
        body["chat_template_kwargs"] = {"enable_thinking": False}
    if service == "cloudflare":
        body["max_tokens"] = 16384                          # left out, Cloudflare stops every answer at 256 tokens
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {secret}"} if secret else {})}
    # A proxy set for the whole machine must not be asked for a server on this machine.
    with httpx.Client(timeout=timeout, trust_env="127.0.0.1" not in address) as http:
        r = http.post(f"{address}/chat/completions", headers=headers, json=body)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {_terse(r.text)}")
    data = r.json()
    record_usage(service, model, data.get("usage"))
    msg = (data.get("choices") or [{}])[0].get("message") or {}
    return msg.get("content") or "", _calls(msg.get("tool_calls"))


def stream_here(contents: list, timeout: float = 120.0):
    """The answer of the model on this computer (Ollama), piece by piece. Nothing is sent anywhere else, whatever happens: when it is not
    set up, closed or silent, nothing is yielded. A model that cannot see is asked again with the words alone."""
    import httpx
    name, address = str(saved("ollama").get("model") or "").strip(), BY_ID["ollama"].url
    if local_brain.ready() and is_on("yerel"):
        name, address = local_brain.NAME, BY_ID["yerel"].url
    if not name:
        print("[Beyinler] yerel beyin seçili ama Ollama modeli yok (Ayarlar → Zekâ)")
        return
    if not re.match(r"https?://(?:127\.0\.0\.1|localhost|\[::1\])(?::|/)", address):
        return
    words = [p for p in contents if isinstance(p, str)]
    for given in ([contents, words] if len(words) < len(contents) else [contents]):
        said = False
        try:
            body = {"model": name, "stream": True, "messages": [{"role": "user", "content": to_content(given)}],
                    **({"chat_template_kwargs": {"enable_thinking": False}} if name == local_brain.NAME else {})}
            with httpx.Client(timeout=timeout, trust_env=False) as http, http.stream("POST", f"{address}/chat/completions", json=body, headers=({"Authorization": f"Bearer {local_brain.secret()}"} if name == local_brain.NAME else {})) as r:
                if r.status_code >= 400:
                    raise RuntimeError(f"{r.status_code} {_terse(r.read().decode('utf-8', 'replace'))}")
                for line in r.iter_lines():
                    if not line.startswith("data:") or line.strip() == "data: [DONE]":
                        continue
                    piece = ((json.loads(line[5:]).get("choices") or [{}])[0].get("delta") or {}).get("content")
                    if piece:
                        said = True
                        yield piece
            if said:
                return
        except Exception as exc:                            # noqa: BLE001 - told in the log; the caller hears silence
            print(f"[Beyinler] Ollama: {type(exc).__name__}: {str(exc)[:160]}")
            if said or isinstance(exc, httpx.TransportError):
                return


def _terse(text: str, limit: int = 160) -> str:
    """A server's error body, reduced to something a person can read.

    Local servers return HTML error pages and hosted ones return nested JSON;
    both are hundreds of characters of nothing when they reach a log line.
    """
    text = " ".join((text or "").split())
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            err = obj.get("error", obj)
            if isinstance(err, dict):
                text = str(err.get("message") or err)
            else:
                text = str(err)
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return text[:limit] + ("..." if len(text) > limit else "")


# ── the Beyinler page: does it work ──────────────────────────────────────────

_PIXEL = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
          "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def _plain(service: str, exc: Exception) -> str:
    """What went wrong, for a person; never the service's own text, which can hold the key."""
    said = str(exc)
    code = re.match(r"^(\d{3})\b", said)
    name = BY_ID[service].name
    if code:
        n = int(code[1])
        if n in (401, 403):
            return "Anahtar kabul edilmedi. Yeni bir anahtar alıp yapıştır."
        if n == 402:
            return "Ücretsiz hak bitmiş."
        if n == 429:
            return "Şu an sınırda. FRIDAY sıradakine geçer, sonra buna döner."
        if n == 404:
            return "Bu modeli hesabında bulamadı."
        return f"{name} şu an yanıt veremiyor ({n}). Birazdan yeniden dene."
    if service == "freellmapi":
        return "Program kapalı görünüyor. FreeLLMAPI'yi aç, sonra yeniden dene."
    if service == "yerel":
        return local_brain.why() or "Model açık değil; Skydive açılınca kendisi açılır."
    if service == "ollama":
        return "Ollama açık değil. Programı aç, sonra yeniden dene."
    return "Ulaşılamadı. İnternetini kontrol et."


def check(service: str) -> tuple[bool, str]:
    """Ask it one word, and whether it can see a picture. (works, one line for the page)"""
    if not connected(service):
        return False, "Anahtar kayıtlı değil."
    if service == "freellmapi":
        from core import freellmapi
        if not freellmapi.running():
            freellmapi.start(wait=20)
    if service == "yerel" and not local_brain.ready() and not local_brain.start(wait=180):
        return False, f"Açılamadı: {local_brain.why()}."
    last: Exception | None = None
    for model in dict.fromkeys(models(service, "fast") + models(service, "smart") + models(service, "coding")):
        spec = (service, model, base(service), key(service))
        started = time.monotonic()
        try:
            complete(spec, [{"role": "user", "content": "Reply with the single word: ok"}], timeout=30)
        except Exception as exc:                            # noqa: BLE001 - said on the page in plain words
            last = exc
            if str(exc)[:3] in ("401", "403", "402"):
                break
            continue
        took = time.monotonic() - started
        try:
            complete(spec, [{"role": "user", "content": [{"type": "text", "text": "Reply with one word: ok"},
                                                          {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_PIXEL}"}}]}], timeout=25)
            sees = model
        except Exception:                                   # noqa: BLE001 - it takes words only
            sees = ""
        save(service, sees=sees)
        return True, f"Çalışıyor, {took:.1f} saniyede yanıt verdi".replace(".", ",", 1) + (". Resim de görüyor." if sees else ".")
    return False, _plain(service, last or RuntimeError("404"))


def ollama_models() -> list[str]:
    """What is installed in Ollama on this computer; [] when it is closed."""
    import httpx
    try:
        with httpx.Client(timeout=3, trust_env=False) as http:
            rows = http.get(BY_ID["ollama"].url + "/models").json().get("data") or []
        return sorted(str(r.get("id")) for r in rows if r.get("id"))
    except Exception as exc:                                # noqa: BLE001 - closed: the page says to open it
        _swallowed(exc)
        return []


def seeing() -> list[tuple[str, str, str, str]]:
    """The services that said they can see a picture, for when Gemini cannot look at one."""
    return [(s, str(saved(s)["sees"]), base(s), key(s)) for s in order() if is_on(s) and saved(s).get("sees") and base(s)]


def words_only(contents) -> bool:
    return isinstance(contents, str) or (isinstance(contents, (list, tuple)) and all(isinstance(x, str) for x in contents))


# ── how much was used today ──────────────────────────────────────────────────

_lock = threading.Lock()
_day = [""]
_usage: dict[str, dict] = {}


def _roll_day() -> None:
    today = datetime.now(timezone.utc).date().isoformat()
    if _day[0] != today:
        _usage.clear()
        _day[0] = today


def record_usage(service: str, model: str, usage) -> None:
    if not isinstance(usage, dict):
        usage = {}

    def count(name):
        try:
            return max(0, int(usage.get(name) or 0))
        except (TypeError, ValueError, OverflowError):
            return 0
    with _lock:
        _roll_day()
        row = _usage.setdefault(service, {"requests": 0, "tokens": 0, "model": model})
        row["requests"] += 1
        row["tokens"] += count("total_tokens") or count("prompt_tokens") + count("completion_tokens")
        row["model"] = model


def used_today(service: str) -> dict:
    """{'requests', 'tokens', 'model'} since midnight (UTC), in this run; {} when not asked yet."""
    with _lock:
        _roll_day()
        return dict(_usage.get(service) or {})
