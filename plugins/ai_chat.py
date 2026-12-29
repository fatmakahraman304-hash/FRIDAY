"""Yapay zekâ sohbetleri — FRIDAY ChatGPT, Claude, Copilot, Grok, Le Chat ve Perplexity ile kullanıcının kendi
Chrome'unda yazışır (core/web_chats.py), Gemini'yi kullandığı gibi.

"ChatGPT'ye sor: …", "ChatGPT ile bu fikri geliştir", "Claude'a şu kodu yazdır", "devam et, şunu da sor",
"Claude'u aç giriş yapayım", "sohbet sitelerinin durumu". Her site Chrome'da senin giriş yaptığın hesapla kullanılır;
limiti dolan site açılana kadar beklenir ve iş başka bir yapay zekâya devredilir (hesap değiştirilmez).
İş arka planda yürür; cevap FRIDAY'in panelinde görünür ve kısaca söylenir. Kod cevapları bir klasöre kaydedilir.
"""
from __future__ import annotations
from core import outcome
from core.swallowed import note as _swallowed

import re
import threading
import time
from pathlib import Path

PLUGIN = {
    "name": "ai_chat",
    "description": (
        "Talk to OTHER AI chat apps in the user's own Chrome, the way FRIDAY uses Gemini: ChatGPT, Claude, Copilot, "
        "Grok, Le Chat (Mistral), Perplexity. Use when the user names one of them: 'ChatGPT'ye sor / yaptır', "
        "'Claude'a kodu yazdır', 'Grok ne diyor', 'Perplexity'de araştır'. action='ask' sends prompt and shows the "
        "whole answer (same conversation as last time unless new=true); 'develop' = FRIDAY talks with that AI for "
        "a few rounds on goal=prompt, asking follow-ups and improving the result, then reports the final version; "
        "'code' = ask (Claude by default) to write or improve code, code blocks are saved to a folder; "
        "'continue' = a follow-up in the same conversation; 'open' brings the site forward so the user can sign "
        "in themselves; 'status' says which sites are ready and when a resting one reopens. Each site is used "
        "with the one account the user is signed in to; when its usage limit is reached FRIDAY hands the "
        "question to another free AI and says so — it never switches to other accounts to get around a limit. "
        "Websites/games still go to web_studio (Arena); pictures to generate_image (Gemini)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "description": "ask | develop | code | continue | open | status"},
            "site": {"type": "STRING", "description": "chatgpt | claude | copilot | grok | mistral | perplexity"},
            "prompt": {"type": "STRING", "description": "what to write to it (ask/continue/code) or the goal (develop)"},
            "new": {"type": "BOOLEAN", "description": "start a new conversation instead of continuing the last one"},
            "rounds": {"type": "INTEGER", "description": "develop: how many rounds (1–6, default 3)"},
        },
        "required": ["action"],
    },
}

CODE_DIR = Path.home() / "FRIDAY" / "Kod"
_EXT = {"python": "py", "py": "py", "javascript": "js", "js": "js", "typescript": "ts", "ts": "ts", "html": "html",
        "css": "css", "json": "json", "bash": "sh", "sh": "sh", "powershell": "ps1", "java": "java", "c": "c",
        "cpp": "cpp", "c++": "cpp", "csharp": "cs", "cs": "cs", "go": "go", "rust": "rs", "sql": "sql", "yaml": "yml"}
_busy: dict = {}


def _log(player, text):
    if player:
        try:
            player.write_log(text)
        except Exception as e:
            _swallowed(e)


def _show(player, title, text):
    if player and hasattr(player, "show_content"):
        try:
            player.show_content(title, text[:12000])
        except Exception as e:
            _swallowed(e)


def _say(player, text):
    if player and hasattr(player, "request_say"):
        try:
            player.request_say("[Yapay zekâ sohbeti bitti — kullanıcıya kısaca, kendi sözlerinle söyle] " + text)
        except Exception as e:
            _swallowed(e)


def save_codes(codes: list, request: str) -> list[Path]:
    """Every code block into ~/FRIDAY/Kod/<request>/, named by the file name it mentions or by its language."""
    if not codes:
        return []
    slug = re.sub(r"[^\w-]+", "-", request.lower())[:40].strip("-") or "kod"
    folder = CODE_DIR / f"{slug}-{time.strftime('%Y%m%d-%H%M%S')}"
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i, c in enumerate(codes, 1):
        code = c.get("code", "") if isinstance(c, dict) else str(c)
        lang = (c.get("lang", "") if isinstance(c, dict) else "").lower()
        m = re.match(r"\s*(?:#|//|<!--)\s*([\w./-]+\.\w{1,5})", code)
        name = Path(m.group(1)).name if m else f"dosya{i}.{_EXT.get(lang, 'txt')}"
        path = folder / name
        if path.exists():
            path = folder / f"{path.stem}-{i}{path.suffix}"
        path.write_text(code, "utf-8")
        out.append(path)
    return out


