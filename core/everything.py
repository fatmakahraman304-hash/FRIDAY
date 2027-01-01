"""HER ŞEY, TEK TEK: whatever FRIDAY has, found in the code and never written down by hand, each with a row of its own in the system audit.

The feature catalogue (core/feature_catalog.py) is a list somebody keeps, so something new could be missing from it. Here nothing can be: the tools
and every single thing each of them can be asked, Kod Ajanı's commands, skills, keys and settings, the phone's tools and sheets, the agents,
the phone page's and the Chrome extension's scripts, and FRIDAY's own code. What the trials did not reach is named in its row and is no pass.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from core import audit_cover

ROOT = Path(__file__).resolve().parent.parent
OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"
FOLDERS = {"actions": "Araçlar", "code_chat": "Kod Ajanı", "core": "Çekirdek", "gui": "Pencere", "memory": "Hafıza", "plugins": "Eklentiler", "security": "Güvenlik"}
# {script: why it cannot be counted on a page of the trials}
NOT_COUNTED = {"web/sw.js": "tarayıcının arka planında çalışır; phone_weak_signal denemesi onunla açılışı dener", "web/mic-worklet.js": "ses kanalında çalışır, sayılamaz",
               "web/holo/three.bundle.js": "hazır 3D kütüphanesi, FRIDAY'in kodu değil", "web/holo/build.js": "yalnız geliştirirken kullanılır",
               "web/holo/holo.js": "Holo Masa'nın sayfası; tools/verify_holo_stage.py gerçek pencerede dener", "web/holo/forge.js": "Holo Masa'nın atölyesi; tools/verify_holo_stage.py gerçek pencerede dener", "web/holo/strength.js": "atölyenin dayanım hesabı; tests/holo_strength.test.js ders kitabı formülleriyle karşılaştırır", "web/earth/earth.js": "dünya haritasının sayfası; tools/verify_earth.py dener",
               "web/earth/layers.js": "dünya haritasının sayfası; tools/verify_earth.py dener"}


# What people call the tools that have no card of their own (or whose card names what is going on, not the tool)
NAMES = {"computer_settings": "Ses, parlaklık, pencere ve kısayollar", "native_diagnostics": "Bilgisayarın durumu ve yavaşlık nedeni", "reminder": "Hatırlatıcı", "routines": "Rutinler", "weather_report": "Hava durumu",
         "assistant_help": "Ne yapabildiğini anlatma", "awareness": "Kendiliğinden fark etme", "capabilities": "Yetenek listesi", "care_notes": "Bakım notları", "chrome_bridge": "Chrome köprüsü", "control_center": "Kontrol Merkezi",
         "day_report": "Gün raporu", "debate_room": "Tartışma odası", "friday_everywhere": "Her cihazda FRIDAY", "full_authority": "Tam yetki", "gemini_accounts": "Gemini hesapları", "hearing": "Duyma ve anlama", "holo_desk": "Holo Masa",
         "home_alerts": "Ev uyarıları", "job_control": "Acil dur ve işler", "laptop_battery": "Laptop pili", "learn_new_skill": "Yeni araç öğrenme", "learned_rules": "Öğrendiği kurallar", "memory_care": "Hafıza yedeği ve düzeltme",
         "model_check": "Model sınavı", "plugin_review": "Eklenti inceleme", "quiet_mode": "Sessiz mod", "screen_agent": "Ekran ajanı", "screen_time": "Ekran süresi", "skydive": "Skydive", "status_report": "Durum raporu",
         "studio_utilities": "Hesaplar ve karşılaştırmalar", "system_alerts": "Sistem uyarıları", "todo_list": "Yapılacaklar", "video_studio": "Video stüdyosu", "voice_volume": "FRIDAY'in ses düzeyi", "web_agent": "Web ajanı",
         "web_studio": "Web sitesi stüdyosu", "while_away": "Sen yokken olanlar", "window_flash": "Pencere yanıp sönmesi", "work_status": "Süren işler", "youtube_studio": "YouTube stüdyosu", "save_memory": "Hafızaya kaydetme",
         "recall_memory": "Hafızada arama", "screen_process": "Ekrana bakma", "close_camera": "Kamerayı kapatma", "system_status": "Sistem durumu", "undo": "Geri al", "manage_monitor": "Konu takibi",
         "github_develop": "GitHub geliştirme", "ifc_model": "IFC modeli", "autocad_live": "AutoCAD", "mcp_servers": "MCP bağlantısı", "pdf_tools": "PDF işleri", "whatsapp": "WhatsApp", "whatsapp_call": "WhatsApp araması",
         "youtube_video": "YouTube videosu", "open_app": "Uygulama açma", "send_message": "Mesaj gönderme", "file_processor": "Dosya işleme", "generate_image": "Resim çizme", "send_to_device": "Cihaza gönderme",
         "install_package": "Paket kurma", "wake_lan": "Cihaz uyandırma", "application_learning": "Uygulama öğrenme", "my_documents": "Belgelerinde arama", "normal_map": "Harita"}


def _case(title: str) -> str:
    """"AKILLI EV" → "Akıllı ev"."""
    low = title.replace("I", "ı").replace("İ", "i").lower()
    low = low.replace("frıday", "FRIDAY").replace("/ tv", "/ TV")
    return {"i": "İ", "ı": "I"}.get(low[:1], low[:1].upper()) + low[1:]


def tool_name(tool: str) -> str:
    """What people call this tool; its own name when nobody has given it one (tests/test_everything.py asks for it)."""
    from core import hud_cards
    return NAMES.get(tool) or (_case(hud_cards.ACTIONS[tool][0]) if tool in hud_cards.ACTIONS else tool)


def phone_tools() -> dict[str, str]:
    """{tool of the phone's brain: what it is for}, from the page's own scripts."""
    out = {}
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    own = app[app.index("const TOOLS = ["):]
    texts = [own[:own.index("\n  ];")], *((ROOT / "web" / f).read_text(encoding="utf-8") for f in sorted(p.name for p in (ROOT / "web").glob("*.js")))]
    for i, text in enumerate(texts):
        for m in re.finditer((r"\{ name: '(\w+)', description:\s*" if not i else r"F\.tool\(\{ name: '(\w+)', description:\s*") + r"(['\"`])((?:\\.|(?!\2).)*)", text):
            out.setdefault(m[1], re.split(r"(?<=[.:;(])\s|\s—\s", m[3].replace("\\'", "'"))[0].rstrip(".:;( ")[:90])
    return out


def phone_sheets() -> dict[str, str]:
    """{sheet of the phone page: its heading}: those written in the page and those its scripts add."""
    out, web = {}, ROOT / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    found = [(m[1], m[2]) for m in re.finditer(r'<section class="sheet" id="([\w-]+)"[^>]*>(.*?)</section>', html, re.S)]
    for p in sorted(web.glob("*.js")):
        text = p.read_text(encoding="utf-8")
        found += [(m[1], text[m.end():m.end() + 1500]) for m in re.finditer(r"\.id = '(s-[\w-]+)'", text)]
    for name, inside in found:
        head = re.search(r"<(h\d|b|strong)[^>]*>(.*?)</\1>", inside, re.S)
        out.setdefault(name, _case(" ".join(re.sub(r"<[^>]+>|\$\{[^}]*\}|[✕×]", " ", head[2]).split())[:60]) if head and re.search(r"\w", re.sub(r"<[^>]+>|\$\{[^}]*\}", "", head[2])) else name)
    return out


def scripts() -> list[str]:
    """Every script of FRIDAY's pages and of her Chrome extension."""
    return sorted(p.relative_to(ROOT).as_posix() for d in ("web", "browser_bridge") for p in (ROOT / d).rglob("*.js"))


def agents() -> list[str]:
    return sorted(p.stem for p in (ROOT / "agents").glob("*.md"))


def parts() -> list[tuple[str, str, str, str]]:
    """[(kind, name, what it is or holds, the trial that tries it)]. For a tool the trial is "" (its calls are looked up), for code "*"."""
    from code_chat import commands, extras
    from code_chat.settings_page import SECTIONS
    out = [("Araç", f"{tool_name(t)} ({t})", ", ".join(acts), "") for t, acts in sorted(audit_cover.tools().items(), key=lambda r: tool_name(r[0]))]
    out += [("Kod Ajanı komutu", "/" + name, what, "code_commands") for name, _hint, what in commands.COMMANDS]
    out += [("Kod Ajanı becerisi", "/" + name, about, "code_skills") for name, (about, _body) in extras.BUILT_IN.items()]
    out += [("Kod Ajanı kısayolu", what, keys or "tuşunu sen seçersin", "code_commands") for _id, what, keys in commands.OWN_KEYS]
    out += [("Kod Ajanı ayarları", name, "içindeki her düğme", "code_buttons") for _key, name in SECTIONS]
    out += [("Telefon aracı", name, what, "phone_tools") for name, what in sorted(phone_tools().items())]
    out += [("Telefon sayfası", f"{title} ({name})" if title != name else name, "içindeki her düğme", "phone_buttons") for name, title in phone_sheets().items()]
    out += [("Uzman ajan", name, "", "agent_list") for name in agents()]
    out += [("Betik", name, NOT_COUNTED.get(name, ""), "*") for name in scripts()]
    out += [("Kod", f"{name} ({folder}/)", "", "*") for folder, name in FOLDERS.items()]
    return out


def _defined_only() -> bool:
    return bool(os.environ.get("FRIDAY_TRIAL") or os.environ.get("FRIDAY_SELF_TEST"))


def tool_row(tool: str) -> tuple[str, str, str]:
    from core import trials
    acts = audit_cover.tools().get(tool, [])
    if _defined_only():
        return OK, "deneme tanımlı (bu ortamda çalıştırılmadı)", ""
    if tool in audit_cover.IN_SESSION:
        ok, text = trials.outcome(audit_cover.IN_SESSION[tool])
        return (OK if ok else SKIP if ok is None else FAIL), "konuşma sırasında denendi: " + text if ok else text, ""
    calls = (trials.outcomes().get(trials.COVER) or {}).get("calls")
    if not calls:
        return SKIP, "denemeler çalışmadı", ""
    did = {act for name, act in calls if name == tool}
    if not acts:
        return (OK, "denendi", "") if did else (FAIL, "hiçbir deneme bu aracı kullanmadı", "Geliştiriciye / Kod Ajanı'na bildir.")
    left = [a for a in acts if a not in did and f"{tool} {a}" not in audit_cover.NOT_HERE]
    if left:
        return FAIL, f"{len(acts) - len(left)}/{len(acts)} iş denendi; denenmeyen: {', '.join(left)}", "Geliştiriciye / Kod Ajanı'na bildir."
    return OK, f"{len(acts)} işin hepsi denendi: {', '.join(acts)}", ""


def trial_row(name: str) -> tuple[str, str, str]:
    from core import trials
    ok, text = trials.outcome(name)
    return (OK if ok else SKIP if ok is None else FAIL), text, "" if ok or ok is None else "Geliştiriciye / Kod Ajanı'na bildir."


def script_row(file: str) -> tuple[str, str, str]:
    from core import trials
    if file in NOT_COUNTED:
        return SKIP, NOT_COUNTED[file], ""
    if file.startswith("browser_bridge/"):
        return trial_row("bridge_scripts")
    if _defined_only():
        return OK, "deneme tanımlı (bu ortamda çalıştırılmadı)", ""
    web = (trials.outcomes().get(trials.COVER) or {}).get("web")
    if not web:
        return SKIP, "telefon sayfası bu bilgisayarda açılamadı (Chrome ya da playwright yok)", ""
    did = web.get(file) or {}
    n = sum(did.values())
    return (OK if n else FAIL), f"{n}/{len(did)} işlev telefon denemelerinde çalıştı" if n else "hiçbir denemede çalışmadı", ""


def reached() -> tuple[dict[str, set], bool]:
    """({file: functions that ran in a trial, in one of FRIDAY's own tests or in this audit's own real work}, were the tests counted too?)"""
    from core import self_tests, trials
    out = {f: set(names) for f, names in ((trials.outcomes().get(trials.COVER) or {}).get("code") or {}).items()}
    tests = self_tests.reached()
    for f, names in (*tests.items(), *audit_cover.live().items()):
        out.setdefault(f, set()).update(names)
    return out, bool(tests)


def left_over(ran: dict[str, set], folder: str = "") -> dict[str, list[str]]:
    """{file: its functions that never ran}, without those that say in audit_cover.NOT_HERE why."""
    out = {f: sorted(names - ran.get(f, set())) for f, names in audit_cover.functions().items() if f.startswith(folder) and f not in audit_cover.NOT_HERE}
    return {f: names for f, names in out.items() if names}


def code_row(folder: str) -> tuple[str, str, str]:
    if _defined_only():
        return OK, "ölçüm tanımlı (bu ortamda çalıştırılmadı)", ""
    ran, tests = reached()
    if not ran:
        return SKIP, "ölçülemedi", ""
    have = {f: n for f, n in audit_cover.functions().items() if f.startswith(folder + "/") and f not in audit_cover.NOT_HERE}
    left, total = left_over(ran, folder + "/"), sum(map(len, have.values()))
    n = sum(map(len, left.values()))
    text = f"{len(have)} dosyadaki {total} işlevin {total - n} tanesi denemelerde{' ve testlerde' if tests else ''} gerçekten çalıştı (%{100 * (total - n) // max(1, total)})"
    if n:
        most = sorted(left.items(), key=lambda r: -len(r[1]))[:5]
        text += "; hiç çalışmayan en çok: " + ", ".join(f"{f.split('/', 1)[1]} {len(names)}" for f, names in most)
    return OK, text, ""


def items() -> list[tuple[str, object]]:
    """[(title, fn)] for the system audit."""
    out = []
    for kind, name, _what, trial in parts():
        if kind == "Araç":
            fn = lambda t=re.search(r"\((\w+)\)$", name)[1]: tool_row(t)                                      # noqa: E731
        elif kind == "Betik":
            fn = lambda f=name: script_row(f)                                                                # noqa: E731
        elif kind == "Kod":
            fn = lambda f=re.search(r"\((\w+)/\)$", name)[1]: code_row(f)                                     # noqa: E731
        else:
            fn = lambda t=trial: trial_row(t)                                                                # noqa: E731
        out.append((f"{kind} · {name}", fn))
    return out


def markdown() -> str:
    """The same list as text, at the end of docs/FRIDAY_OZELLIKLER.md."""
    rows, kinds = parts(), {}
    for kind, name, what, _trial in rows:
        kinds.setdefault(kind, []).append(f"- {name}" + (f": {what}" if what else ""))
    lines = ["# Her şey, tek tek", "", f"{len(rows)} parça, koddan kendiliğinden çıkarılır; yeni eklenen de buraya ve sistem denetimine kendiliğinden girer.", ""]
    for kind, names in kinds.items():
        lines += [f"## {kind} ({len(names)})", *names, ""]
    return "\n".join(lines).rstrip() + "\n"
