"""Skydive's reflexes in real games on this computer's own desktop: a page in Chrome with four fast games, the page keeps the score.

    python tools/skydive_games.py --own-profile          every game once; exit code 1 when one is played badly

A stand-in reads the plan out of what the page says about itself (where the ball and the player stand); eyes, hands, tracking and timing
are FRIDAY's own. What a real model makes of a game it has never seen is another question, and is asked with --model.
"""
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

PAGE = """<!doctype html><html lang="tr"><meta charset="utf-8"><title>FRIDAY oyun sinavi</title><style>
body{font:17px Segoe UI,sans-serif;margin:16px 40px;background:#20242c;color:#eee}button{font:inherit;padding:8px 18px;margin:0 8px 12px 0}canvas{display:block;background:#12141e;outline:none}</style>
<div><button id=fare>Fare topu</button><button id=tus>Tuş topu</button><button id=kosu>Koşu</button><button id=hedef>Hedef</button></div>
<canvas id=c width=720 height=480 tabindex=0></canvas><p id=skor></p>
<script>const c=document.getElementById("c"),g=c.getContext("2d"),s={},K={};let game="",t0=0,last=0,o={},mouse=360;const WAIT=3000,LONG=20000;
const R=Math.random,box=(x,y,w,h,f)=>{g.fillStyle=f;g.fillRect(x,y,w,h)};
addEventListener("keydown",e=>{K[e.code]=1;if(["Space","ArrowLeft","ArrowRight"].includes(e.code))e.preventDefault();if(e.code=="Space"&&game=="kosu"&&o.y==0)o.v=780});addEventListener("keyup",e=>{K[e.code]=0});
c.onpointermove=e=>{mouse=e.offsetX};
c.onpointerdown=e=>{if(game=="hedef"&&run()){const q=o.at;if(q&&e.offsetX>=q[0]&&e.offsetX<=q[0]+36&&e.offsetY>=q[1]&&e.offsetY<=q[1]+36){o.good++;o.react.push(performance.now()-q[2]);target()}else o.bad++}};
const run=()=>{const t=performance.now()-t0;return t>WAIT&&t<WAIT+LONG};
function target(){o.at=[20+R()*640,20+R()*400,performance.now()]}
function start(id){game=id;t0=last=performance.now();o={x:300,y:80,vx:560,vy:760,p:360,good:0,bad:0,react:[],things:[640],sp:480,next:1.2,v:0};if(id=="kosu")o.y=0;if(id=="hedef")o.at=[342,222,t0+WAIT];c.focus()}
for(const b of document.querySelectorAll("button"))b.onclick=()=>{start(b.id);tell()};
function step(d){if(game=="fare"||game=="tus"){o.p=game=="fare"?mouse:o.p+d*900*((K.ArrowRight||0)-(K.ArrowLeft||0));o.p=Math.min(670,Math.max(50,o.p));o.x+=o.vx*d;o.y+=o.vy*d;
if(o.x<0&&o.vx<0||o.x>706&&o.vx>0)o.vx=-o.vx;if(o.y<0&&o.vy<0)o.vy=-o.vy;if(o.y>436&&o.vy>0){Math.abs(o.x+7-o.p)<57?o.good++:o.bad++;o.vy=-o.vy;o.vx=(R()<.5?-1:1)*(420+R()*380)}}
if(game=="kosu"){o.v-=2600*d;o.y=Math.max(0,o.y+o.v*d);if(o.y==0&&o.v<0)o.v=0;o.sp+=16*d;o.things=o.things.map(x=>x-o.sp*d);
if(o.things.length&&o.things[0]<96&&o.things[0]+22>66&&o.y<38){o.bad++;o.things.shift()}else if(o.things.length&&o.things[0]<30){o.good++;o.things.shift()}o.next-=d;if(o.next<=0){o.things.push(740);o.next=.95+R()*.7}}
if(game=="hedef"&&o.at&&performance.now()-o.at[2]>600){o.bad++;target()}}
function draw(){g.clearRect(0,0,720,480);if(game=="fare"||game=="tus"){box(o.x,o.y,14,14,"#ffffff");box(o.p-50,452,100,12,"#3d8bff")}
if(game=="kosu"){box(0,430,720,3,"#777");box(66,392-o.y,30,38,"#35d07f");for(const x of o.things)box(x,392,22,38,"#ff4d4f")}if(game=="hedef"&&o.at)box(o.at[0],o.at[1],36,36,"#ff4d4f")}
function frame(n){if(game){let d=Math.min(.05,(n-last)/1000);last=n;if(run())step(d);draw();document.getElementById("skor").textContent=run()?"":(n-t0<WAIT?"Hazır…":"Bitti: "+o.good+" iyi, "+o.bad+" kötü")}requestAnimationFrame(frame)}requestAnimationFrame(frame);
function tell(){const r=c.getBoundingClientRect(),d=devicePixelRatio,top=outerHeight-innerHeight;s.canvas=[(screenX+(outerWidth-innerWidth)/2+r.x)*d,(screenY+top+r.y)*d,r.width*d,r.height*d];s.d=d;s.game=game;
s.wait=performance.now()-t0<WAIT;s.over=game&&performance.now()-t0>WAIT+LONG;s.good=o.good;s.bad=o.bad;s.x=o.x;s.p=o.p;s.react=(o.react||[]).slice(-200);s.sp=o.sp;fetch("/state",{method:"POST",body:JSON.stringify(s)}).catch(()=>{})}
setInterval(()=>fetch("/beat").then(r=>r.text()).then(t=>{if(t=="close")close();tell()}).catch(()=>{}),250);tell()</script></html>"""

