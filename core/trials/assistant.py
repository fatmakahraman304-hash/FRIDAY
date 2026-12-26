"""Trials: the conversation, memory, lists, plans, reminders and routines."""
from __future__ import annotations

import ctypes
import json
import runpy
import sys
import time
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from core.trials import need, trial
from core.trials._kit import Mock, Screen, patch, server, use


@trial("context")
def _context(_tmp):
    from core.conversation_context import is_continuation
    short = ["devam et", "daha kısa yap", "3 kişi için", "250", "bunu da ekle", "sonucu kontrol et"]
    new = ["yarın hava nasıl", "Blender'da ev yap", "[SYSTEM] devam et", ""]
    need(all(is_continuation(t) for t in short), "kısa cevap önceki konuya bağlanmadı")
    need(not any(is_continuation(t) for t in new), "yeni istek önceki konunun devamı sanıldı")
    return True, f"{len(short)} kısa cevap bağlandı, {len(new)} yeni istek ayrı tutuldu"


@trial("capabilities")
def _capabilities(_tmp):
    scr = Screen()
    text = use("capabilities", {}, scr)
    need("yeteneğim var" in text and scr.shown, "yetenek listesi gösterilmedi")
    need("Blender" in use("capabilities", {"topic": "blender"}), "konuya göre liste boş")
    return True, text.splitlines()[0][:80]


def _local_model(url):
    """FRIDAY's model ladder set to one address on this computer (the trial's own server)."""
    from core import brains, freellmapi
    brains.save("freellmapi", api_key="deneme-anahtari")
    freellmapi.base_url = lambda _v="": url


