"""Skydive plays chess on this desktop with nobody to ask: no model, no quota.

    python tools/skydive_chess.py --own-profile            a page of our own in Chrome with an opponent of its own; exit code 1 when the game is not won
    python tools/skydive_chess.py --own-profile --real     "satranç oyna" with nothing open: the real site, its own computer opponent
"""
import faulthandler
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

PAGE = """<!doctype html><html lang=tr><meta charset=utf-8><title>Satranç: bilgisayara karşı</title><style>body{margin:8px 60px;background:#161512;color:#ccc;font:16px Segoe UI}
#b{width:560px;height:560px;position:relative;user-select:none}.q{position:absolute;width:70px;height:70px}.p{position:absolute;width:70px;height:70px;font:58px/70px Segoe UI Symbol,DejaVu Sans;text-align:center;transition:left .2s,top .2s;pointer-events:none}
.w{color:#fff;-webkit-text-stroke:2px #222}.k{color:#222}.dot{position:absolute;width:24px;height:24px;border-radius:12px;background:#0004;margin:23px;pointer-events:none}</style><div id=b></div><p id=s></p><script>
let S=null,sel=-1;const G={p:"♟",n:"♞",b:"♝",r:"♜",q:"♛",k:"♚"},b=document.getElementById("b"),at=i=>S.turned?63-i:i;
function draw(){b.innerHTML="";for(let n=0;n<64;n++){const i=at(n),d=document.createElement("div");d.className="q";d.style.cssText=`left:${n%8*70}px;top:${(n>>3)*70}px;background:${S.last.includes(i)||i==sel?((n+(n>>3))%2?"#aaa23a":"#cdd26a"):((n+(n>>3))%2?"#b58863":"#f0d9b5")}`;d.onclick=()=>tap(i);b.append(d);
const c=S.at[i];if(c!="."){const p=document.createElement("div");p.className="p "+(c==c.toUpperCase()?"w":"k");p.style.left=n%8*70+"px";p.style.top=(n>>3)*70+"px";p.textContent=G[c.toLowerCase()]+"\\ufe0e";b.append(p)}
if(sel>=0&&S.moves.some(m=>m[0]==sel&&m[1]==i)){const o=document.createElement("div");o.className="dot";o.style.left=n%8*70+"px";o.style.top=(n>>3)*70+"px";b.append(o)}}document.getElementById("s").textContent=S.over||""}
async function post(m){const r=await fetch("/move",{method:"POST",body:JSON.stringify(m)});S=await r.json();draw()}
async function tap(i){if(sel>=0&&S.moves.some(m=>m[0]==sel&&m[1]==i)){const m=[sel,i];sel=-1;await post(m);if(!S.over)setTimeout(()=>post(null),350);return}sel=S.moves.some(m=>m[0]==i)?i:-1;draw()}
post([]);setInterval(()=>fetch("/beat").then(r=>r.text()).then(t=>{if(t=="close")close()}),400)</script></html>"""


