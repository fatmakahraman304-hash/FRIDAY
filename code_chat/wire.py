"""What travels between the chat and the model's server: words that arrive as they are written, and pictures.

core/friday_agent.py builds one request and waits for one answer. attach() puts this module between them, in the
conversation's own copy of the agent: the request is sent as a stream, the pieces are reported while they come, and the
finished answer is handed back in exactly the shape the agent already reads. A server that does not stream is still read.
"""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.request

PICTURE = re.compile(r"\[\[gorsel:([0-9a-f]{10})\]\]")
LONGEST = 900.0                   # seconds one answer may take
_SEES = re.compile(r"gemini|openai|anthropic|claude|gpt-[4-9]|\bvl\b|-vl-|vision|pixtral|llava|omni|llama-4|scout|maverick|"
                   r"gemma-[34]|kimi-k3|glm-5\.3-flash|minimax-m3\.1|step-5|particle-1|qwen[\d.]*-?vl", re.I)


def sees(name: str) -> bool:
    """Can this model look at a picture? Unknown means no: then a model that can describes it."""
    return bool(_SEES.search(name or "")) and "gpt-oss" not in (name or "").lower()      # "openai/gpt-oss" reads words only


def quick(name: str) -> bool:
    """A small model that answers fast."""
    return bool(re.search(r"flash|(?<!ge)mini|haiku|instant|lite|small|nano|(?<!\d)(?:[1-9]|1\d|20)b\b", name or "", re.I))


def model_name(name: str) -> tuple[str, str]:
    """"NVIDIA (z-ai/glm-5.3)" → ("glm-5.3", "NVIDIA")"""
    m = re.match(r"(.*?)\s*\((.+)\)$", name)
    if m:
        return m.group(2).rsplit("/", 1)[-1], m.group(1).replace("FREE ", "")
    who, _space, what = name.partition(" ")
    return (what, who) if what else (name, "")


def called(name: str) -> str:
    """How a model is named in a sentence: "gpt-oss-120b (cloudflare)"."""
    what, who = model_name(name)
    return f"{what} ({who})" if who else what


def cut_short(said) -> bool:
    """The answer was longer than the model may write."""
    return bool(re.search(r"token sınırında|MAX_TOKENS|parametreleri bozuk", str(said)))


def passing(said) -> bool:
    """Trouble that goes away by itself: a limit for the moment, a busy server, a lost connection."""
    why, _rest = trouble(said)
    return bool(re.search(r"\((?:429|5\d\d)\)|süresinde yanıt|ulaşılamadı", why))


def trouble(said: str) -> tuple[str, float]:
    """(why a model did not answer, in plain words; how many seconds the others should go before it)."""
    text = str(said)
    code = re.search(r"^\s*([45]\d\d)\b|\bAPI ([45]\d\d)\b", text)            # not any number: model names carry them too
    code, low = (code.group(1) or code.group(2)) if code else "", text.lower()
    if code == "404":
        return "bu model senin hesabına kapalı ya da kaldırılmış", 7 * 86400
    if code == "401":
        return "anahtar geçersiz, yenisini gir (401)", 3600
    if code == "403":
        why = "sunucu ağını reddetti, VPN açıksa kapat" if "ağ reddedildi" in low or "network settings" in low else "sunucu isteği reddetti; anahtarı ya da hesabı kontrol et"
        named = re.search(r"API 403 \(([a-z_]+)\)", text)
        return why + (f" (403, {named.group(1)})" if named else " (403)"), 3600
    if code == "402":
        return "hesapta kredi yok (402)", 86400
    if code == "429":
        return "ücretsiz sınırı doldu (429)", 600
    if code in ("500", "502", "503", "504", "529"):
        return f"sunucu şu an çok yoğun, biraz sonra yeniden dene ({code})", 300
    if code == "413":
        return "iş bu ücretsiz modele büyük geldi (413)", 1800
    if "token sınırında kesildi" in low:
        return "yanıtı yarıda kesildi", 0.0
    if "timed out" in low or "timeout" in low or "zaman aşımı" in low:
        return "süresinde yanıt gelmedi", 600
    if low.startswith("freellmapi programı kapalı"):
        return text, 300
    if "freellmapi" in low and "bağlantı" in low:
        return "FreeLLMAPI programı kapalı", 300
    if "bağlantı" in low or "urlopen" in low or "getaddrinfo" in low:
        return "sunucuya ulaşılamadı", 300
    return " ".join(text.split())[:140], 0.0


class Broken(RuntimeError):
    """The stream ended before the answer did."""