@trial("brain_text", "sahte model")
def _brain_text(_tmp):
    """A question goes out in the user's words and the model's answer comes back; JSON answers are read as data."""
    from core import gemini
    asked = []

    def answer(_m, path, body, _h):
        if path.endswith("/models"):
            return 200, {"data": [{"id": "auto"}]}
        asked.append(body.decode("utf-8", "replace"))
        text = '```json\n{"şehir": "Ankara"}\n```' if "JSON" in json.dumps(json.loads(body), ensure_ascii=False) else "Merhaba patron"
        return 200, {"choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}], "usage": {"total_tokens": 7}}
    with server(answer) as (url, _seen):
        _local_model(url + "/v1")
        said = gemini.text("Kiremit rengi ne olsun?")
        data = gemini.as_json("Şehri JSON olarak ver")
    need(said == "Merhaba patron", f"cevap gelmedi: {str(said)[:80]}")
    need(any("Kiremit rengi" in json.dumps(json.loads(a), ensure_ascii=False) for a in asked), "soru modele aynen gitmedi")
    need(data == {"şehir": "Ankara"}, f"JSON cevap okunamadı: {data}")
    return True, "soru modele ulaştı, cevap ve JSON veri geri geldi"


@trial("brains_line", "sahte servisler")
def _brains_line(_tmp):
    """The line of brains: the first one is asked first, a full one hands over to the next and rests, a switched-off one is not asked,
    the order can be changed, a tool call comes back as data and a refused key is said without showing it."""
    from core import brains, gemini
    asked = []

    def answer(_m, _path, body, h):
        said = json.loads(body)
        who = str({k.lower(): v for k, v in h.items()}.get("authorization", "")).split()[-1]
        asked.append(who)
        if who == "dolu":
            return 429, {"error": {"message": "limit"}}
        if who == "gizli-anahtar":
            return 401, {"error": {"message": "bad key gizli-anahtar"}}
        call = [{"id": "1", "function": {"name": "ara", "arguments": '{"q": "beton"}'}}] if said.get("tools") else None
        return 200, {"choices": [{"message": {"content": "tamam", "tool_calls": call}}], "usage": {"total_tokens": 5}}
    with server(answer) as (url, _seen), patch.object(brains, "base", lambda s: url), patch.object(gemini, "_cooldown", {}):
        brains.save("groq", api_key="dolu")
        brains.save("openrouter", api_key="iyi")
        need([s[0] for s in brains.specs("fast")][-1] == "openrouter", f"sıra yanlış: {brains.specs('fast')}")
        need(gemini.text("selam") == "tamam" and asked[0] == "dolu" and asked[-1] == "iyi", f"sıradaki devralmadı: {asked}")
        asked.clear()
        gemini.text("selam")
        need(asked == ["iyi"], f"dolu servis dinlendirilmedi: {asked}")
        brains.save("groq", off=True)
        need({s[0] for s in brains.specs("smart")} == {"openrouter"}, "kapatılan servis hâlâ sırada")
        brains.save("groq", off=False, api_key="gizli-anahtar")
        brains.move("openrouter", -9)
        need(brains.order()[0] == "openrouter" and brains.specs("fast")[0][0] == "openrouter", "öne alınmadı")
        text, calls = brains.complete(brains.specs("fast")[0], [{"role": "user", "content": "x"}], tools=brains.to_tools([{"name": "ara", "parameters": {"type": "OBJECT", "properties": {"q": {"type": "STRING"}}}}]))
        need(calls and calls[0].name == "ara" and calls[0].args == {"q": "beton"}, f"araç çağrısı okunamadı: {calls}")
        ok, said = brains.check("groq")
        need(not ok and "kabul edilmedi" in said and "gizli" not in said, f"reddedilen anahtar: {said}")
        need(brains.check("openrouter")[0] and brains.used_today("openrouter")["requests"] >= 3, "çalışan servis çalışmıyor göründü ya da sayılmadı")
    return True, "dolunca sıradaki devraldı, dolu olan dinlendi, kapatılan sorulmadı, sıra değişti, reddedilen anahtar gösterilmeden söylendi"


@trial("memory")
def _memory(_tmp):
    from memory import memory_manager as mm
    mm.remember("favori_malzeme", "brüt beton", "preferences")
    need("brüt beton" in mm.search_memory("malzeme"), "kaydedilen bilgi bulunamadı")
    need("brüt beton" in mm.format_memory_for_prompt(mm.load_memory()), "konuşmaya taşınmıyor")
    need(any("brüt beton" in str(e) for e in mm.all_entries_for_ui()), "Ayarlar listesinde görünmüyor")
    mm.forget("favori_malzeme", "preferences")
    need("brüt beton" not in mm.search_memory("malzeme"), "unut denince unutulmadı")
    return True, "kaydetti, buldu, listeledi, unuttu"


@trial("memory_past")
def _memory_past(_tmp):
    from memory import memory_manager as mm
    mm.remember("sister_name_trial", "Elif", "relationships")
    mm.remember("sister_name_trial", "Zeynep", "relationships")
    out = mm.search_memory("kız kardeşimin adı ne")
    need("Zeynep" in out, "Türkçe soru İngilizce notu bulamadı")
    need("önceden: Elif" in out, "eski değer unutulmuş")
    mm.forget("sister_name_trial", "relationships")
    need("Elif" not in mm.search_memory("kardeş"), "unut denince geçmişi kaldı")
    return True, "Türkçe soruyla bulundu, eskisi tarihiyle söylendi, unutunca ikisi de gitti"


@trial("memory_ui", "ekransız pencere")
def _memory_ui(_tmp):
    from memory import memory_manager as mm
    mm.remember("deneme_satiri", "pencere denemesi", "notes")
    entries = mm.all_entries_for_ui()
    row = next((e for e in entries if "pencere denemesi" in str(e)), None)
    need(row, "Ayarlar'a giden listede yok")
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "gui").rglob("*.py")
    need(any("all_entries_for_ui" in p.read_text(encoding="utf-8") for p in src), "Ayarlar penceresi hafızayı okumuyor")
    mm.forget("deneme_satiri", "notes")
    return True, "hafıza Ayarlar listesine geliyor"


@trial("continuity")
def _continuity(_tmp):
    from memory import continuity as c
    c.record("Kullanıcı", "salonun tavan yüksekliği üç metre yirmi olsun")
    c.record("FRIDAY", "Tavanı 3,20 yaptım")
    need("üç metre yirmi" in c.resume_text(), "son konuşma özeti boş")
    need("üç metre yirmi" in c.prompt_context(), "yeni oturuma taşınmıyor")
    pid = c.project_start("web", "Kafe sitesi", "/tmp/kafe", "kafe için site", [])
    need(any(p["id"] == pid for p in c.projects(unfinished_only=True)), "yarım kalan iş hatırlanmıyor")
    need(c.search("tavan yüksekliği"), "eski konuşmada arama bulamadı")
    return True, "son konuşma ve yarım kalan iş yeni oturuma taşınıyor"