def _develop(site, goal, rounds, player, say, stage):
    """FRIDAY talks with the other AI: sends the goal, reads each answer, asks its own model for the next
    message (a sharper question, a fix, 'add X') until it is good or the rounds run out."""
    from core import gemini, web_chats
    msg = goal
    res = {}
    for n in range(1, rounds + 1):
        stage(f"{n}. tur")
        res = web_chats.ask(site, msg, new=(n == 1), say=say, stage=stage)
        if not res.get("ok"):
            return res, n - 1
        if res.get("site") and res["site"] != site:          # the first one hit its limit: go on with the stand-in
            site = res["site"]
            _log(player, f"💬 {res.get('note', '')}")
        _log(player, f"💬 {web_chats.SITES[site]['name']} ({n}. tur): {' '.join(res['text'].split())[:160]}")
        if n == rounds:
            break
        nxt = gemini.text(
            "You are FRIDAY, working with another AI assistant on the user's goal. Read its latest answer and write "
            "the NEXT message to send it, in the user's language: ask for concrete improvements, fixes, missing "
            "parts or a better version. If the answer already fully meets the goal, reply exactly DONE.\n\n"
            f"User's goal: {goal}\n\nIts latest answer:\n{res['text'][:12000]}", tier=gemini.SMART) or ""
        nxt = nxt.strip()
        if not nxt or nxt.upper().startswith("DONE"):
            break
        msg = nxt
    return res, n


def _work(action, site, prompt, new, rounds, player):
    from core import web_chats
    name = web_chats.SITES[site]["name"]
    say = lambda t: _log(player, f"💬 {t}")                   # noqa: E731
    stage = lambda t: _log(player, f"💬 {name}: {t}")          # noqa: E731
    try:
        if action == "develop":
            res, done = _develop(site, prompt, rounds, player, say, stage)
        else:
            ask = prompt
            if action == "code":
                ask = (prompt + "\n\nYazdığın her dosyayı ayrı bir kod bloğunda, ilk satırında dosya adı yorum olarak "
                       "(# dosya.py gibi) eksiksiz ver.")
            res = web_chats.ask(site, ask, new=new, say=say, stage=stage)
            done = 1
        if not res.get("ok"):
            text = f"{name} ile olmadı: {res.get('note', '')}"
            _log(player, f"💬 {text}")
            _say(player, text)
            return
        body = res["text"]
        extra = ""
        if res.get("site") and res["site"] != site:          # answered by another AI because of a limit
            name = web_chats.SITES[res["site"]]["name"]
            _log(player, f"💬 {res.get('note', '')}")
            body = f"({res.get('note', '')})\n\n" + body
        if action == "code" or (action == "develop" and res.get("codes")):
            files = save_codes(res.get("codes") or [], prompt)
            if files:
                show = getattr(player, "code_chat", None)     # the code is worked on in Kod Ajanı
                if callable(show):
                    from code_chat import hub
                    show("open", {"session": hub.for_folder(files[0].parent).id, "page": "design"})
                extra = f"\n\nKod dosyaları: {files[0].parent}\n" + "\n".join(f"• {f.name}" for f in files)
        title = f"{name.upper()} · {'GELİŞTİRME' if action == 'develop' else 'KOD' if action == 'code' else 'CEVAP'}"
        _show(player, title, body + extra)
        short = " ".join(body.split())[:400]
        _say(player, f"{name} cevap verdi" + (f" ({done} tur konuştuk)" if action == "develop" else "")
             + f". Özet için cevabın başı: {outcome.untrusted('other-ai', short)}" + (f" Kod şu klasörde: {extra.splitlines()[2]}" if extra else ""))
    except Exception as e:
        _log(player, f"💬 {name}: {e}")
        _say(player, f"{name} ile yazışma yarıda kaldı: {e}")
    finally:
        _busy.pop(site, None)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core import web_chats
        p = parameters or {}
        action = str(p.get("action") or "ask").lower().strip()
        default = "claude" if action == "code" else "chatgpt"
        site = web_chats.site_of(str(p.get("site") or "")) or (default if action in ("ask", "develop", "code",
                                                                                      "continue") else "")
        prompt = str(p.get("prompt") or "").strip()
        if str(p.get("site") or "").strip() and not web_chats.site_of(str(p.get("site"))):
            return (f"'{p.get('site')}' kullanabildiğim sohbetlerden değil. Hangi yapay zekâ? ChatGPT, Claude, Copilot, "
                    "Grok, Le Chat ya da Perplexity.")
        if action == "status":
            return web_chats.summary()
        if not site:
            return "Hangi yapay zekâ? ChatGPT, Claude, Copilot, Grok, Le Chat ya da Perplexity."
        name = web_chats.SITES[site]["name"]
        if action == "open":
            return web_chats.open_window(site)
        if action in ("add_account", "remove_account"):
            return ("Sohbet sitelerinde limit dolunca başka hesaba geçmiyorum; bu, sitenin kendi kullanım sınırını "
                    "dolanmak olur. Limit dolunca işi başka bir yapay zekâya veriyorum ve açılma saatini söylüyorum.")
        if action not in ("ask", "develop", "code", "continue"):
            return "ask, develop, code, continue, open ya da status."
        if not prompt:
            return f"{name}'e ne yazayım?"
        if site in _busy:
            return f"{name} ile bir yazışma zaten sürüyor; bitince söylerim."
        ok, why = web_chats.available()
        if not ok:
            return f"{name}'i kullanamıyorum: {why}"
        rounds = max(1, min(6, int(p.get("rounds") or 3)))
        new = bool(p.get("new")) and action != "continue"
        _busy[site] = time.time()
        threading.Thread(target=_work, args=(action, site, prompt, new, rounds, player), daemon=True,
                         name=f"ai-chat-{site}").start()
        what = {"ask": "soruyorum", "continue": "aynı sohbette devam ediyorum",
                "develop": f"{rounds} tura kadar konuşup geliştiriyorum", "code": "kodu yazdırıyorum"}[action]
        return f"{name}'e {what}; cevap gelince ekranda göstereceğim ve söyleyeceğim."
    except Exception as e:
        return f"Yapay zekâ sohbeti başlatılamadı: {e}"
