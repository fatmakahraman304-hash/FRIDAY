"""
Bilgisayardaki FRIDAY telefondaki FRIDAY'e iş verir — tek beyin: "telefondan annemi ara",
"telefondaki bildirimleri oku", "telefonda YouTube'da lofi aç", "telefon durumu".

İş ortak gist'teki telefonun gelen kutusuna gider (sync_hub.send_to_device, kind 'phone');
telefondaki FRIDAY uygulaması (web/android.js) yapar ve sonucu bu bilgisayara söyler.
Mesaj göndermek (SMS / WhatsApp cevabı) buradan onaysız gitmez: telefonda kullanıcıya sorulur.
"""

PLUGIN = {
    "name": "phone_control",
    "description": (
        "Kullanıcının Android telefonundaki FRIDAY uygulamasına iş ver (telefon kapalı değilse birkaç saniyede yapar, "
        "sonucu buraya söyler). action: status (telefondaki FRIDAY'in izinleri ve durumu) | call (who: rehberdeki ad ya da numara) | "
        "answer / reject (çalan aramayı aç / reddet) | notifications (app: whatsapp… boşsa hepsi: son bildirimleri ve mesajları oku) | "
        "calls (son aramalar) | do (goal: telefonu kendisi kullanarak yapacağı iş — 'YouTube'da X'i aç ve oynat') | "
        "app (app: telefonda açılacak uygulama) | sms / reply (who, text: mesaj; telefonda kullanıcıya onay sorulur) | "
        "ring ('beni ara', '20 dakika sonra beni ara': telefon gerçek arama gibi çalar, açınca FRIDAY konuşur; text: neden, "
        "minutes: kaç dakika sonra) | auto_call_on / auto_call_off (laptoptan uzaktayken uzun bir iş bitince telefonu ara)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "status | call | answer | reject | notifications | calls | do | app | sms | reply | ring | auto_call_on | auto_call_off"},
            "minutes": {"type": "NUMBER", "description": "ring: kaç dakika sonra (boşsa hemen)"},
            "who": {"type": "STRING", "description": "call / sms / reply: kişi ya da numara"},
            "text": {"type": "STRING", "description": "sms / reply: mesaj"},
            "app": {"type": "STRING", "description": "notifications / app / reply: uygulama adı"},
            "goal": {"type": "STRING", "description": "do: kullanıcının isteği, kendi sözleriyle"},
        },
        "required": ["action"],
    },
}

ACTIONS = ("status", "call", "answer", "reject", "notifications", "calls", "do", "app", "sms", "reply",
           "ring", "auto_call_on", "auto_call_off")


def phone_device():
    """The phone that runs the FRIDAY app (its heartbeat says android_app), or None."""
    from core import sync_hub
    phones = [d for d in sync_hub.devices() if d.get("kind") == "phone"]
    app = [d for d in phones if "android_app" in (d.get("caps") or [])]
    pool = app or phones
    pool.sort(key=lambda d: (sync_hub.device_online(d), str(d.get("seen", ""))), reverse=True)
    return (pool[0] if pool else None), bool(app)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        if action not in ACTIONS:
            return "Telefonda bunu yapamıyorum. Yapabildiklerim: " + ", ".join(ACTIONS) + "."
        from core import sync_hub
        if action in ("auto_call_on", "auto_call_off"):
            on = action == "auto_call_on"
            sync_hub.save_settings(call_when_done=on)
            return ("Tamam: bilgisayardan uzaktayken uzun bir iş bitince telefonunu arayacağım." if on
                    else "Tamam: iş bitince telefonu aramayacağım; sonuç yine telefona yazılı gelir.")
        if action == "ring":
            try:
                minutes = float(p.get("minutes") or 0)
            except (TypeError, ValueError):
                minutes = 0
            ok, msg = sync_hub.ring_phone(str(p.get("text") or "Seninle konuşmak istiyor"), "", minutes)
            if ok and minutes > 0:
                return f"{msg.rstrip('.')} — {minutes:g} dakika sonra."
            return msg
        phone, has_app = phone_device()
        if phone is None:
            return ("Bağlı bir telefon görünmüyor. Telefona FRIDAY uygulamasını (aether-alici.apk) kur, içinden FRIDAY'i aç "
                    "ve bir kez 'FRIDAY'ı her cihaza kur' bağlantısıyla bağla.")
        if not has_app:
            return (f"{phone.get('name', 'Telefon')} FRIDAY'i tarayıcıda çalıştırıyor; arama, bildirim ve telefonu kullanma "
                    "için telefona FRIDAY uygulamasını (APK) kurup FRIDAY'i onun içinden açmak gerekiyor.")
        if action == "status" and not sync_hub.device_online(phone):
            return f"{phone.get('name')} şu an kapalı ya da çevrimdışı görünüyor (son görülme: {phone.get('seen', '?')})."
        cmd = {"kind": "phone", "op": action, "title": f"Telefon: {action}"}
        if action in ("call", "sms", "reply"):
            who = str(p.get("who") or "").strip()
            if not who:
                return "Kimi? Rehberdeki adı ya da numarayı söyle."
            cmd["who"] = who
        if action in ("sms", "reply"):
            text = str(p.get("text") or "").strip()
            if not text:
                return "Ne yazayım?"
            cmd["text"] = text                 # not confirmed: the phone asks the user before sending
        if action in ("notifications", "app", "reply"):
            cmd["app"] = str(p.get("app") or "")
        if action == "do":
            goal = str(p.get("goal") or p.get("text") or "").strip()
            if not goal:
                return "Telefonda ne yapayım?"
            cmd["goal"] = goal
        ok, msg = sync_hub.send_to_device(phone.get("name") or "telefon", cmd)
        if not ok:
            return msg
        if action in ("sms", "reply"):
            return f"{msg} Mesajı göndermeden önce telefonda sana soracak."
        return f"{msg} Sonucu telefon birkaç saniye içinde buraya söyleyecek."
    except Exception as exc:
        return f"Telefona iş verilemedi: {exc}"