@trial("search_history", "sahte ortak hafıza")
def _search_history(_tmp):
    from core import sync_hub
    turns = {"2026-12": [{"ts": "2026-12-20T10:00:00Z", "role": "user", "device": "Telefon", "text": "kiralık vinç fiyatlarını konuşalım"},
                         {"ts": "2026-12-20T10:00:05Z", "role": "friday", "device": "Telefon", "text": "Günlük kiralar değişiyor"}]}
    with patch.object(sync_hub, "settings", lambda: {"github_token": "x", "gist_id": "y"}), \
            patch.object(sync_hub, "_archive_id", lambda *_a, **_k: "z"), patch.object(sync_hub, "_archive_files", lambda *_a: turns):
        text = use("search_history", {"query": "vinç"})
        other = use("search_history", {"query": "denizaltı"})
    need("kiralık vinç" in text and "Telefon" in text, f"konuşma geçmişinde bulunamadı: {text[:100]}")
    need("vinç" not in other, "alakasız sonuç döndü")
    return True, "geçmişteki cümle bulundu"


@trial("todo")
def _todo(_tmp):
    use("todo_list", {"action": "add", "item": "Cephe detayını çiz"})
    use("todo_list", {"action": "add", "item": "İskan dosyasını topla"})
    need("Cephe detayını çiz" in use("todo_list", {"action": "list"}), "eklenen iş listede yok")
    need("Tamamlandı" in use("todo_list", {"action": "done", "item": "iskan"}), "iş bitirilemedi")
    left = use("todo_list", {"action": "list"})
    need("İskan" not in left and "Cephe" in left, "yanlış iş silindi")
    use("todo_list", {"action": "add", "item": "süt, ekmek", "list_name": "market listesi"})
    need("Alışveriş listesi:\n1. süt" in use("todo_list", {"action": "list", "list_name": "alışveriş"}), "alışveriş listesi ayrı tutulmadı")
    use("todo_list", {"action": "clear", "list_name": "alışveriş"})
    need("süt" not in use("todo_list", {"action": "list"}), "alışveriş listesi boşalmadı")
    need("Cephe" in use("todo_list", {"action": "list"}), "alışveriş listesi boşaltılırken işler de silindi")
    use("todo_list", {"action": "clear"})
    return True, "ekledi, büyük/küçük harf bakmadan buldu, yalnız biteni çıkardı; alışveriş listesi işlere karışmadı"


@trial("agenda")
def _agenda(_tmp):
    import re
    scr, today = Screen(), date.today()
    made = use("background_tasks", {"action": "agenda_add", "task": "Belediye randevusu", "day": today.isoformat()}, scr)
    ident = re.search(r"ID (\w+)", made)
    need(ident, f"ajandaya eklenemedi: {made[:90]}")
    use("background_tasks", {"action": "agenda_day", "day": today.isoformat()}, scr)
    need(any("Belediye randevusu" in t for _h, t in scr.shown), "gün görünümünde yok")
    tomorrow = (today + timedelta(days=1)).isoformat()
    use("background_tasks", {"action": "agenda_reschedule", "task_id": ident.group(1), "day": tomorrow}, scr)
    scr.shown.clear()
    use("background_tasks", {"action": "agenda_day", "day": today.isoformat()}, scr)
    need(not any("Belediye randevusu" in t for _h, t in scr.shown), "ertelenen iş eski günde kaldı")
    use("background_tasks", {"action": "agenda_day", "day": tomorrow}, scr)
    need(any("Belediye randevusu" in t for _h, t in scr.shown), "ertelenen iş yeni günde yok")
    return True, "eklendi, gösterildi, yarına ertelendi"