class Page:
    def __init__(self, black: bool, seconds: float):
        from core import chess_brain as cb
        self.board, self.last, self.black, self.order, self.plies = cb.Board(), [], black, "", 0
        me = self

        class H(BaseHTTPRequestHandler):
            def out(self, body, kind):
                data = body.encode()
                self.send_response(200)
                self.send_header("Content-Type", kind + "; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self.out(me.order if self.path == "/beat" else PAGE, "text/plain" if self.path == "/beat" else "text/html")

            def do_POST(self):
                m = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                mine = me.board.white != me.black          # is it the player's turn?
                if m is None or m == [] and me.black and not mine:
                    if not mine and not me.board.status():
                        me.go(cb.best(me.board, seconds, deepest=2))
                elif m and mine:
                    me.go(next(k for k in me.board.legal() if [k[0], k[1]] == m and k[2] in ("", "q")))
                turn = me.board.white != me.black
                self.out(json.dumps({"at": me.board.at, "last": me.last, "turned": me.black, "over": me.board.status(), "moves": [k[:2] for k in me.board.legal()] if turn else []}), "application/json")

            def log_message(self, *_a):
                return None
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def go(self, move):
        self.last = list(move[:2])
        self.board = self.board.after(move)
        self.plies += 1


def chrome(url: str, app: bool = True):
    import subprocess
    import tempfile

    from core import chrome_bridge
    folder = tempfile.mkdtemp(prefix="satranc-")
    return subprocess.Popen([chrome_bridge.chrome_exe(), f"--user-data-dir={folder}", "--no-first-run", "--no-default-browser-check", "--disable-features=SigninInterceptBubble", *(["--window-size=1000,700", "--window-position=5,5", f"--app={url}"] if app else ["--window-size=1100,760", "--window-position=0,0", url])])


def no_model(*_a, **_k):
    raise AssertionError("modele soruldu")
    yield ""


def dump():
    """What the eye saw, when it did not understand."""
    from core import chess_play as cp, reflex, screenview
    r = screenview.monitor_rect()
    p = reflex.Eyes((r["left"], r["top"], r["width"], r["height"]))()
    s = cp.find(p)
    print("   tahta:", s and (round(s.left), round(s.top), round(s.cell, 2), s.light, s.dark), "| ekran", p.shape)
    if s:
        rows = cp.squares(p, s)
        for y in range(8):
            print("   ", " ".join(f"{a:.2f}/{b:3.0f}" for a, b in rows[y * 8:y * 8 + 8]))


def session(**more):
    from core import skydive
    states: list = []

    def show(name, data, _wait):
        if name in ("state", "answer", "bubble"):
            states.append(str(data.get("text")))
    return skydive.Session(brain=no_model, recipes=None, rules=[], keep=False, plays_alone=True, log=lambda t: print("  ", t), show=show, **more).open(), states


def main() -> int:
    faulthandler.enable(all_threads=False)                     # core/logbook.py says why not all of them
    from core import screenview
    bad = 0
    if "--real" in sys.argv:
        won = 0
        for _game in range(3):
            proc = chrome("about:blank", False)
            time.sleep(4)
            s, states = session(open_page=lambda url: bool(chrome(url, False)))
            s.tell("satranç oyna")
            end, shown = time.monotonic() + 240, 0
            while time.monotonic() < end and (s.busy or not s.jobs.empty() or time.monotonic() < end - 235):
                time.sleep(0.5)
                if len(states) != shown:
                    shown = len(states)
                    print("  ", states[-1])
            v = screenview.look()
            print("SONUÇ:", s.played, "| yeniden okunan:", getattr(s, "put_right", "-"), "| önde:", v.title, [(e.role, e.name[:40]) for e in v.elements if e.name][:70])
            dump()
            if "mat ettim" not in str(s.played):          # what stood on the screen, for whoever reads the log
                import base64
                import cv2
                from core import reflex
                r = screenview.monitor_rect()
                print([(e.name, e.rect, e.eid) for e in v.elements if "lay against" in e.name or "PLAY" in e.name])
                print("RESIM an0 " + base64.b64encode(cv2.imencode(".jpg", reflex.Eyes((r["left"], r["top"], r["width"], r["height"]))(), [1, 55])[1]).decode())
            s.close()
            proc.terminate()
            won += "mat ettim" in str(s.played)
            time.sleep(3)
        print("GERÇEK SİTE:", won, "/ 3 kazanıldı")
        return 0
    for black in (False, True):
        page = Page(black, 0.15)
        proc = chrome(page.url)
        ready = time.monotonic() + 40
        while time.monotonic() < ready and "Satran" not in screenview._foreground()[1]:      # the first Chrome of a day takes its time
            time.sleep(0.5)
        time.sleep(1.5)
        s, states = session()
        s.tell("satranç oyna")
        began = time.monotonic()
        while time.monotonic() - began < 280 and (time.monotonic() - began < 4 or s.busy or not s.jobs.empty()):
            time.sleep(0.2)
        won = page.board.status() == "mat" and page.board.white == black
        bad += not won
        print("✓" if won else "✗", "siyahla" if black else "beyazla", "|", page.plies, "hamle,", round(time.monotonic() - began), "sn |", s.played, "|", states[-3:])
        if not won:
            dump()
        s.close()
        page.order = "close"
        time.sleep(1.5)
        page.srv.shutdown()
        proc.terminate()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
