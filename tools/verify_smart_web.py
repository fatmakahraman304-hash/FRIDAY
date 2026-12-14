"""The phone's web skills in a real browser with fake services: image search shows a
gallery, research and read_page show sourced answers, photo offers a picker, and
improve_yourself leaves the job in the computer's mailbox (even when it is off)."""
import base64, datetime, functools, http.server, json, shutil, socketserver, sys, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = str(Path(__file__).resolve().parents[1] / "web")
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
now = lambda: datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
OLD = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
files = {"memory.json": "{}", "recent.json": "[]",
         "device-pcX.json": json.dumps({"id": "pcX", "name": "Xalo", "kind": "pc", "seen": OLD, "active": False, "commands": True})}
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "ETag"}

def gist(route):
    if route.request.method == "GET":
        route.fulfill(status=200, headers={**CORS, "ETag": '"%f"' % time.time()},
                      body=json.dumps({"files": {k: {"content": v} for k, v in files.items()}}))
    else:
        for k, v in json.loads(route.request.post_data or "{}").get("files", {}).items():
            if v is not None: files[k] = v["content"]
        route.fulfill(status=200, headers=CORS, body="{}")

MODE = {"only": "", "quota": False}          # when set, every other model name answers 404 (a key that sees other names)


def gemini(route):
    url = route.request.url
    if "/models?" in url:
        route.fulfill(status=200, headers=CORS, body=json.dumps({"models": [
            {"name": "models/gemini-9-flash-test", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-9-flash-image", "supportedGenerationMethods": ["generateContent"]}]}))
        return
    if MODE["only"] and f"/models/{MODE['only']}:" not in url:
        route.fulfill(status=404, headers=CORS, body="{}")
        return
    body = json.loads(route.request.post_data or "{}")
    tools = json.dumps(body.get("tools", []))
    if MODE["quota"] and "google_search" in tools:
        route.fulfill(status=429, headers=CORS, body=json.dumps({"error": {"message": "Resource exhausted"}}))
        return
    text = "**Sonuç**: Test cevabı. " + ("(url_context)" if "url_context" in tools else "(google_search)")
    route.fulfill(status=200, headers=CORS, body=json.dumps({"candidates": [{"content": {"parts": [{"text": text}]},
        "groundingMetadata": {"groundingChunks": [{"web": {"uri": "https://ornek.com/a", "title": "Örnek kaynak"}}]}}]}))

def openverse(route):
    res = [{"title": f"Kartal {i}", "url": f"https://img.test/{i}.png", "thumbnail": f"https://img.test/t{i}.png",
            "foreign_landing_url": "https://ornek.com", "creator": "x", "license": "by"} for i in range(6)]
    route.fulfill(status=200, headers=CORS, body=json.dumps({"results": res}))

ok = True
def check(label, cond, detail=""):
    global ok
    print(("OK " if cond else "FAIL ") + label + (f" ({detail})" if detail and not cond else ""))
    ok &= bool(cond)

chrome = next(c for c in ("/usr/bin/google-chrome", shutil.which("google-chrome") or "", shutil.which("chromium") or "") if c)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 430, "height": 900}, user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile")
    ctx.add_init_script("localStorage.setItem('aether_web', JSON.stringify({id:'wPh', tok:'t', gist:'g', key:'k', devName:'iPhone', kind:'phone'}));")
    ctx.route("https://api.github.com/**", gist)
    ctx.route("https://generativelanguage.googleapis.com/**", gemini)
    ctx.route("https://api.openverse.org/**", openverse)
    ctx.route("https://img.test/**", lambda r: r.fulfill(status=200, body=PNG, headers={"Content-Type": "image/png"}))
    ctx.route("https://ntfy.sh/**", lambda r: r.fulfill(status=200, body=": ok\n\n", headers={**CORS, "Content-Type": "text/event-stream"}))
    page = ctx.new_page(); errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{port}/index.html"); page.wait_for_timeout(2500)
    run = lambda name, args: page.evaluate("([n,a]) => window.FRIDAY.runTool(n, a)", [name, args])

    r = run("image_search", {"query": "eagle"}); page.wait_for_timeout(800)
    imgs = page.evaluate("document.querySelectorAll('#smart-body img[data-i]').length")
    check("image_search shows a gallery", imgs == 6 and "6 fotoğraf" in r, f"{imgs} {r}")
    page.evaluate("document.querySelector('#smart-body img[data-i]').click()"); page.wait_for_timeout(300)
    check("tap enlarges a photo", page.evaluate("!!document.querySelector('#smart-body .smart-big')"))

    r = run("research", {"question": "en iyi projeksiyon 2026", "depth": "deep"}); page.wait_for_timeout(1500)
    body = page.evaluate("document.getElementById('smart-body').innerText")
    check("research answers at once and shows a sourced result", "Araştırıyorum" in r and "Test cevabı" in body and "Örnek kaynak" in body, body[:200])

    r = run("read_page", {"url": "https://ornek.com/haber"}); page.wait_for_timeout(1500)
    body = page.evaluate("document.getElementById('smart-body').innerText")
    check("read_page uses the page itself", "url_context" in body, body[:200])

    r = run("photo", {"question": "bu bitki ne"}); page.wait_for_timeout(300)
    check("photo offers a picker button", page.evaluate("!!document.getElementById('smart-pick')"), r)

    r = run("improve_yourself", {"skill": "PDF'leri Türkçeye çevir"}); page.wait_for_timeout(500)
    inbox = json.loads(files.get("inbox-pcX.json", "[]"))
    check("improve_yourself queues the job for the computer", any("learn_new_skill" in i.get("text", "") for i in inbox) and "açıldığında" in r, r)

    diag = page.evaluate("window.FRIDAY.selfCheck()")
    names = {c["name"]: c for c in diag["checks"]}
    check("this device's live check covers the web skills",
          names.get("Fotoğraf arama", {}).get("ok") and names.get("Araştırma (Google araması)", {}).get("ok")
          and "Web becerileri" in names, json.dumps(diag["checks"], ensure_ascii=False)[:400])

    # the phone's real case: none of the known model names exist for this key
    MODE["only"] = "gemini-9-flash-test"
    page.evaluate("localStorage.removeItem('friday_text_models')")
    diag = page.evaluate("window.FRIDAY.selfCheck()")
    names = {c["name"]: c for c in diag["checks"]}
    check("research finds a working model when the known names are 404",
          names.get("Araştırma (Google araması)", {}).get("ok"), json.dumps(names.get("Araştırma (Google araması)"), ensure_ascii=False))
    MODE["only"] = ""

    # the phone's case on 14.12: grounding allowance used up (429) → the voice brain searches instead
    MODE["quota"] = True
    page.evaluate("localStorage.removeItem('friday_ground_cool')")
    r = run("research", {"question": "en iyi projeksiyon"}); page.wait_for_timeout(1500)
    r2 = run("research", {"question": "en iyi projeksiyon"})
    check("on 429 research hands over to the voice brain's own Google Search, and skips REST for an hour",
          "kendi Google arama" in r2 and page.evaluate("+localStorage.getItem('friday_ground_cool') > Date.now()"), r2)
    diag = page.evaluate("window.FRIDAY.selfCheck()")
    rc = {c["name"]: c for c in diag["checks"]}.get("Araştırma (Google araması)", {})
    check("live check reports a used-up allowance as working via the voice brain", rc.get("ok") and "kota" in rc.get("detail", ""), rc)
    MODE["quota"] = False
    page.evaluate("localStorage.removeItem('friday_ground_cool')")

    check("no page errors", not errors, "; ".join(errors[:3]))
    b.close()
srv.shutdown()
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