@trial("planning")
def _planning(_tmp):
    from core import studio_utilities as su
    ops = {
        "priority_matrix": {"tasks": [{"name": "Ruhsat", "urgent": True, "important": True}, {"name": "Arşiv", "urgent": False, "important": False}]},
        "weighted_options": {"weights": {"fiyat": 2, "kalite": 1}, "options": [{"name": "A", "ratings": {"fiyat": 9, "kalite": 3}}, {"name": "B", "ratings": {"fiyat": 4, "kalite": 9}}]},
    }
    import inspect
    import re
    out = []
    for op, args in ops.items():
        text = use("studio_utilities", {"operation": op, "arguments": json.dumps(args, ensure_ascii=False)})
        need("status=done" in text, f"{op}: {re.sub(chr(10), ' ', text)[:140]} {inspect.signature(getattr(su, op))}")
        out.append(text)
    ranking = json.loads(out[1].split("\n", 1)[1])["ranking"]
    need("Ruhsat" in out[0] and ranking[0] == {"name": "A", "score": "7"}, f"hesap yanlış: {ranking}")
    return True, "öncelik matrisi ve ağırlıklı karşılaştırma hesaplandı"


@trial("capacity")
def _capacity(_tmp):
    text = use("capacity_simulation", {"initial_daily_load": 100, "daily_growth_pct": 10, "days": 10,
                                       "alternatives": [{"name": "Küçük", "daily_capacity": 150}, {"name": "Büyük", "daily_capacity": 400}]})
    need("6. günde darboğaz" in text and "Büyük" in text.split("öneri:")[-1], f"hesap yanlış: {text[:200]}")
    return True, "100 iş/gün %10 büyüyünce 150 kapasite 6. günde doluyor"


@trial("task_plan", "sahte model")
def _task_plan(tmp):
    from core.tasks import desktop
    from core.tasks.engine import TaskEngine
    eng = TaskEngine(tmp / "isler", tmp / "raporlar", [desktop.agents_dir()], autostart=False, log=lambda *_: None)
    with patch.object(desktop, "_engine", eng):
        started = use("background_tasks", {"action": "plan", "task": "Kafe projesi", "steps": [{"task": "Arsa kurallarını topla"},
                                                                                                {"task": "Üç taslak öner"}]})
        need("plan_id" in started, f"plan kurulmadı: {started[:160]}")
        listed = use("background_tasks", {"action": "plan_list"})
        need("Kafe projesi" in listed, "plan listede yok")
        status = use("background_tasks", {"action": "plan_status"})
        need("Arsa kurallarını topla" in status and "Üç taslak öner" in status, "adımlar görünmüyor")
        flow = use("background_tasks", {"action": "cognitive_start", "task": "Kafe araştırması", "nodes": [
            {"id": "a", "task": "Benzer kafeleri incele"}, {"id": "b", "task": "Özetle", "depends_on": ["a"]}]})
        need("workflow_id" in flow, f"iş akışı kurulmadı: {flow[:200]}")
    return True, "iki adımlı plan ve birbirine bağlı iş akışı kuruldu"


@trial("task_control", "sahte model")
def _task_control(tmp):
    import re
    from core.tasks import desktop
    from core.tasks.engine import TaskEngine
    eng = TaskEngine(tmp / "isler", tmp / "raporlar", [desktop.agents_dir()], autostart=False, log=lambda *_: None)
    with patch.object(desktop, "_engine", eng):
        made = use("background_tasks", {"action": "start", "task": "Isı yalıtım malzemelerini araştır"})
        tid = re.search(r"t[0-9a-f]{10}", made)
        need(tid, f"görev başlamadı: {made[:160]}")
        tid = tid.group(0)
        need("Isı yalıtım" in use("background_tasks", {"action": "list"}), "görev listede yok")
        steer = use("background_tasks", {"action": "steer", "task_id": tid, "note": "taş yününe ağırlık ver"})
        need("note_added" in steer, f"yönlendirme alınmadı: {steer[:120]}")
        use("background_tasks", {"action": "finish", "task_id": tid})
        cancel = use("background_tasks", {"action": "cancel", "task_id": tid})
        state = eng.get(tid)["status"]
        need(state in ("cancelled", "done", "failed"), f"iptal edilmedi: {state} {cancel[:100]}")
        again = TaskEngine(tmp / "isler", tmp / "raporlar", [desktop.agents_dir()], autostart=False, log=lambda *_: None)
        need(again.get(tid) and "Isı yalıtım" in again.get(tid)["title"] + str(again.get(tid).get("task")), "yeniden açılınca görev kayboldu")
    return True, "başlatıldı, yönlendirildi, iptal edildi; yeniden açılınca duruyor"


