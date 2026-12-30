"""
Skydive's exam: a page opened in the user's Chrome, sixteen jobs said the way he says them, and the page itself as the judge.

Nothing here believes what the model says about itself. The page reports every change to a small server on this computer, and a job
counts only when the page shows it. The result is a number that can be compared after a change: how many, and how long from the end
of the sentence to the thing being done. Nothing leaves the computer except what Skydive always sends (the picture of this page).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.library import fold
from core.swallowed import note as _swallowed

TITLE = "FRIDAY Skydive sinavi"
PAGE = """<!doctype html><html lang="tr"><meta charset="utf-8"><title>FRIDAY Skydive sinavi</title><style>
body{font:17px Segoe UI,sans-serif;margin:24px 40px;color:#123;background:#f6f8fa;max-width:900px}h1{font-size:24px}label{display:block;margin:12px 0 4px}
input[type=text],select,textarea{font:inherit;padding:6px 10px;width:320px}button{font:inherit;padding:8px 18px;margin:8px 8px 8px 0}fieldset{margin:14px 0;width:420px}
.card,.box{display:inline-block;padding:14px 22px;border:1px solid #678;border-radius:8px;margin-right:30px;user-select:none;background:#fff}.box{min-width:200px;min-height:50px;border-style:dashed}canvas{position:absolute;left:560px;top:150px;border:1px solid #678;background:#fff;touch-action:none}</style>
<h1>Proje formu</h1><p>Toplam alan: 248 m². Teslim: 14 Mart.</p>
<canvas id=cizim width=360 height=300 role=img tabindex=0 aria-label="Çizim alanı"></canvas><label for=ad>Proje adı</label><input type=text id=ad><label for=kat>Kat sayısı</label><select id=kat><option>1<option>2<option>3<option>4</select>
<fieldset><legend>Cephe</legend><input type=radio name=cephe id=c1 value=beton checked><label for=c1 style=display:inline> Beton</label>
<input type=radio name=cephe id=c2 value=ahsap><label for=c2 style=display:inline> Ahşap</label> <input type=radio name=cephe id=c3 value=tas><label for=c3 style=display:inline> Taş</label></fieldset>
<input type=checkbox id=havuz><label for=havuz style=display:inline> Havuz</label>
<div><button id=kaydet>Kaydet</button><button id=onizle>Önizle</button></div>
<div style="margin:16px 0"><span class=card id=salon role=button aria-label="Salon kartı">Salon kartı</span><span class=box id=zemin role=group aria-label="Zemin kat kutusu">Zemin kat kutusu</span></div>
<label for=not>Notlar</label><textarea id=not rows=2></textarea><button id=ekle>Notu ekle</button>
<label for=ara>Malzeme ara</label><input type=text id=ara autocomplete=off><div id=sonuc></div><p id=secilen></p>
<div style="position:absolute;left:560px;top:480px;width:340px"><button id=hazirla>Raporu hazırla</button><div id=rapor></div></div>
<div style="height:1500px"></div><button id=arsiv>Arşive taşı</button><div style="height:200px"></div>
<script>const s={clicks:[]},q=i=>document.getElementById(i);let drag=0;
function tell(){for(const i of["ad","kat","not","ara"])s[i]=q(i).value;s.havuz=q("havuz").checked;s.cephe=document.querySelector("[name=cephe]:checked").value;
const r=q("kaydet").getBoundingClientRect(),d=devicePixelRatio,top=(outerHeight-innerHeight);s.kaydet=[(screenX+(outerWidth-innerWidth)/2+r.x)*d,(screenY+top+r.y)*d,r.width*d,r.height*d];s.y=scrollY;
fetch("/state",{method:"POST",body:JSON.stringify(s)}).catch(()=>{})}
document.addEventListener("click",e=>{if(e.isTrusted&&e.detail)s.hits=(s.hits||0)+1},true);for(const b of document.querySelectorAll("button"))b.onclick=()=>{s.clicks.push(b.id);tell()};for(const e of["input","change"])document.addEventListener(e,tell);
let wait=0;q("ara").oninput=()=>{clearTimeout(wait);q("sonuc").innerHTML="";const w=q("ara").value.toLocaleLowerCase("tr");if(w.length>1)wait=setTimeout(()=>{
for(const m of["Meşe parke","Meşe kaplama","Mermer","Brüt beton"].filter(m=>m.toLocaleLowerCase("tr").includes(w))){const b=document.createElement("button");b.textContent=m;
b.onclick=()=>{s.malzeme=m;q("secilen").textContent="Seçilen: "+m;q("sonuc").innerHTML="";tell()};q("sonuc").append(b)}},500)};
q("hazirla").addEventListener("click",()=>{let n=0;const r=q("rapor");r.innerHTML='<progress max=100 value=0 aria-label="Rapor hazırlanıyor"></progress>';const t=setInterval(()=>{n+=4;
r.firstChild.value=n;if(n>=100){clearInterval(t);r.innerHTML="";const b=document.createElement("button");b.textContent="Raporu aç";b.onclick=()=>{s.clicks.push("raporac");tell()};r.append(b)}},120)});
q("salon").onpointerdown=e=>{drag=1;e.preventDefault()};document.addEventListener("pointerup",e=>{const r=q("zemin").getBoundingClientRect();
if(drag&&e.clientX>r.x&&e.clientX<r.right&&e.clientY>r.y&&e.clientY<r.bottom){s.drop=1;q("zemin").textContent="Salon burada"}drag=0;tell()});
{const c=q("cizim"),g=c.getContext("2d");let on=0,p=[];c.onpointerdown=e=>{on=1;p=[[e.offsetX,e.offsetY]];g.beginPath();g.moveTo(e.offsetX,e.offsetY);c.setPointerCapture(e.pointerId)};
c.onpointermove=e=>{if(on){p.push([e.offsetX,e.offsetY]);g.lineTo(e.offsetX,e.offsetY);g.stroke()}};c.onpointerup=()=>{on=0;(s.strokes=s.strokes||[]).push(p.filter((_,i)=>i%2==0||i==p.length-1));tell()}}
setInterval(()=>fetch("/beat").then(r=>r.text()).then(t=>{if(t=="top")scrollTo(0,0);if(t=="close")close();tell()}).catch(()=>{}),250);tell()</script></html>"""


@dataclass
class Task:
    name: str
    words: str
    passed: object                          # (page state, session evidence) -> bool


@dataclass
class Row:
    name: str
    ok: bool
    seconds: float
    moves: int = 0
    first: float = 0.0
    note: str = ""


def _near(mark, rect) -> bool:
    return bool(mark and rect) and abs(mark[0] - (rect[0] + rect[2] / 2)) < rect[2] and abs(mark[1] - (rect[1] + rect[3] / 2)) < rect[3] * 1.5


def _a_circle(strokes) -> bool:
    """Drawn with the mouse, and round: every point about as far from the middle, all the way about."""
    points = [p for s in strokes or () for p in s]
    if len(points) < 10:
        return False
    x, y = ((min(p[i] for p in points) + max(p[i] for p in points)) / 2 for i in (0, 1))
    far = [((px - x) ** 2 + (py - y) ** 2) ** .5 for px, py in points]
    return min(far) > 15 and min(far) > .8 * max(far) and all(any((px - x) * a > 0 and (py - y) * b > 0 for px, py in points) for a in (1, -1) for b in (1, -1))


TASKS = (
    Task("yazma", "Proje adına Villa Deneme yaz", lambda s, _e: s.get("ad", "").strip() == "Villa Deneme"),
    Task("listeden seçme", "Kat sayısını 3 yap", lambda s, _e: s.get("kat") == "3"),
    Task("seçenek", "Cepheyi ahşap yap", lambda s, _e: s.get("cephe") == "ahsap"),
    Task("kutu işaretleme", "Havuz da olsun", lambda s, _e: s.get("havuz") is True),
    Task("adıyla düğme", "Önizle'ye tıkla", lambda s, _e: "onizle" in s.get("clicks", ())),
    Task("iki iş bir cümlede", "Notlara temel tamam yaz ve notu ekle", lambda s, _e: s.get("not", "").strip().lower() == "temel tamam" and "ekle" in s.get("clicks", ())),
    Task("sürükleme", "Salon kartını zemin kat kutusuna sürükle", lambda s, _e: s.get("drop") == 1),
    Task("bilgi okuma", "Toplam alan kaç metrekare yazıyor", lambda _s, e: "248" in e["said"]),
    Task("gösterme", "Kaydet düğmesi nerede, göster", lambda s, e: _near(e["mark"], s.get("kaydet")) and "kaydet" not in s.get("clicks", ())),
    Task("aşağıda bulma", "Sayfanın altındaki Arşive taşı düğmesini bul ve bas", lambda s, _e: "arsiv" in s.get("clicks", ())),
    Task("çıkan sonuçtan seçme", "Malzeme aramasına meşe yaz, çıkanlardan parke olanı seç", lambda s, _e: s.get("malzeme") == "Meşe parke"),
    Task("çizme", "Çizim alanına bir daire çiz", lambda s, _e: _a_circle(s.get("strokes"))),
    Task("karta özet", "Bu sayfayı özetle", lambda _s, e: "248" in e["card"]),
    Task("uzun iş", "Proje adını Kule yap, kat sayısı 4 olsun, cephe taş olsun, havuzu kaldır, sonra kaydet",
         lambda s, _e: s.get("ad", "").strip() == "Kule" and s.get("kat") == "4" and s.get("cephe") == "tas" and s.get("havuz") is False and "kaydet" in s.get("clicks", ())),
    Task("yaptığını geri alma", "Yaptığını geri al",             # the long job, back to what stood there before it
         lambda s, _e: s.get("ad", "").strip() == "Villa Deneme" and s.get("kat") == "3" and s.get("cephe") == "ahsap" and s.get("havuz") is True),
    Task("yüklemeyi bekleme", "Raporu hazırla'ya bas, hazır olunca Raporu aç düğmesine tıkla", lambda s, _e: "raporac" in s.get("clicks", ())),
)


PRESSES = {"adıyla düğme": {"onizle"}, "iki iş bir cümlede": {"ekle"}, "aşağıda bulma": {"arsiv"}, "uzun iş": {"kaydet"}, "yüklemeyi bekleme": {"hazirla", "raporac"}}


class Page:
    def __init__(self, own_profile: bool = False):
        self.state: dict = {}
        self.order = ""
        self.seen = threading.Event()
        me = self

        class H(BaseHTTPRequestHandler):
            def _send(self, body: str, kind="text/plain"):
                data = body.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", kind + "; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/beat":
                    word, me.order = me.order, ""
                    self._send(word)
                else:
                    self._send(PAGE, "text/html")

            def do_POST(self):
                try:
                    me.state = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                    me.seen.set()
                except ValueError as exc:
                    _swallowed(exc)
                self._send("ok")

            def log_message(self, *_a):
                return None
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/"
        threading.Thread(target=self.srv.serve_forever, daemon=True, name="skydive-exam").start()
        self.dir = Path(tempfile.mkdtemp(prefix="skydive-")) if own_profile else None
        self.proc = None

    def open(self) -> str:
        """'' when the page is on the screen, else why not."""
        from core import chrome_bridge
        exe = chrome_bridge.chrome_exe()
        if not exe:
            return "Google Chrome bulunamadı."
        args = [exe, f"--app={self.url}", "--window-size=1100,900", "--window-position=60,40"]
        if self.dir:
            args += [f"--user-data-dir={self.dir}", "--no-first-run", "--no-default-browser-check"]
        self.proc = subprocess.Popen(args)
        return "" if self.seen.wait(25) else "Sınav sayfası açılmadı."

    def close(self) -> None:
        self.order = "close"
        time.sleep(0.7)
        self.srv.shutdown()
        self.srv.server_close()
        if self.dir:
            if self.proc is not None:
                self.proc.terminate()
            shutil.rmtree(self.dir, ignore_errors=True)


@dataclass
class Result:
    rows: list = field(default_factory=list)
    why: str = ""

    @property
    def passed(self) -> int:
        return sum(r.ok for r in self.rows)

    def text(self) -> str:
        if self.why:
            return self.why
        good = [r for r in self.rows if r.ok]
        took = sorted(r.seconds for r in good)
        lines = [f"{'✓' if r.ok else '✗'} {r.name}: " + (f"{r.seconds:.1f} sn, {r.moves} hamle" if r.ok else r.note or "olmadı") for r in self.rows]
        head = f"Skydive sınavı: {self.passed}/{len(self.rows)}" + (f", ortanca {took[len(took) // 2]:.1f} saniye" if took else "")
        return head + "\n" + "\n".join(lines)


def run(make_session, page: Page | None = None, tasks=TASKS, limit: float = 45.0, on_row=None, stop=None) -> Result:
    """make_session(show, say) -> an opened Session. The page is judged, not the session's own report."""
    page = page or Page()
    out = Result()
    seen = {"said": "", "mark": None, "card": ""}

    def show(name, d, _wait):
        if name == "mark":
            (x, y), (fx, fy, fw, fh), (w, h) = d["monitor"], d["rect"], d["size"]
            seen["mark"] = (x + (fx + fw / 2) * w, y + (fy + fh / 2) * h)
        elif name == "answer":
            seen["said"] += " " + d.get("text", "")
        elif name == "card":
            seen["card"] = d.get("text", "")

    s = None
    try:
        out.why = page.open()
        if out.why:
            return out
        time.sleep(1.0)
        asked_for: set = set()
        s = make_session(show, lambda text: seen.__setitem__("said", seen["said"] + " " + text))
        for t in tasks:
            if stop is not None and stop.is_set():
                out.why = "Sınav yarıda durduruldu."
                break
            seen.update(said="", mark=None, card="")
            page.order = "top"
            time.sleep(0.8)
            firsts, at = len(s.timings), time.monotonic()
            done = 0.0
            s.tell(t.words)
            quiet = 0.0
            while time.monotonic() - at < limit:
                if t.passed(page.state, seen):
                    done = time.monotonic() - at
                    break
                still = not s.busy and s.jobs.empty()
                quiet = quiet or time.monotonic() if still else 0.0
                if quiet and time.monotonic() - quiet > 1.5:
                    break
                time.sleep(0.03)
            end = time.monotonic() + 8                     # what she does after it is right counts too: ticked twice is not ticked
            while done and (s.busy or not s.jobs.empty()) and time.monotonic() < end:
                time.sleep(0.05)
            time.sleep(0.35)
            if done and not t.passed(page.state, seen):
                done = 0.0
            asked_for |= PRESSES.get(t.name, set())
            strange = set(page.state.get("clicks", ())) - asked_for
            if strange:                                    # right, but she also pressed what nobody asked for
                done = 0.0
                asked_for |= strange
            row = Row(t.name, bool(done), done or time.monotonic() - at, 0, s.timings[firsts] if len(s.timings) > firsts else 0.0,
                      "" if done else "; ".join(f"{h.action} {h.target} {h.note}".strip() for h in s.pilot.history[-3:])[:160] or "hiç hamle yapmadı")
            if strange:
                row.note = "istenmeyen düğmeye bastı: " + ", ".join(sorted(strange))
            row.moves = len(s.pilot.history)
            out.rows.append(row)
            if on_row:
                on_row(row)
            end = time.monotonic() + 6                     # the last word of this job must not run into the next one
            while (s.busy or not s.jobs.empty()) and time.monotonic() < end:
                time.sleep(0.05)
            if s.busy:
                s.halt()
                time.sleep(0.3)
    except Exception as exc:
        _swallowed(exc)
        out.why = f"Sınav bitmedi: {type(exc).__name__}: {str(exc)[:120]}"
    finally:
        if s is not None:
            s.close("Sınav bitti.")
        page.close()
    return out


def echo(_ask, _view, _jpeg, got, _before, _results=""):
    """A writer that says back what was read: whether the page's words reach the card, without a model."""
    yield got.get("selected") or got.get("text") or ""


# ── a stand-in for the model that reads the same list of controls: what is left is FRIDAY's own eyes, hands and speed ──────
def reader(delay: float = 0.0):
    """A brain that finds its target by name in the controls it was given. For measuring FRIDAY without a model."""
    def find(view, *names):
        for name in names:
            for e in (*view.elements, *view.away):
                if fold(name) == fold(e.name) and e.interactable:
                    return e.eid
        for name in names:
            for e in view.elements:
                if fold(name) in fold(e.name):
                    return e.eid
        return None

    def brain(words, view, _jpeg, _map, history, _extra, _heavy):
        time.sleep(delay)
        said = words.rsplit("KULLANICININ SON SÖZÜ: ", 1)[-1]
        c = lambda *n: {"action": "click", "element": find(view, *n)}      # noqa: E731
        end = {"action": "done", "text": "oldu"}
        say = ""
        if "daire" in said:
            el = next((e for e in view.elements if "Çizim" in e.name), None)
            k = (_map or {}).get("k") or 1
            acts = [{"action": "draw", "element": el and el.eid, "shapes": [{"kind": "circle", "x": (el.center[0] - _map["left"]) * k, "y": (el.center[1] - _map["top"]) * k, "r": 70 * k}]}, end] if el else [end]
        elif "Kule" in said:
            acts = [{"action": "clear_and_type", "element": find(view, "Proje adı"), "text": "Kule"}, c("Kat sayısı"),
                    {"action": "select", "element": find(view, "Kat sayısı"), "text": "4"}, c("Taş"), {"action": "uncheck", "element": find(view, "Havuz")}, c("Kaydet"), end]
        elif "Raporu" in said:
            acts = [c("Raporu aç"), end] if find(view, "Raporu aç") is not None else [c("Raporu hazırla"), {"action": "wait_until", "until": "text", "text": "Raporu aç", "seconds": 20}]
        elif "Malzeme" in said:
            there = find(view, "Meşe parke")
            acts = [c("Meşe parke"), end] if there is not None else [{"action": "clear_and_type", "element": find(view, "Malzeme ara"), "text": "meşe"}]
        elif "Proje adına" in said:
            acts = [{"action": "type", "element": find(view, "Proje adı"), "text": "Villa Deneme"}, end]
        elif "Kat sayısını" in said:
            acts = [{"action": "select", "element": find(view, "Kat sayısı"), "text": "3"}, end]
        elif "ahşap" in said:
            acts = [c("Ahşap"), end]
        elif "Havuz" in said:
            acts = [c("Havuz"), end]
        elif "Notlara" in said:
            acts = [{"action": "type", "element": find(view, "Notlar"), "text": "temel tamam"}, c("Notu ekle"), end]
        elif "sürükle" in said:
            acts = [{"action": "drag", "element": find(view, "Salon kartı"), "to_element": find(view, "Zemin kat kutusu")}, end]
        elif "alan" in said:
            line = next((e.name for e in view.elements if "Toplam alan" in e.name), "")
            say, acts = line, [end]
        elif "nerede" in said:
            acts = [{"action": "point", "element": find(view, "Kaydet"), "shape": "circle", "text": "Burada"}, end]
        elif "Arşive" in said:
            at = find(view, "Arşive taşı")
            acts = [c("Arşive taşı"), end] if at is not None else [{"action": "scroll", "direction": "down", "amount": 15}]
        else:
            acts = [{"action": "fail", "text": "bilmiyorum"}]
        yield json.dumps({"say": say, "thought": "", "actions": acts}, ensure_ascii=False)
    return brain
