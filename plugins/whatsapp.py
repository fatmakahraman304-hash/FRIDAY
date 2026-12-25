"""WhatsApp asistanı — kim yazdı söyler, rehberi bilir, söylediğin kişiyle asistanın olarak yazışır.

"WhatsApp'ı takip et", "rehberimi al", "Ahmet'in numarası ne", "tamam, onunla sen ilgilen", "Ayşe'ye yaz, randevuyu
perşembeye alsın", "Ahmet'e 5'in uygun olduğunu söyle", "Ahmet'le yazışmayı bırak". WhatsApp Web'i senin Chrome'unda
arka planda kullanır (core/whatsapp_web.py); rehber yalnız bu bilgisayarda durur (core/whatsapp_contacts.py).
"""
from __future__ import annotations

import threading
import time

from core import outcome
from core.swallowed import note as _swallowed

PLUGIN = {
    "name": "whatsapp",
    "description": (
        "FRIDAY as the user's assistant on WhatsApp. Whether something is being followed is known ONLY from this tool, never "
        "from what was said before: call it every time the user asks. action='take_over': FRIDAY herself CARRIES ON a whole conversation with "
        "one person or in one GROUP (there she speaks up only when it concerns her or the user), answering every reply ('onunla sen ilgilen', 'Ahmet'le iletişime geç', 'Ayşe'ye yaz randevu alsın'); "
        "put what the user wants in goal, with every limit they gave (hours, prices). 'tell' = the user's decision or a new "
        "instruction for a running conversation ('5 olur de', 'devam et'); 'stop' ends it (no name: all of them); 'status' = "
        "how the conversations go. The user's yes is asked ONCE per person: while a conversation runs FRIDAY answers by "
        "herself, so never ask again and never call take_over again for each reply. To say whether a chat is running, look with status first. 'forget' takes that yes back. 'watch_on' / 'watch_off' = say when somebody writes. 'sync_contacts' reads the WhatsApp "
        "address book (names, numbers); 'import_contacts' reads a .vcf/.csv from path; 'contacts' shows the list and its "
        "analysis; 'find' looks one person up. For ONE fixed message with the user's exact words use send_message instead."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "take_over | tell | stop | forget | status | watch_on | watch_off | "
                                                        "sync_contacts | import_contacts | contacts | find"},
            "name": {"type": "STRING", "description": "the person or group, as saved in WhatsApp, or a phone number"},
            "goal": {"type": "STRING", "description": "take_over: what to achieve and what is allowed, in the user's words"},
            "message": {"type": "STRING", "description": "tell: what the user decided or wants said"},
            "path": {"type": "STRING", "description": "import_contacts: the file"},
        },
        "required": ["action"],
    },
}


_called_at = float("-inf")
_called_for = ""                                     # which action; '' when not known


def called_lately(action: str = "", seconds: float = 25.0) -> bool:
    """Did the model already do this for what was just said? Having asked for the status is not having done it."""
    return time.monotonic() - _called_at < seconds and _called_for in ("", action)


def _background(player, title, work):
    def go():
        try:
            text = work()
        except Exception as e:                    # noqa: BLE001 — the reason goes to the owner
            text = f"{title} olmadı: {e}"
        if player:
            try:
                player.write_log(f"[whatsapp] {text.splitlines()[0]}")
                player.request_say("[MESSAGES] Tell the user the result briefly: " + text[:600])
            except Exception as e:                # noqa: BLE001
                _swallowed(e)
    threading.Thread(target=go, daemon=True, name="whatsapp-work").start()


def _who(name: str):
    """(person, '') or (None, what to ask)."""
    from core import whatsapp_contacts as book
    groups = book.find_groups(name)
    if len(groups) > 1:
        return None, outcome.ask("whatsapp", "Which of these groups is meant?", options=", ".join(groups[:6]))
    if groups:
        return {"name": groups[0], "phone": "", "group": True}, ""
    found = book.find(name)
    if len(found) > 1:
        options = ", ".join(f"{p['name']} (+{p['phone']})" if p["phone"] else p["name"] for p in found[:6])
        return None, outcome.ask("whatsapp", "Which of these people is meant?", options=options)
    if found:
        p = found[0]
        return {"name": p["name"] or "+" + p["phone"], "phone": p["phone"], "guessed": not book.digits(name) and not book.sure(name, p["name"])}, ""
    number = book.digits(name)
    if len(number) >= 10:
        return {"name": "+" + number, "phone": number}, ""
    groups = book.find_groups(name + " grubu")                    # "proje ekibine": nobody is called that, a group is
    if len(groups) == 1:
        return {"name": groups[0], "phone": "", "group": True, "guessed": not book.sure(name, groups[0])}, ""
    return {"name": name, "phone": "", "unknown": True}, ""        # not in the saved list: only an exact chat title will open


def group_words(person: dict) -> str:
    if person.get("group"):
        return " Yazdıklarını ve söylediklerini gruptaki herkes görür, duyar; yalnız gerektiğinde karışır."
    return " Rehberinde bulamadım; bu bir grupsa herkes görür." if person.get("unknown") else ""