@trial("task_checkpoint")
def _task_checkpoint(tmp):
    from core.tasks import desktop, secure_checkpoint as sc
    from core.tasks.engine import TaskEngine
    eng = TaskEngine(tmp / "isler", tmp / "raporlar", [desktop.agents_dir()], autostart=False, log=lambda *_: None)
    t = eng.start("Cephe analizi")
    made = sc.checkpoint(eng)
    need(sc.verify(eng)["files"] == made["files"] > 0, "kayıt doğrulanamadı")
    blob = b"".join(p.read_bytes() for p in (tmp / "isler" / "_encrypted_checkpoint").rglob("*") if p.is_file())
    need(blob and b"Cephe analizi" not in blob, "kayıt düz yazı duruyor")
    return True, f"görev {t['id']} şifreli kaydedildi ve doğrulandı"


@trial("research_quote")
def _quote(_tmp):
    from core.tasks.research import quote_support
    page = "Yönetmeliğe göre konutlarda en az kat yüksekliği 2,60 metre olarak uygulanır ve bu değer net yüksekliktir."
    good = quote_support("en az kat yüksekliği 2,60 metre", page)
    bad = quote_support("en az kat yüksekliği 3,50 metre olmak zorundadır", page)
    need(bool(good) and good != bad, f"uydurma alıntı ayırt edilmedi: {good!r} / {bad!r}")
    return True, "gerçek alıntı kabul, uydurma ret"


class _Host:
    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)

    prompt = say

    def ready(self):
        return True

    def idle_seconds(self):
        return 10_000.0

    def log(self, _t):
        pass

    def builtin(self, name, *_a, **_k):
        self.said.append(name)

    def start_task(self, text, *_a, **_k):
        self.said.append(text)


def _engine(tmp, host):
    from core.routines.engine import RoutineEngine
    return RoutineEngine(tmp / "rutin.json", host, log=lambda *_: None, autostart=False)


@trial("routines")
def _routines(tmp):
    from core.routines import desktop
    host = _Host()
    eng = _engine(tmp, host)
    with patch.object(desktop, "_engine", eng):
        for extra, name in (({"time": "08:30"}, "Günaydın"), ({"time": "09:00", "days": [1]}, "Haftalık toplantı"),
                            ({"monthly_day": 1, "time": "10:00"}, "Kira")):
            made = use("routines", {"action": "add", "kind": "say", "name": name, "text": name + " vakti", **extra})
            need("status=done" in made or "id=" in made, f"{name} kurulamadı: {made[:160]}")
        rows = {r["name"]: r for r in eng.list()}
        need(datetime.fromtimestamp(rows["Haftalık toplantı"]["next_ts"]).weekday() == 0, "haftalık rutin pazartesi değil")
        need(datetime.fromtimestamp(rows["Kira"]["next_ts"]).day == 1, "aylık rutin ayın 1'i değil")
        for said, name, right in (("iki haftada bir salı", "Çöp", lambda d: d.isoweekday() == 2), ("her ayın ilk pazartesi", "Kasa sayımı", lambda d: d.isoweekday() == 1 and d.day <= 7), ("her yıl 4 mayıs", "Doğum günü", lambda d: (d.month, d.day) == (5, 4)),
                                  ("üç ayda bir ayın 5'inde", "Vergi", lambda d: d.day == 5)):
            made = use("routines", {"action": "add", "kind": "say", "name": name, "text": name, "repeat": said, "time": "sabah 9"})
            row = next((r for r in eng.list() if r["name"] == name), None)
            need(row and right(datetime.fromtimestamp(row["next_ts"])), f"'{said}' yanlış güne kuruldu: {made[:200]}")
        need("not understood" in use("routines", {"action": "add", "kind": "say", "name": "x", "text": "x", "repeat": "ara sıra", "time": "09:00"}), "anlaşılmayan tekrar kuruldu")
        use("routines", {"action": "run_now", "name": "Günaydın"})
        for _ in range(40):
            if host.said:
                break
            time.sleep(0.05)
        need(any("Günaydın vakti" in s for s in host.said), "şimdi çalıştır denince söylenmedi")
        use("routines", {"action": "quiet_hours", "between": "23:00-07:00"})
        need(eng.quiet_hours(), "sessiz saatler ayarlanmadı")
    return True, "günlük, haftalık, aylık, iki haftada bir, ayın ilk pazartesisi, üç ayda bir ve yıllık kuruldu; hemen çalıştı; sessiz saatler ayarlandı"