# ── pictures ─────────────────────────────────────────────────────────────────
def _split(text: str, look) -> list:
    """["words", (mime, bytes) or "words about the picture", ...]"""
    out, at = [], 0
    for m in PICTURE.finditer(text):
        got = look(m.group(1))
        if got is None:
            continue
        if text[at:m.start()].strip():
            out.append(text[at:m.start()])
        out.append(got)
        at = m.end()
    if text[at:].strip() or not out:
        out.append(text[at:])
    return out


def with_pictures(url: str, body: dict, look) -> dict:
    """The same request with every picture mark in the user's words turned into the picture, the way this server wants it."""
    b64 = lambda data: base64.b64encode(data).decode()                                  # noqa: E731
    if ":generateContent" in url:
        shape = (lambda t: {"text": t}, lambda m, d: {"inlineData": {"mimeType": m, "data": b64(d)}})
        for c in body.get("contents") or []:
            if c.get("role") == "user":
                c["parts"] = [q for p in c["parts"] for q in (_shaped(p["text"], look, *shape) if "text" in p else [p])]
    elif url.endswith("/responses"):
        for item in body.get("input") or []:
            if item.get("role") == "user" and isinstance(item.get("content"), str) and PICTURE.search(item["content"]):
                item["content"] = _shaped(item["content"], look, lambda t: {"type": "input_text", "text": t},
                                          lambda m, d: {"type": "input_image", "image_url": f"data:{m};base64,{b64(d)}"})
    elif url.endswith("/messages"):
        for msg in body.get("messages") or []:
            if msg.get("role") == "user" and isinstance(msg.get("content"), list):
                msg["content"] = [q for p in msg["content"] for q in (_shaped(
                    p["text"], look, lambda t: {"type": "text", "text": t},
                    lambda m, d: {"type": "image", "source": {"type": "base64", "media_type": m, "data": b64(d)}})
                    if p.get("type") == "text" else [p])]
    else:
        for msg in body.get("messages") or []:
            if msg.get("role") == "user" and isinstance(msg.get("content"), str) and PICTURE.search(msg["content"]):
                parts = _split(msg["content"], look)
                if all(isinstance(p, str) for p in parts):
                    msg["content"] = "\n".join(parts)
                else:
                    msg["content"] = [{"type": "text", "text": p} if isinstance(p, str) else
                                      {"type": "image_url", "image_url": {"url": f"data:{p[0]};base64,{b64(p[1])}"}} for p in parts]
    return body


def _shaped(text, look, words, picture) -> list:
    return [words(p) if isinstance(p, str) else picture(*p) for p in _split(text, look)]


# ── answers that come in pieces ──────────────────────────────────────────────
def _events(reply, stopped):
    """Each `data:` of an event stream, parsed."""
    end, lines = time.monotonic() + LONGEST, []
    for raw in reply:
        stopped()
        if time.monotonic() > end:
            raise Broken("yanıt çok uzun sürdü")
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if line.startswith("data:"):
            lines.append(line[5:].lstrip())
        elif not line and lines:
            text, lines = "\n".join(lines), []
            if text == "[DONE]":
                yield None
                return
            yield json.loads(text)
    if lines and "\n".join(lines) != "[DONE]":
        yield json.loads("\n".join(lines))


