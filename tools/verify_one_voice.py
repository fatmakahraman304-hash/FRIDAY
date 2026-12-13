"""Real-browser check of the phone's one-voice logic with fake GitHub + ntfy."""
import json, sys, threading, http.server, socketserver, functools, time, datetime
from playwright.sync_api import sync_playwright

ROOT = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "web")
Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
class Quiet(Handler.func):
    def log_message(self, *a): pass
srv = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

now = lambda: datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
LAPTOP = {"id": "pcX", "name": "Xalo", "kind": "pc", "seen": now(), "active": True, "claim": "", "commands": True}
gist_files = {"memory.json": "{}", "recent.json": "[]", "device-pcX.json": json.dumps(LAPTOP)}
sse_queue = []

def gist(route):
    if route.request.method == "GET":
        body = {"files": {k: {"content": v, "truncated": False} for k, v in gist_files.items()}}
        route.fulfill(status=200, body=json.dumps(body), headers={"ETag": '"x%d"' % time.time(), "Access-Control-Allow-Origin": "*",
                                                                   "Access-Control-Expose-Headers": "ETag"})
    else:
        try:
            for k, v in json.loads(route.request.post_data or "{}").get("files", {}).items():
                if v is not None: gist_files[k] = v["content"]
        except Exception: pass
        route.fulfill(status=200, body="{}", headers={"Access-Control-Allow-Origin": "*"})

def ntfy(route):
    url = route.request.url
    if "/sse" in url:
        body = "".join("data: " + json.dumps({"event": "message", "message": json.dumps(m)}) + "\n\n" for m in sse_queue)
        sse_queue.clear()
        route.fulfill(status=200, body=": open\n\n" + body + "retry: 300\n\n",
                      headers={"Content-Type": "text/event-stream", "Access-Control-Allow-Origin": "*"})
    else:
        route.fulfill(status=200, body="{}", headers={"Access-Control-Allow-Origin": "*"})

ok = True
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=next(c for c in ("/usr/bin/google-chrome", __import__("shutil").which("google-chrome") or "", __import__("shutil").which("chromium") or "") if c), args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 430, "height": 900}, user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile")
    ctx.add_init_script("localStorage.setItem('aether_web', JSON.stringify({id:'wPhone1', tok:'t', gist:'g', key:'', devName:'iPhone', kind:'phone'}));")
    ctx.route("https://api.github.com/**", gist)
    ctx.route("https://ntfy.sh/**", ntfy)
    ctx.route("https://generativelanguage.googleapis.com/**", lambda r: r.abort())
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{port}/index.html")
    page.wait_for_timeout(3500)
    owner = lambda: page.evaluate("window.FridayDebug ? window.FridayDebug.owner() : null")
    quiet = lambda: page.evaluate("document.body.classList.contains('quiet')")
    print("1 phone idle, laptop active →", "quiet" if quiet() else "speaks")
    # the laptop is spoken to: claim over presence
    sse_queue.append({"v": 1, "id": "pcX", "name": "Xalo", "kind": "pc", "seen": now(), "active": True, "claim": now(), "bye": False})
    page.wait_for_timeout(1500)
    q2 = quiet(); print("2 laptop claimed →", "quiet" if q2 else "speaks")
    ok &= q2
    # the laptop closes
    sse_queue.append({"v": 1, "id": "pcX", "name": "Xalo", "kind": "pc", "seen": now(), "active": False, "claim": "", "bye": True})
    page.wait_for_timeout(1500)
    q3 = quiet(); print("3 laptop said goodbye →", "quiet" if q3 else "speaks")
    ok &= not q3
    print("page errors:", errors[:5])
    ok &= not errors
    b.close()
srv.shutdown()
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