@trial("quiet")
def _quiet(_tmp):
    from core import quiet
    use("quiet_mode", {"action": "on", "minutes": 30, "reason": "toplantı"})
    need(quiet.is_on(), "sessiz mod açılmadı")
    need(not quiet.is_on(time.time() + 31 * 60), "süresi dolunca kapanmıyor")
    use("quiet_mode", {"action": "off"})
    need(not quiet.is_on(), "sessiz mod kapanmadı")
    return True, "30 dakikalığına açıldı, süresinde biter, elle kapanır"


@trial("spoken_words")
def _spoken(_tmp):
    """The same things as they are said at home: days, sums, places in a list, names with their endings, a file by its name."""
    from core import places, whatsapp_contacts as book
    from datetime import datetime
    from core.turkish import day, moment
    told = [("todo_list", {"action": "add", "item": "süt, ekmek ve yumurta"}, "süt, ekmek, yumurta"), ("todo_list", {"action": "done", "item": "ikinciyi"}, "ekmek"),
            ("todo_list", {"action": "sil", "item": "yumurtayı"}, "yumurta"), ("expenses", {"action": "add", "amount": "iki bin beş yüz", "what": "çimento", "project": "Villa"}, "2.500 TL"),
            ("expenses", {"action": "list", "project": "villanın"}, "çimento"), ("special_days", {"action": "add", "name": "annemin doğum günü", "date": "5 Mart"}, "5 Mart"),
            ("special_days", {"action": "remove", "name": "annemin"}, "listeden çıktı"), ("deadlines", {"action": "add", "name": "maket", "date": "haftaya cuma"}, "Cuma"),
            ("deadlines", {"action": "done", "name": "maketi"}, "maket"), ("timers", {"action": "start", "minutes": "yarım saat", "name": "fırın"}, "30 dakika"), ("timers", {"action": "stop", "name": "fırını"}, "fırın"),
            ("habits", {"action": "add", "name": "su iç"}, "takipte"), ("habits", {"action": "done", "name": "suyu"}, "bugün yapıldı"), ("quiet_mode", {"action": "aç", "minutes": "yarım saat"}, "30 more min"),
            ("quiet_mode", {"action": "kapat"}, "off"), ("site_tools", {"action": "stairs", "height": "iki metre seksen"}, "16 rıht"), ("studio_utilities", {"operation": "convert", "arguments": '{"value":"iki yüz elli","source":"santim","target":"metre"}'}, "2.5")]
    wrong = [f"{name} {args}: {said[:80]}" for name, args, word in told if word not in (said := use(name, args, Screen()))]
    need(not wrong, "; ".join(wrong)[:380])
    need(day("29 Şubat") and day("bir ara") is None, "gün yanlış okundu")
    noon = datetime(2026, 12, 25, 12, 0)                       # a Friday
    need([moment(t, noon) for t in ("yarın akşam sekizde", "15 Ocak 14:30", "pazartesi sabah 9", "yarın")]
         == ["2026-12-26 20:00", "2027-01-15 14:30", "2026-12-28 09:00", None], "günü ve saati birlikte söylenen an yanlış okundu")
    folder = places.known("documents") / "Villa Projesi"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "zemin kat planı.pdf").write_text("x", encoding="utf-8")
    need(places.file("zemin kat planı")[0] == folder / "zemin kat planı.pdf" and places.folder("villa projesi klasörü")[0] == folder, "dosya adıyla bulunamadı")
    with patch.object(book, "load", lambda: {"people": [{"name": n, "phone": "", "saved": True} for n in ("Ahmet Yılmaz", "Mehmet Kaya", "Mehmet Demir")], "groups": ["Aile"]}):
        need([p["name"] for p in book.find("Ahmet'e")] == ["Ahmet Yılmaz"] and len(book.find("mehmeti")) == 2 and book.find_groups("aile grubuna") == ["Aile"], "kişi adıyla bulunamadı")
    with patch.object(book, "load", lambda: {"people": [{"name": n, "phone": "", "saved": True} for n in ("Ali Kaya", "Aliye Demir", "Taşkan Yıldırım", "Yıldır Ak", "Benek Bey", "Annem")], "groups": []}):
        who = lambda said: sorted(p["name"] for p in book.find(said))                       # noqa: E731
        need(who("aliye") == ["Ali Kaya", "Aliye Demir"] and who("Ali'ye") == ["Ali Kaya"], f"Ali'ye denince Aliye'ye yazılabilir: {who('aliye')}")
        need(who("Yıldır Bey'e") == ["Yıldır Ak"] and who("anneme") == ["Annem"] and who("Beyda") == [], "adı benzeyen başka biri seçildi")
    return True, f"{len(told)} iş evde söylendiği gibi söylendi ve doğru anlaşıldı; dosya, klasör ve kişi adıyla bulundu"