def _chat(events, say) -> dict:
    words, calls, why, usage, done = [], [], None, None, False
    for e in events:
        if e is None:
            done = True
            break
        if e.get("error"):
            return {"error": e["error"]}
        usage = e.get("usage") or usage
        for ch in (e.get("choices") or [])[:1]:
            d = ch.get("delta") or {}
            if isinstance(d.get("content"), str) and d["content"]:
                words.append(d["content"])
                say(d["content"])
            for c in d.get("tool_calls") or []:
                at = c.get("index")
                if at is None:
                    at = len(calls) if c.get("id") or not calls else len(calls) - 1
                while len(calls) <= at:
                    calls.append({"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                f = c.get("function") or {}
                calls[at]["id"] = c.get("id") or calls[at]["id"]
                calls[at]["function"]["name"] += f.get("name") or ""
                calls[at]["function"]["arguments"] += f.get("arguments") or ""
            why = ch.get("finish_reason") or why
    if not done and not why:
        raise Broken("yanıt yarıda kesildi")
    return {"choices": [{"message": {"content": "".join(words), "tool_calls": [c for c in calls if c["function"]["name"]]},
                         "finish_reason": why}], "usage": usage}


def _gemini(events, say) -> dict:
    parts, why, last = [], "", {}
    for e in events:
        if e is None:
            break
        last = e
        for cand in (e.get("candidates") or [])[:1]:
            for p in (cand.get("content") or {}).get("parts") or []:
                if p.get("text") and not p.get("thought"):
                    say(p["text"])
                before = parts[-1] if parts else None
                if before is not None and set(p) <= {"text", "thought"} and set(before) <= {"text", "thought"} \
                        and p.get("thought") == before.get("thought"):
                    before["text"] = before.get("text", "") + p.get("text", "")
                else:
                    parts.append(p)
            why = cand.get("finishReason") or why
    if not why:
        if last.get("candidates") or parts:
            raise Broken("yanıt yarıda kesildi")
        return last
    return {"candidates": [{"content": {"parts": parts}, "finishReason": why}], "usageMetadata": last.get("usageMetadata")}


def _claude(events, say) -> dict:
    msg, blocks, inputs, done = {}, {}, {}, False
    for e in events:
        if e is None:
            break
        kind = e.get("type")
        if kind == "message_start":
            msg = e.get("message") or {}
        elif kind == "content_block_start":
            blocks[e["index"]] = dict(e["content_block"])
        elif kind == "content_block_delta":
            d, b = e["delta"], blocks[e["index"]]
            if d["type"] == "text_delta":
                b["text"] = b.get("text", "") + d["text"]
                say(d["text"])
            elif d["type"] == "input_json_delta":
                inputs[e["index"]] = inputs.get(e["index"], "") + d["partial_json"]
            elif d["type"] == "thinking_delta":
                b["thinking"] = b.get("thinking", "") + d["thinking"]
            elif d["type"] == "signature_delta":
                b["signature"] = d["signature"]
        elif kind == "message_delta":
            msg.update(e.get("delta") or {})
            msg["usage"] = {**(msg.get("usage") or {}), **(e.get("usage") or {})}
        elif kind == "message_stop":
            done = True
        elif kind == "error":
            return {"type": "error", "error": e.get("error")}
    if not done:
        raise Broken("yanıt yarıda kesildi")
    for i, text in inputs.items():
        blocks[i]["input"] = json.loads(text) if text.strip() else {}
    return {**msg, "content": [blocks[i] for i in sorted(blocks)]}


def _responses(events, say) -> dict:
    for e in events:
        if e is None:
            break
        kind = e.get("type")
        if kind == "response.output_text.delta":
            say(e.get("delta") or "")
        elif kind in ("response.completed", "response.incomplete", "response.failed"):
            return e["response"]
        elif kind == "error":
            return {"error": e.get("error") or e.get("message") or "hata"}
    raise Broken("yanıt yarıda kesildi")


def attach(agent, look, say, stopped, count=lambda _told: None) -> None:
    """From now on this copy of the agent talks through here. look(id) → (mime, bytes) | words | None; say(piece); stopped() may raise;
    count(what the server says the answer cost)."""
    plain = agent._http_json

    def ask(url, body, headers, timeout=180):
        got = talk(url, body, headers, timeout)
        if body is not None:
            count(got.get("usage") or got.get("usageMetadata"))
        return got

    def talk(url, body, headers, timeout=180):
        if body is None:
            return plain(url, body, headers, timeout)
        body = with_pictures(url, body, look)
        if ":generateContent" in url:
            to, sent, read = url.replace(":generateContent", ":streamGenerateContent?alt=sse"), body, _gemini
        else:
            to, sent = url, {**body, "stream": True}
            read = _responses if url.endswith("/responses") else _claude if url.endswith("/messages") else _chat
        from core import tls
        req = urllib.request.Request(to, data=json.dumps(sent).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Accept": "text/event-stream, application/json",
                                              "User-Agent": agent.AGENT_NAME, **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=tls.context()) as r:      # noqa: S310 - the model addresses of the settings
                if "event-stream" not in (r.headers.get("Content-Type") or ""):
                    got = json.loads(r.read().decode("utf-8", "replace"))
                    if isinstance(got, list):                # Gemini without alt=sse: the pieces in one list
                        got = _gemini(iter(got), say)
                    if not isinstance(got, dict):
                        raise agent.BrainError("Model sunucusu beklenen yanıtı döndürmedi.")
                    return got
                return read(_events(r, stopped), say)
        except urllib.error.HTTPError as exc:
            said = exc.read().decode("utf-8", "replace")[:600]
            if exc.code in (400, 404, 405, 415, 422) and "stream" in said.lower():
                return plain(url, body, headers, timeout)
            raise agent.BrainError(f"{exc.code} {said}") from None
        except (Broken, ValueError, KeyError, TypeError, OSError) as exc:
            raise agent.BrainError(str(exc)[:300] or type(exc).__name__) from None
    agent._http_json = ask