def _take_over(me, player, name, goal, who=None):
    from core import action_risk, confirm, provenance
    person, problem = (who or _who)(name)
    if problem:
        return problem
    running = next((j for j in me.jobs if j["state"] != "bitti" and action_risk.fold(j["name"]) == action_risk.fold(person["name"])), None)
    if running is None:
        goal = goal or "Son yazdığına doğal bir şekilde karşılık ver, sohbet et; bir isteği ya da sorusu varsa öğren ve bana özetle."

    def go():
        me.driver.ready()
        me.take_over(person["name"], person["phone"], goal)
        return outcome.started(me.tool, person=person["name"], note="the conversation has begun; results will be told")

    # He already said yes to this person. That yes is for his own orders: a wish that turns up right after a message or a page
    # was read, before he said anything, may have come from in there, and is asked about.
    if (running is not None or me.may_write(person["name"])) and not person.get("guessed") and provenance.answered_since_read():
        _background(player, f"{me.app} yazışması",
                    lambda: (go(), f"{person['name']} ile yazışmaya devam ediyorum.")[1])
        return outcome.started(me.tool, person=person["name"], note="already approved; going on, no question needed")
    detail = (f"{'Grup' if person.get('group') else 'Kişi'}: {person['name']}" + (f" (+{person['phone']})" if person["phone"] else "") + f"\nAmaç: {goal}\n"
              "FRIDAY kendini yapay zekâ asistanın olarak tanıtır ve sen 'bırak' diyene kadar gelen mesajlara cevap verir.\n"
              "Bir daha onay sorulmaz." + group_words(person))
    return confirm.request(f"{me.tag}_take_over", f"{me.app}: bu kişiyle FRIDAY yazışsın mı?", detail, go,
                           risk=action_risk.Risk(action_risk.OUTBOUND, f"{me.app}'ta senin adına yazışma"))


def run(parameters: dict, player=None, session_memory=None) -> str:
    global _called_at, _called_for
    _called_at, _called_for = time.monotonic(), str((parameters or {}).get("action") or "").strip().lower()
    try:
        from core import whatsapp_chat, whatsapp_contacts as book
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        name = " ".join(str(p.get("name") or "").split())
        me = whatsapp_chat.get(player)
        if action == "sync_contacts":
            def sync():
                me.driver.ready()
                got = book.sync(me.driver)
                if player and hasattr(player, "show_content"):
                    player.show_content("WHATSAPP REHBERİ", book.summary() + "\n\n" + book.listing())
                return f"Rehber kaydedildi: {got['total']} kişi, {got['added']} yeni.\n{book.summary()}"
            _background(player, "Rehberi alma", sync)
            return outcome.started("whatsapp", what="reading the address book")
        if action == "import_contacts":
            if not p.get("path"):
                return "Hangi dosya? Telefon rehberinden dışa aktarılan .vcf ya da Google Kişiler .csv."
            got = book.import_file(p["path"])
            return f"Rehber kaydedildi: {got['total']} kişi, {got['added']} yeni."
        if action == "contacts":
            if player and hasattr(player, "show_content") and book.load()["people"]:
                player.show_content("WHATSAPP REHBERİ", book.summary() + "\n\n" + book.listing())
            return book.summary()
        if action == "find" and name:
            found = book.find(name)
            return "\n".join(f"{x['name'] or '(adsız)'}: {'+' + x['phone'] if x['phone'] else 'numarası görünmüyor'}"
                             for x in found[:10]) or f"Rehberde '{name}' yok."
        return conversation(me, player, action, name, str(p.get("goal") or "").strip(), str(p.get("message") or "").strip(), _who)
    except Exception as e:                        # noqa: BLE001 — a plugin never raises
        return f"WhatsApp işinde hata: {e}"


def conversation(me, player, action, name, goal, message, who) -> str:
    """What every messaging platform can do: watch, take over, tell, stop, forget, status."""
    from core import action_risk, whatsapp_chat
    if action == "status":
        return me.status()
    if action == "watch_off":
        me.watch(False)
        return f"{me.app} takibini kapattım."
    if action == "watch_on":
        def on():
            me.driver.ready()
            me.watch(True)
            return f"{me.app} takibi açıldı; biri yazınca söylerim."
        _background(player, f"{me.app} takibi", on)
        return outcome.started(me.tool, what="watching for new messages")
    if action not in ("take_over", "tell", "stop", "forget"):
        return "take_over, tell, stop, forget, status, watch_on ya da watch_off."
    if action == "stop" and not name:
        live = [j for j in me.jobs if j["state"] != whatsapp_chat.ENDED]
        for j in live:
            me.stop(j)
        return f"{len(live)} {me.app} yazışmasını bıraktım." if live else f"Süren bir {me.app} yazışması yok."
    if not name:
        return "Kim?"
    if action == "take_over":
        return _take_over(me, player, name, goal, who)
    if action == "forget":
        person = (who(name)[0] or {"name": name})["name"]
        for j in [j for j in me.jobs if action_risk.fold(j["name"]) == action_risk.fold(person)]:
            me.stop(j)
        me.forget(person)
        return f"{person} ile yazışmıyorum; bir daha istersen önce onayını soracağım."
    job = me.job(name)
    if job is None:
        return f"{name} ile süren bir yazışmam yok."
    if action == "stop":
        me.stop(job)
        return f"{job['name']} ile yazışmayı bıraktım." + (" " + outcome.untrusted(me.tag, job["summary"]) if job["summary"] else "")
    if not message:
        return "Ne söyleyeyim?"
    from core import provenance
    if not provenance.answered_since_read():      # the other person's own words may not decide what they are told
        return (f"NOT EXECUTED: the user has not answered since the last message came in. Ask them what to tell {job['name']}, "
                "and call this again with THEIR words.")
    me.tell(job, message)
    return outcome.started(me.tool, person=job["name"], what="passing the user's words on")