GAMES = (("fare", "Fare topu", "Fare topu oyununu oyna", 0.92), ("tus", "Tuş topu", "Tuş topu oyununu oyna", 0.85), ("kosu", "Koşu", "Koşu oyununu oyna", 0.85), ("hedef", "Hedef", "Hedef oyununu oyna", 0.85))


def reader(page):
    """The button first; then, with the game on the screen, the plan that fits it; at the end, done."""
    def brain(words, view, _jpeg, m, _history, _extra, _heavy, film=()):
        s = page.state
        said = words.rsplit("KULLANICININ SON SÖZÜ: ", 1)[-1]
        name, label = next((i, b) for i, b, w, _n in GAMES if w in said)
        if s.get("game") != name:
            el = next((e for e in view.elements if e.name == label), None)
            yield json.dumps({"actions": [{"action": "click", "element": el.eid}] if el else [{"action": "wait", "seconds": 0.3}]})
            return
        if s.get("over"):
            yield json.dumps({"actions": [{"action": "done"}]})
            return
        k = m["k"]
        x0, y0, w, h = ((s["canvas"][0] - m["left"]) * k, (s["canvas"][1] - m["top"]) * k, s["canvas"][2] * k, s["canvas"][3] * k)
        f = w / 720

        def at(x, y):
            return {"x": x0 + x * f, "y": y0 + y * f}
        ball, meet = {"name": "top", **at(307, 87)}, y0 + 444 * f
        plan = {"fare": ([ball], [{"do": "mouse", "object": "top", "axis": "x", "meet": meet}]),
                "tus": ([ball, {"name": "raket", **at(360, 458)}], [{"do": "steer", "player": "raket", "object": "top", "axis": "x", "keys": ["left", "right"], "meet": meet}]),
                "kosu": ([{"name": "ben", **at(81, 411)}, {"name": "engel", **at(651, 411), "many": True}],
                         [{"do": "press", "keys": "space", "when": {"object": "engel", "player": "ben", "within": 0.13}, "cooldown": 0.35}]),
                "hedef": ([{"name": "hedef", **at(360, 240), "many": True}], [{"do": "click", "object": "hedef", "cooldown": 0.05}])}[name]
        yield json.dumps({"actions": [{"action": "play", "region": [x0, y0, w, h], "seconds": 40, "still": 5, "objects": plan[0], "rules": plan[1]}]})
    return brain


def main() -> int:
    from core import skydive, skydive_exam
    skydive_exam.PAGE = PAGE
    page = skydive_exam.Page(own_profile="--own-profile" in sys.argv)
    print(page.open() or "sayfa açık")
    time.sleep(2.5)
    said: list = []
    extra = {} if "--model" in sys.argv else {"brain": reader(page)}
    s = skydive.Session(recipes=None, rules=[], keep=False, log=lambda t: said.append(t), **extra).open()
    s.coach_s = 1e9 if extra else s.coach_s
    bad = 0
    try:
        for name, _label, words, need in GAMES:
            s.played = ""
            s.tell(words)
            end = time.monotonic() + 45
            while time.monotonic() < end and not (page.state.get("game") == name and page.state.get("over") and not s.busy and s.jobs.empty()):
                time.sleep(0.1)
            st = page.state
            good, wrong = st.get("good") or 0, st.get("bad") or 0
            share = good / max(1, good + wrong)
            react = f", tepki ortanca {statistics.median(st['react']):.0f} ms" if st.get("react") else ""
            ok = share >= need and good >= 8 and st.get("game") == name
            bad += not ok
            print(f"{'✓' if ok else '✗'} {words}: {good} iyi, {wrong} kötü (%{100 * share:.0f}){react} | {s.played}")
            if not ok:
                print("   ", said[-4:], [(h.action, h.note) for h in s.pilot.history][-4:])
            time.sleep(0.5)
    finally:
        s.close()
        page.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