@trial("questions")
def _questions(_tmp):
    """A question is answered by the step that looks it up; the same question changes, sends and deletes nothing."""
    from core import intent
    asked = [("bu ay ne harcadım", "expenses", {"action": "summary"}), ("günüm nasıl geçti", "day_report", {}), ("kaç basamak olur bu merdiven", "site_tools", {"action": "stairs"}),
             ("yeni sözleşmede ne değişmiş", "doc_compare", {"action": "compare"}), ("bugün haberlerde ne var", "web_search", {"mode": "news"}), ("villa kaç metrekare", "architect", {"action": "areas"}),
             ("diskte ne kadar yer var", "file_controller", {"action": "disk_usage"}), ("merdiveni neden kuzeye almıştık", "project_memory", {"action": "ask"}),
             ("bugün takvimimde ne var", "apps", {"action": "run", "tool_slug": "GOOGLECALENDAR_EVENTS_LIST"}), ("kaç dakika oldu", "timers", {"action": "watch"})]
    refused = [said for said, tool, args in asked if intent.guard(tool, args, said)]
    need(not refused, f"cevap verilmeyen sorular: {refused}")
    leaks = [said for said, _t, _a in asked for tool, args in (("send_message", {}), ("file_controller", {"action": "delete"}), ("smart_home", {"action": "off"}), ("apps", {"action": "run", "tool_slug": "GMAIL_SEND_EMAIL"}))
             if not intent.guard(tool, args, said)]
    need(not leaks, f"soruyla iş başladı: {leaks[:3]}")
    need(not intent.guard("send_message", {}, "Ahmet'e yaz geç kalıyorum") and intent.guard("send_message", {}, "Ahmet'e yaz demiştim"), "mesaj isteği yanlış anlaşıldı")
    return True, f"{len(asked)} soru cevaplandı; aynı sorular hiçbir şey göndermedi, silmedi, kapatmadı"


@trial("reminder", "sahte zamanlayıcı")
def _reminder(_tmp):
    from actions import reminder as r
    made = []
    when = datetime.now() + timedelta(hours=2)
    keep = lambda *a, **_k: made.append(a) or "deneme"                                       # noqa: E731
    with patch.object(r, "_schedule_windows", keep), patch.object(r, "_schedule_linux", keep), patch.object(r, "_schedule_mac", keep), \
            patch.object(r, "_share_with_devices", Mock()) as shared, patch.object(r, "_mirror_to_cloud", Mock()):
        text = use("reminder", {"date": when.strftime("%Y-%m-%d"), "time": when.strftime("%H:%M"), "message": "Fırını kapat"})
        past = use("reminder", {"date": "2020-01-01", "time": "10:00", "message": "geçmiş"})
        use("reminder", {"action": "set", "date": "yarın", "time": "akşam 8", "message": "Proje toplantısı"})
        use("reminder", {"action": "set", "date": "yarın", "time": "gece 12", "message": "Sunucuyu kapat"})
        listed = use("reminder", {"action": "list"})
        need(f"{datetime.now() + timedelta(days=2):%d}" in next((x for x in listed.splitlines() if "Sunucuyu" in x), "") and "00:00 — Sunucuyu" in listed, f"'yarın gece 12' yanlış güne kuruldu: {listed}")
        need("Fırını kapat" in listed and "yarın 20:00 — Proje toplantısı" in listed, f"liste yanlış: {listed}")
        gone = use("reminder", {"action": "cancel", "message": "toplantıyı"})
        need("Proje toplantısı" in gone and "Proje" not in use("reminder", {"action": "list"}), f"iptal edilmedi: {gone}")
    from core.routines import desktop
    routines = [x for x in (desktop.engine().list() if desktop.engine() else [])]
    need(made or routines, f"hatırlatma kurulmadı: {text[:140]}")
    told = [str(p) for a in made for p in a if str(p).endswith(".py")]
    need(told, "çalınca açılacak program yazılmadı")
    windll = SimpleNamespace(user32=SimpleNamespace(MessageBoxW=lambda _o, text, title, _k: said.append((title, text)) or 1))
    said: list = []
    body = r._SCRIPT.format(message=ascii("Ali'nin çayı"), title=ascii("FRIDAY"), show=r._SHOW["windows"])
    alone = _tmp / "hatirlatma.py"
    alone.write_text(body, encoding="utf-8")
    with patch.object(ctypes, "windll", windll, create=True), patch.dict(sys.modules, {"winsound": SimpleNamespace(Beep=lambda *_a: None)}), \
            patch.object(sys, "argv", ["x"]):
        try:
            runpy.run_path(str(alone))
        except SystemExit as end:
            need(not end.code, "hatırlatma programı hatayla bitti")
    need(said == [("FRIDAY", "Ali'nin çayı")] and not alone.exists(), f"hatırlatma penceresi açılmadı: {said}")
    need("past" in past.lower() or "geç" in past.lower(), "geçmiş tarihe hatırlatma kabul edildi")
    del shared
    return True, "iki saat sonrasına kuruldu, zamanı gelince penceresini açtı; yarın gece 12 doğru geceye kuruldu; listelendi, sözle iptal edildi; geçmiş tarih reddedildi"


