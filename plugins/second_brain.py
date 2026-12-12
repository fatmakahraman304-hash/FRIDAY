"""FRIDAY's workspace (Çalışma alanı) from the voice: FRIDAY knows every section,
page and agent in it, opens any page, hands work to the right agent and reports
how the work is going."""
import json
import uuid

# The same four sections the workspace shows (integrations/workspace/dist/mark.js).
SECTIONS = {
    "Sohbet": {"Sohbet": "yazılı sohbet ve projeler", "Hafıza": "FRIDAY'ın bildikleri, düzenleme ve silme"},
    "Üret": {"Video Üret": "fikirden video (ComfyUI motoru)", "Görsel Üret": "resim/görsel üretimi",
             "Müzik Üret": "müzik üretimi", "Ses Üretim": "seslendirme, ses klonlama, deşifre",
             "Altyazı": "videoya altyazı ve çeviri", "Üretimler": "bitmiş bütün çıktılar",
             "YouTube": "kanal, yükleme, başlık/açıklama", "Kendi Dosyamdan": "kendi videon/sesinden üretim",
             "Ekran Kaydı": "ekranı kaydetme", "FramePack": "görselden video", "Medya Araçları": "kes, sıkıştır, ses ayır, boyutlandır",
             "Kanal Video Havuzu": "tekrar kullanılacak klipler", "Yayın Planı": "yayın takvimi", "Kanallar": "kanal profilleri"},
    "Ajanlar": {"Görev Merkezi": "ajanlar ve çalışan/biten görevler", "Kod Asistanı": "proje kur, kod yaz, test et",
                "Projeler": "kod projeleri", "Otonom Asistan": "uzun, kendi kendine ilerleyen işler",
                "Hatırlatmalar": "zamanlı hatırlatmalar", "Kod Arenası": "aynı işi birkaç modelle yarıştır",
                "Tartışma": "üç model tartışır, hakem karar verir", "Kendini Eğit": "belgelerden öğrenme",
                "Kendini Geliştir": "FRIDAY'ın kendi kodunu iyileştirme", "Finans": "bütçe ve piyasa işleri"},
    "Sistem": {"Modeller": "hangi işte hangi model", "Motorlar": "ComfyUI, Piper, Whisper bağlantıları",
               "Sistem": "işlemci, bellek, disk", "Ayarlar": "çalışma alanı ayarları", "Termal Kontrol": "sıcaklık",
               "Depolama": "disk kullanımı", "Güvenlik": "izinler", "Kalite Kontrol": "çıktı denetimi",
               "Araçlar": "FRIDAY araçları", "İşlem İzleri": "görev günlükleri", "FRIDAY Mod": "çalışma modları"},
}
PAGES = {page: section for section, pages in SECTIONS.items() for page in pages}
ALIASES = {"ajanlar": "Görev Merkezi", "görevler": "Görev Merkezi", "video": "Video Üret", "müzik": "Müzik Üret",
           "resim": "Görsel Üret", "görsel": "Görsel Üret", "kod": "Kod Asistanı", "ses": "Ses Üretim",
           "çıktılar": "Üretimler", "üretimler": "Üretimler", "hafıza": "Hafıza", "modeller": "Modeller",
           "motorlar": "Motorlar", "projeler": "Projeler", "altyazı": "Altyazı", "youtube": "YouTube"}

PLUGIN = {
    "name": "friday_workspace",
    "description": (
        "FRIDAY's workspace (Çalışma alanı / Komuta merkezi) on this computer. It has four sections — "
        "Sohbet (chat, memory), Üret (video, image, music, voice, subtitles, media tools, YouTube, outputs), "
        "Ajanlar (68 specialist agents: code, test, research, documents, data, translation, marketing, social media, "
        "finance, law, video editing, scripts, thumbnails, backups, disk cleanup…, plus projects, code arena, debate, "
        "autonomous assistant, reminders) and Sistem (models, engines, hardware, settings). "
        "action=guide explains what is where; open (page optional) shows it; start gives a job to an agent in the "
        "background — FRIDAY picks the right agent unless role is given (agents lists them) — and the user may go on "
        "talking; status lists running/finished jobs; job shows one job's progress and result; cancel stops it. "
        "Use for 'çalışma alanını aç', 'ajanlara şunu yaptır', 'arka planda şu videoyu hazırla', 'kod projesi başlat', "
        "'görevler ne durumda', 'hangi ajanlar var', 'video üret sayfasını aç'."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["guide", "open", "agents", "start", "status", "job", "cancel", "catalog", "health"]},
        "page": {"type": "STRING", "description": "For open: a page name, e.g. 'Video Üret', 'Görev Merkezi', 'Kod Asistanı', 'Üretimler'"},
        "task": {"type": "STRING", "description": "For start: the work in the user's words"},
        "role": {"type": "STRING", "description": "For start: an agent id from action=agents; leave empty to let FRIDAY choose"},
        "project_id": {"type": "STRING"}, "job_id": {"type": "STRING"}},
        "required": ["action"]},
}


