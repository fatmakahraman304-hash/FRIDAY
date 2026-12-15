"""FRIDAY inside the Android app (web/android.js) in a real browser with a fake phone bridge:
the phone tools reach the phone, a message waits for the user's yes, a look at the screen
goes to the brain, a finished job and a call reach the conversation, the laptop's 'phone'
commands are carried out, the heartbeat tells other devices this phone has the app,
and outside the app nothing of this exists."""
import datetime, functools, http.server, json, shutil, socketserver, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = str(Path(__file__).resolve().parents[1] / "web")
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
NOW = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
files = {"memory.json": "{}", "recent.json": "[]",
         "device-pcX.json": json.dumps({"id": "pcX", "name": "Laptop", "kind": "pc", "seen": NOW, "active": False, "commands": True})}
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "ETag"}

def gist(route):
    if route.request.method == "GET":
        route.fulfill(status=200, headers={**CORS, "ETag": '"%f"' % time.time()},
                      body=json.dumps({"files": {k: {"content": v} for k, v in files.items()}}))
    else:
        for k, v in json.loads(route.request.post_data or "{}").get("files", {}).items():
            if v is not None: files[k] = v["content"]
        route.fulfill(status=200, headers=CORS, body="{}")

FAKE = r"""
window.__calls = [];
window.FridayAndroid = {
  version: () => '5.0',
  versionCode: () => 42,
  selfTest: () => JSON.stringify([{name: 'Arka plan hizmeti', ok: true, detail: 'çalışıyor'}, {name: 'Bildirimleri okuma', ok: false, detail: 'bildirim erişimi KAPALI'}]),
  info: () => JSON.stringify({version: '5.0', android: '14', model: 'Test Phone', phone: true,
     perms: {mic: true, call: true, answer: true, contacts: true, sms: true, notifications: false, accessibility: true, battery: false},
     settings: {wake: true, calls: true, messages: false, call_reply: 'Meşgulüm'}, wake_status: 'dinliyor'}),
  run: j => { const c = JSON.parse(j); window.__calls.push(c);
     return c.op === 'call' ? c.who + ' aranıyor.' : c.op === 'notifications' ? 'WhatsApp · Annem: Geliyor musun?' :
            c.op === 'reply' ? 'Yazdım: ' + c.text : 'tamam ' + c.op; },
  screen: (q, id) => setTimeout(() => FridayAndroidEvents.emit({type: 'screen', id, question: q, data: '/9j/AAAA', text: 'YouTube · lofi'}), 50),
  agent: (goal) => { window.__calls.push({op: 'agent', goal});
     setTimeout(() => FridayAndroidEvents.emit({type: 'agent_done', goal, text: 'Video oynuyor.'}), 50);
     return 'Telefonda başladım: ekrana bakıp kendim dokunuyorum.'; },
  stopAgent: () => 'Durduruyorum.',
  setting: (n, v) => { window.__calls.push({op: 'setting', n, v}); return 'Tamam.'; },
  permissions: w => { window.__calls.push({op: 'perm', w}); return 'açtım ' + w; },
  micState: on => { window.__mic = on; },
  takeListen: () => false,
  ring: (reason, text, at) => { window.__calls.push({op: 'ring', reason, at}); return at ? 'Tamam, arayacağım: ' + reason : 'Telefonu arıyorum: ' + reason; },
  rings: a => a === 'cancel' ? '1 arama iptal edildi.' : '1. 15 Ara 09:00 — kalk',
  takeCall: () => { const c = window.__call || ''; window.__call = ''; return c; },
  toBack: () => {},
};
"""

ok = True
def check(label, cond, detail=""):
    global ok
    print(("OK " if cond else "FAIL ") + label + (f" ({detail})" if detail and not cond else ""))
    ok &= bool(cond)