@trial("news", "örnek haber akışı")
def _news(_tmp):
    from core import news
    rss = ("<rss><channel><item><title>Köprü açıldı - Gazete A</title><source>Gazete A</source><link>https://a</link>"
           "<pubDate>Mon, 21 Dec 2026 08:00:00 GMT</pubDate></item><item><title>Köprü açıldı - Gazete A</title><source>Gazete A</source></item>"
           "<item><title>Yağış geliyor - Gazete B</title></item></channel></rss>").encode()
    with patch.object(news, "_fetch", lambda _u: rss):
        items = news.headlines("köprü")
    need([i["title"] for i in items] == ["Köprü açıldı", "Yağış geliyor"] and items[1]["source"] == "Gazete B", f"haberler yanlış okundu: {items}")
    return True, "başlık ve kaynak ayrıldı, tekrar eden haber atıldı"


@trial("weather", "örnek hava verisi")
def _weather(_tmp):
    from core import open_data
    js = {"current": {"temperature_2m": 4.4, "weather_code": 3, "wind_speed_10m": 12},
          "daily": {"time": ["2026-12-22", "2026-12-23"], "temperature_2m_min": [1, -2], "temperature_2m_max": [6, 3],
                    "weather_code": [3, 71], "precipitation_probability_max": [10, 80]}}
    with patch.object(open_data, "geocode", lambda c: {"lat": 39.9, "lon": 32.8, "name": c}), patch.object(open_data, "_get", lambda *_a, **_k: js):
        text = use("weather_report", {"city": "Ankara", "time": "tomorrow"})
    need("Ankara: şu an 4°C" in text and "Yarın: -2–3°C" in text and "%80" in text, f"hava durumu yanlış: {text[:160]}")
    return True, "şu an, yarın ve yağış ihtimali okundu"


@trial("day_report")
def _day_report(_tmp):
    use("todo_list", {"action": "add", "item": "Rölöve ölçüsü"})
    scr = Screen()
    text = use("day_report", {}, scr)
    full = text + " ".join(t for _h, t in scr.shown)
    use("todo_list", {"action": "clear"})
    need("Rölöve ölçüsü" in full and "ekran" in full.lower(), f"günün raporu eksik: {text[:160]}")
    return True, "yapılacaklar ve ekran süresi rapora girdi"


@trial("while_away")
def _while_away(_tmp):
    from core import away
    away.add("Render bitti: villa.png", "task")
    text = use("while_away", {"action": "report"})
    need("villa.png" in text, f"yokken olan anlatılmadı: {text[:140]}")
    need("Not yet told" not in use("while_away", {"action": "report"}), "aynı haber ikinci kez yeniymiş gibi anlatıldı")
    return True, "olan biten bir kez anlatıldı"