def _page(name):
    text = str(name or "").strip()
    if not text:
        return ""
    if text in PAGES:
        return text
    low = text.casefold()
    for page in PAGES:
        if page.casefold() == low:
            return page
    for word, page in ALIASES.items():
        if word in low:
            return page
    return ""


def guide() -> str:
    from integrations.workspace.engine.features import SPECIALISTS
    lines = [f"{section}: " + "; ".join(f"{p} ({d})" for p, d in pages.items()) for section, pages in SECTIONS.items()]
    return ("FRIDAY çalışma alanı — dört bölüm:\n" + "\n".join(lines) +
            f"\nAjanlar: {len(SPECIALISTS)} uzman (ör. " + ", ".join(n for _k, n, _i in SPECIALISTS[:14]) + " …). "
            "Bir iş verince FRIDAY uygun ajanı seçer, iş arka planda sürer, bitince söylenir.")


def run(parameters, player=None, session_memory=None):
    try:
        action = parameters.get("action")
        if action == "guide":
            return guide()
        if action == "open":
            page = _page(parameters.get("page"))
            if page and callable(getattr(player, "open_workspace_page", None)):
                player.open_workspace_page(page)
                return f"Çalışma alanında {page} açılıyor ({PAGES[page]} bölümü)."
            show = getattr(player, "show_second_brain", None)
            if callable(show):
                show()
                return "FRIDAY çalışma alanı açılıyor." + (f" '{parameters.get('page')}' adında sayfa yok; bölümler: "
                                                          + ", ".join(SECTIONS) if parameters.get("page") and not page else "")
            return "Çalışma alanını masaüstündeki FRIDAY'dan açabilirsin."
        if action == "agents":
            from integrations.workspace.engine.features import SPECIALISTS
            return json.dumps([{"id": k, "name": n, "does": i} for k, n, i in SPECIALISTS], ensure_ascii=False)[:12000]
        from core.workspace_commands import dispatch
        if action == "start":
            task = str(parameters.get("task") or "").strip()
            if not task:
                return "Yapılacak işi söyle."
            from integrations.workspace.engine.features import route_role, specialist
            role = str(parameters.get("role") or "").strip() or route_role(task)
            payload = {"prompt": task, "role": role}
            if parameters.get("project_id"):
                payload["project_id"] = parameters["project_id"]
            media = any(w in task.casefold() for w in ("müzik üret", "muzik üret", "video üret", "video olsun"))
            command = {"op": "submit", "data": {"kind": "auto" if media and not parameters.get("role") else "agent",
                                                 "payload": payload, "source": "voice"}, "request_id": uuid.uuid4().hex}
            result = dispatch(command, player=player)
            if not result.get("ok"):
                return "İş başlatılamadı: " + str(result.get("message") or result.get("error"))
            name = specialist(role)[1]
            return (f"[started] İş {name} ajanına verildi (görev {result['data']['id'][:8]}). Arka planda sürüyor; "
                    "bitince haber veririm. Kullanıcıya hangi ajanın üstlendiğini kısaca söyle.")
        if action in ("status", "catalog", "health"):
            command = {"op": action}
        elif action in ("job", "cancel"):
            command = {"op": action, "data": {"id": parameters.get("job_id", "")}, "request_id": uuid.uuid4().hex}
        else:
            return "Desteklenmeyen çalışma alanı işlemi."
        result = dispatch(command, player=player)
        if action == "catalog":
            data = result["data"]
            return json.dumps({"agents": data["agents"], "tools": [{"name": t["name"], "description": t["description"]}
                                                                    for t in data["tools"]]}, ensure_ascii=False)[:12000]
        if action == "status" and result.get("ok"):
            jobs = result["data"].get("jobs", [])[:12]
            return json.dumps([{"id": j["id"], "kind": j["kind"], "status": j["status"], "title": j["title"],
                                "answer": j.get("answer", "")[:300], "error": j.get("error") or ""} for j in jobs],
                              ensure_ascii=False) or "Çalışma alanında görev yok."
        return json.dumps(result, ensure_ascii=False)[:12000]
    except Exception as exc:
        return "Çalışma alanı işlemi yürütülemedi · " + type(exc).__name__ + (f": {exc}"[:160])