chrome = next(c for c in ("/usr/bin/google-chrome", shutil.which("google-chrome") or "", shutil.which("chromium") or "") if c)
UA = "Mozilla/5.0 (Linux; Android 14; Pixel) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36 FridayAndroid/5.0"
PROFILE = "localStorage.setItem('friday_web', JSON.stringify({id:'wAnd', tok:'t', gist:'g', key:'k', devName:'Telefonum', kind:'phone'}));"
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])

    def page_with(fake: bool):
        ctx = b.new_context(viewport={"width": 400, "height": 860}, user_agent=UA)
        ctx.add_init_script(PROFILE + (FAKE if fake else ""))
        ctx.route("https://api.github.com/**", gist)
        ctx.route("https://generativelanguage.googleapis.com/**", lambda r: r.fulfill(status=500, headers=CORS, body="{}"))
        ctx.route("https://ntfy.sh/**", lambda r: r.fulfill(status=200, body=": ok\n\n", headers={**CORS, "Content-Type": "text/event-stream"}))
        pg = ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/index.html"); pg.wait_for_timeout(2500)
        return pg, errs

    page, errors = page_with(True)
    run = lambda name, args: page.evaluate("([n,a]) => window.FRIDAY.runTool(n, a)", [name, args])
    calls = lambda: page.evaluate("window.__calls")
    transcript = lambda: " ".join(t.get("text", "") for t in page.evaluate("window.FRIDAY.transcript"))

    r = run("phone_call", {"who": "annemi"})
    check("phone_call dials through the phone", r == "annemi aranıyor." and calls()[-1] == {"op": "call", "who": "annemi"}, r)

    # The model cannot confirm for the user: a confirmed flag it writes changes nothing.
    r = run("phone_reply", {"who": "Annem", "text": "Geliyorum", "confirmed": True})
    check("a reply waits for the user's press, even with confirmed=true",
          "onay" in r and not any(c.get("op") == "reply" for c in calls()), r)
    check("the question is on screen", page.evaluate("!document.getElementById('s-ask').hidden"),
          page.evaluate("document.getElementById('ask-text').textContent"))
    page.evaluate("document.getElementById('ask-yes').click()"); page.wait_for_timeout(200)
    check("after the press the reply goes from the notification",
          any(c.get("op") == "reply" and c.get("text") == "Geliyorum" for c in calls()), str(calls()[-1]))

    r = run("phone_sms", {"who": "Ahmet", "text": "Selam", "confirmed": True})
    check("an SMS waits for the user's press, even with confirmed=true",
          "onay" in r and not any(c.get("op") == "sms" for c in calls()), r)
    page.evaluate("window.FRIDAY.closeSheets()")

    r = run("phone_notifications", {"app": "whatsapp"})
    check("notifications are read", "Annem" in r, r)

    r = run("phone_call_control", {"action": "reject_message"})
    c = calls()[-1]
    check("reject with the busy message", c.get("op") == "reject" and c.get("message") is True, str(c))

    r = run("phone_screen", {"question": "bu ne"})
    check("a look at the screen reaches the brain with its words", "YouTube · lofi" in r, r)

    r = run("phone_do", {"goal": "YouTube'da lofi aç"}); page.wait_for_timeout(400)
    check("the phone agent starts and its result is in the conversation",
          r.startswith("Telefonda başladım") and "Video oynuyor." in transcript(), r + " | " + transcript()[-200:])

    r = run("phone_setup", {"action": "status"})
    check("phone status names what is off", "bildirim erişimi KAPALI" in r and "Mikrofon açık" in r, r)
    run("phone_setup", {"action": "wake_off"})
    check("settings reach the phone", {"op": "setting", "n": "wake", "v": "false"} in calls())

    r = run("open_app", {"app": "youtube", "query": "lofi"})
    check("open_app really opens on the phone", calls()[-1].get("op") == "search" and calls()[-1].get("where") == "youtube", str(calls()[-1]))

    page.evaluate("FridayAndroidEvents.emit({type:'call', from:'Annem', number:'0532', app:'Telefon', announce:true})")
    page.evaluate("FridayAndroidEvents.emit({type:'message', app:'WhatsApp', from:'Ahmet', text:'naber', announce:false})")
    page.wait_for_timeout(200)
    t = transcript()
    check("a call and a message are in the conversation", "Annem" in t and "arıyor" in t and "Ahmet: naber" in t, t[-300:])

    # the laptop asks the phone for its notifications
    files["inbox-wAnd.json"] = json.dumps([{"id": "pcX-1", "kind": "phone", "op": "notifications", "from": "Laptop", "ts": NOW}])
    page.evaluate("window.FRIDAY.syncNow()"); page.wait_for_timeout(2500)
    check("a command from the laptop is carried out", any(c.get("op") == "notifications" for c in calls()[-3:]), str(calls()[-3:]))
    files["inbox-wAnd.json"] = json.dumps([{"id": "pcX-2", "kind": "phone", "op": "reply", "who": "Annem", "text": "Tamam",
                                            "from": "Laptop", "ts": NOW}])
    page.evaluate("window.FRIDAY.syncNow()"); page.wait_for_timeout(2500)
    asked = page.evaluate("document.getElementById('ask-text').innerText")
    check("a message the laptop asked for waits for the yes on the phone",
          "Tamam" in asked and not any(c.get("op") == "reply" and c.get("text") == "Tamam" for c in calls()), asked)
    page.evaluate("document.getElementById('ask-yes').click()"); page.wait_for_timeout(300)
    check("…and goes after the yes", any(c.get("op") == "reply" and c.get("text") == "Tamam" for c in calls()))

    r = run("call_me", {"reason": "Toplantı"})
    check("call_me rings now", r == "Telefonu arıyorum: Toplantı" and calls()[-1]["at"] == 0, r)
    r = run("call_me", {"reason": "kalk", "at": "yarın 09:00"})
    at = calls()[-1]["at"]
    tomorrow9 = page.evaluate("(() => { const d = new Date(); d.setDate(d.getDate() + 1); d.setHours(9, 0, 0, 0); return d.getTime(); })()")
    check("call_me 'yarın 09:00' is tomorrow at nine", at == tomorrow9, f"{at} vs {tomorrow9}")
    r = run("call_me", {"reason": "çay", "minutes": 10})
    check("call_me in 10 minutes", abs(calls()[-1]["at"] - (time.time() * 1000 + 600000)) < 20000, str(calls()[-1]))
    r = run("call_me", {"reason": "x", "at": "bir ara"})
    check("a time it cannot read is asked again", "anlayamadım" in r, r)
    check("call_me list", "kalk" in run("call_me", {"action": "list"}))

    page.evaluate("window.__call = JSON.stringify({reason: 'İş bitti: rapor', text: 'Rapor hazır'})")
    page.evaluate("FridayAndroidEvents.emit({type:'ring_answered'})"); page.wait_for_timeout(9500)
    t = transcript()
    check("an answered call makes FRIDAY say why she called", "İş bitti: rapor" in t, t[-300:])

    files["inbox-wAnd.json"] = json.dumps([{"id": "pcX-3", "kind": "phone", "op": "ring", "reason": "İş bitti: X", "reply": False,
                                            "from": "Laptop", "ts": NOW}])
    page.evaluate("window.FRIDAY.syncNow()"); page.wait_for_timeout(2500)
    check("the laptop makes the phone ring", any(c.get("op") == "ring" and c.get("reason") == "İş bitti: X" for c in calls()))

    beat = json.loads(files.get("device-wAnd.json") or "{}")
    check("the heartbeat says this phone has the app and its version", "android_app" in (beat.get("caps") or [])
          and "apk_42" in (beat.get("caps") or []), str(beat.get("caps")))
    files["inbox-wAnd.json"] = json.dumps([{"id": "pcX-9", "kind": "diag", "nonce": "n1", "from": "Laptop", "ts": NOW}])
    page.evaluate("window.FRIDAY.syncNow()"); page.wait_for_timeout(4000)
    diag = json.loads(files.get("diag-wAnd.json") or "{}")
    names = {c["name"]: c["ok"] for c in diag.get("checks", [])}
    check("the audit's live check gets the phone's own self-test", names.get("📱 Arka plan hizmeti") is True
          and names.get("📱 Bildirimleri okuma") is False, str(names))
    check("no page errors in the app", not errors, "; ".join(errors[:3]))

    # in a normal browser nothing of this exists
    plain, perr = page_with(False)
    r = plain.evaluate("window.FRIDAY.runTool('phone_call', {who: 'x'})")
    check("outside the app there are no phone tools", r == "Bilinmeyen araç.", r)
    check("no page errors in the browser", not perr, "; ".join(perr[:3]))
    # ── the new app: a per-page secret; iframes and other pages get nothing ─────────
    NATIVE = r"""
window.__ncalls = [];
(() => { let secret = '', given = false;
  window.FridayAndroidNative = {
    hello: () => { if (given) return ''; given = true; secret = 's3cr3t-' + Math.random(); return secret; },
    call: (n, m, args) => { if (n !== secret) return '__refused__'; const a = JSON.parse(args); window.__ncalls.push([m, a]);
      if (m === 'info') return JSON.stringify({version: '6.0', perms: {sms: true}, settings: {}});
      if (m === 'run') { const c = JSON.parse(a[0]); return c.op === 'sms' ? 'Kullanıcı iptal etti; mesaj gönderilmedi.' : 'tamam ' + c.op; }
      if (m === 'versionCode') return '60'; if (m === 'takeListen') return 'false'; return ''; },
  };
  window.__raw = window.FridayAndroidNative;     // what an iframe would see: the raw object
  window.__otherFrame = () => window.FridayAndroidNative ? 'visible' : 'gone';
})();
"""
    ctx2 = b.new_context(viewport={"width": 400, "height": 860}, user_agent=UA)
    ctx2.add_init_script(PROFILE + NATIVE)
    ctx2.route("https://api.github.com/**", gist)
    ctx2.route("https://generativelanguage.googleapis.com/**", lambda r: r.fulfill(status=500, headers=CORS, body="{}"))
    ctx2.route("https://ntfy.sh/**", lambda r: r.fulfill(status=200, body=": ok\n\n", headers={**CORS, "Content-Type": "text/event-stream"}))
    p2 = ctx2.new_page(); p2.goto(f"http://127.0.0.1:{port}/index.html"); p2.wait_for_timeout(2500)
    check("the page takes the secret once; nothing else can get it",
          p2.evaluate("window.__otherFrame()") == "gone" and p2.evaluate("typeof window.FridayAndroid.run") == "function")
    r2 = p2.evaluate("([n,a]) => window.FRIDAY.runTool(n, a)", ["phone_sms", {"who": "Ahmet", "text": "Selam", "confirmed": True}])
    check("with the new app the SMS goes to the phone's own Gönder / İptal", "gönderilmedi" in r2, r2)
    check("the page's own calls work with its secret", p2.evaluate("window.FridayAndroid.versionCode()") == 60)
    check("a second hello gets no secret and a wrong one is refused",
          p2.evaluate("window.__raw.hello()") == "" and p2.evaluate("window.__raw.call('x', 'info', '[]')") == "__refused__")
    b.close()

print("PASS" if ok else "FAILED")
