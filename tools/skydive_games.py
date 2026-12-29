"""Skydive's reflexes in real games on this computer's own desktop: a page in Chrome with seven of them, the page keeps the score.

    python tools/skydive_games.py --own-profile          every game once; exit code 1 when one is played badly

A stand-in reads the plan out of what the page says about itself (where the ball and the player stand); eyes, hands, tracking and timing
are FRIDAY's own. What a real model makes of a game it has never seen is another question, and is asked with --model (the key in FRIDAY's settings) or --github NAME (a free model of GitHub Models, with GITHUB_TOKEN).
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
<div><button id=fare>Fare topu</button><button id=tus>Tuş topu</button><button id=kosu>Koşu</button><button id=hedef>Hedef</button><button id=iki>İki kişilik</button><button id=nisan>Nişan</button><button id=akor>Bütün tuşlar</button></div>
<canvas id=c width=720 height=480 tabindex=0></canvas><p id=skor></p>
<script>const c=document.getElementById("c"),g=c.getContext("2d"),s={},K={};let game="",t0=0,last=0,o={},mouse=360;const WAIT=3000,LONG=20000;
const SOLID=[[0,330,480,30],[290,262,110,8],[150,194,120,8]],POOLS=[[110,36,"su"],[190,36,"ates"]],PLATES=[[440,326],[160,190]],PAD={ates:["KeyA","KeyD","KeyW"],su:["ArrowLeft","ArrowRight","ArrowUp"]};
const plateDown=()=>["ates","su"].some(n=>PLATES.some(([x,y])=>o[n][0]>x-14&&o[n][0]<x+26&&Math.abs(o[n][1]+24-y-4)<6));
function two(d){const n=Object.values(K).filter(v=>v).length;o.most=Math.max(o.most,n);for(const w of ["ates","su"]){const p=o[w],[l,r,u]=PAD[w];const x=Math.min(464,Math.max(0,p[0]+170*d*((K[r]||0)-(K[l]||0))));
if(!(!plateDown()&&x<212&&x+16>206&&p[1]<194&&p[1]+24>134))p[0]=x;if(K[u]&&p[3]){p[2]=-430;p[3]=0}p[2]+=1150*d;let y=p[1]+p[2]*d;p[3]=0;
for(const [sx,sy,sw] of SOLID)if(p[2]>=0&&p[1]+24<=sy+.5&&y+24>=sy&&p[0]+16>sx&&p[0]<sx+sw){y=sy-24;p[2]=0;p[3]=1}p[1]=y;
if(p[3]&&y>290&&POOLS.some(([x,pw,who])=>who==w&&p[0]+12>x&&p[0]+4<x+pw)){p[0]=w=="ates"?30:60;p[1]=300;p[2]=0;o.bad++}}
if(o.ates[1]<190&&o.su[1]<190&&o.ates[0]<195&&o.su[0]<200&&!o.good){o.good=1;o.took=(performance.now()-t0-WAIT)/1000}}
function newAim(){const a=R()*6.28,q=60+R()*200;o.aim=[Math.cos(a)*q,Math.sin(a)*q*.7,performance.now()]}
addEventListener("mousemove",e=>{if(game=="nisan"&&document.pointerLockElement){o.aim[0]-=e.movementX*.6;o.aim[1]-=e.movementY*.6}});
addEventListener("mousedown",()=>{if(game=="nisan"&&run()){if(Math.abs(o.aim[0])<15&&Math.abs(o.aim[1])<15){o.good++;o.react.push(performance.now()-o.aim[2]);newAim()}else o.bad++}});
const R=Math.random,box=(x,y,w,h,f)=>{g.fillStyle=f;g.fillRect(x,y,w,h)};
addEventListener("keydown",e=>{K[e.code]=1;if(["Space","ArrowLeft","ArrowRight"].includes(e.code))e.preventDefault();if(e.code=="Space"&&game=="kosu"&&o.y==0)o.v=780});addEventListener("keyup",e=>{K[e.code]=0});
c.onpointermove=e=>{mouse=e.offsetX};
c.onpointerdown=e=>{if(game=="hedef"&&run()){const q=o.at;if(q&&e.offsetX>=q[0]&&e.offsetX<=q[0]+36&&e.offsetY>=q[1]&&e.offsetY<=q[1]+36){o.good++;o.react.push(performance.now()-q[2]);target()}else o.bad++}};
const run=()=>{const t=performance.now()-t0;return t>WAIT&&t<WAIT+long()&&!(game=="iki"&&o.good)};
function target(){o.at=[20+R()*640,20+R()*400,performance.now()]}
function start(id){game=id;t0=last=performance.now();o={x:300,y:80,vx:560,vy:760,p:360,good:0,bad:0,react:[],things:[640],sp:480,next:1.2,v:0};if(id=="kosu")o.y=0;if(id=="hedef")o.at=[342,222,t0+WAIT];if(id=="iki"){o.ates=[30,306,0,1];o.su=[60,306,0,1];o.most=0}if(id=="nisan"){newAim();c.requestPointerLock()}if(id=="akor")o.most=0;c.focus()}
for(const b of document.querySelectorAll("button"))b.onclick=()=>{start(b.id);tell()};
const long=()=>game=="iki"?70000:game=="akor"?12000:LONG;
function step(d){if(game=="iki")two(d);if(game=="akor"){const n=Object.values(K).filter(v=>v).length;o.most=Math.max(o.most,n);if(n>30)o.good=1}if(game=="fare"||game=="tus"){o.p=game=="fare"?mouse:o.p+d*900*((K.ArrowRight||0)-(K.ArrowLeft||0));o.p=Math.min(670,Math.max(50,o.p));o.x+=o.vx*d;o.y+=o.vy*d;
if(o.x<0&&o.vx<0||o.x>706&&o.vx>0)o.vx=-o.vx;if(o.y<0&&o.vy<0)o.vy=-o.vy;if(o.y>436&&o.vy>0){Math.abs(o.x+7-o.p)<57?o.good++:o.bad++;o.vy=-o.vy;o.vx=(R()<.5?-1:1)*(420+R()*380)}}
if(game=="kosu"){o.v-=2600*d;o.y=Math.max(0,o.y+o.v*d);if(o.y==0&&o.v<0)o.v=0;o.sp+=16*d;o.things=o.things.map(x=>x-o.sp*d);
if(o.things.length&&o.things[0]<96&&o.things[0]+22>66&&o.y<38){o.bad++;o.things.shift()}else if(o.things.length&&o.things[0]<30){o.good++;o.things.shift()}o.next-=d;if(o.next<=0){o.things.push(740);o.next=.95+R()*.7}}
if(game=="hedef"&&o.at&&performance.now()-o.at[2]>600){o.bad++;target()}}
function draw(){g.clearRect(0,0,720,480);if(game=="fare"||game=="tus"){box(o.x,o.y,14,14,"#ffffff");box(o.p-50,452,100,12,"#3d8bff")}
if(game=="kosu"){box(0,430,720,3,"#777");box(66,392-o.y,30,38,"#35d07f");for(const x of o.things)box(x,392,22,38,"#ff4d4f")}if(game=="hedef"&&o.at)box(o.at[0],o.at[1],36,36,"#ff4d4f");
if(game=="nisan"){box(360+o.aim[0]-17,240+o.aim[1]-17,34,34,"#ff4d4f");g.strokeStyle="#7f8";g.beginPath();g.moveTo(345,240);g.lineTo(352,240);g.moveTo(368,240);g.lineTo(375,240);g.stroke()}
if(game=="iki"){g.save();g.scale(4/3,4/3);for(const q of SOLID)box(...q,"#5a5f6b");for(const [x,w,who] of POOLS)box(x,330,w,8,who=="su"?"#c8501e":"#1e64c8");for(const [x,y] of PLATES)box(x,y,26,4,"#28c8c8");if(!plateDown())box(206,134,6,60,"#aaaaaa");
for(const [w,f,e] of [["ates","#f02828","#ffc800"],["su","#28a0fa","#ffffff"]]){const p=o[w];box(p[0],p[1],16,24,f);box(p[0]+3,p[1]+5,10,5,e)}g.restore()}}
function frame(n){if(game){let d=Math.min(.05,(n-last)/1000);last=n;if(run())step(d);draw();document.getElementById("skor").textContent=run()?"":(n-t0<WAIT?"Hazır…":"Bitti: "+o.good+" iyi, "+o.bad+" kötü")}requestAnimationFrame(frame)}requestAnimationFrame(frame);
function tell(){const r=c.getBoundingClientRect(),d=devicePixelRatio,top=outerHeight-innerHeight;s.canvas=[(screenX+(outerWidth-innerWidth)/2+r.x)*d,(screenY+top+r.y)*d,r.width*d,r.height*d];s.d=d;s.game=game;
s.wait=performance.now()-t0<WAIT;s.over=game&&performance.now()-t0>WAIT&&!run();if(s.over&&document.pointerLockElement)document.exitPointerLock();s.most=o.most;s.took=o.took;s.good=o.good;s.bad=o.bad;s.x=o.x;s.p=o.p;s.react=(o.react||[]).slice(-200);s.sp=o.sp;fetch("/state",{method:"POST",body:JSON.stringify(s)}).catch(()=>{})}
setInterval(()=>fetch("/beat").then(r=>r.text()).then(t=>{if(t=="close")close();tell()}).catch(()=>{}),250);tell()</script></html>"""

GAMES = (("fare", "Fare topu", "Fare topu oyununu oyna", 0.92), ("tus", "Tuş topu", "Tuş topu oyununu oyna", 0.85), ("kosu", "Koşu", "Koşu oyununu oyna", 0.85), ("hedef", "Hedef", "Hedef oyununu oyna", 0.85),
         ("iki", "İki kişilik", "İki kişilik oyunu oyna: ateşi ve suyu üst kata çıkar", 0.3), ("nisan", "Nişan", "Nişan oyununu oyna", 0.7), ("akor", "Bütün tuşlar", "Bütün tuşlar oyununda hepsine birden bas", 0.5))
LEAST = {"iki": 1, "akor": 1}


TWO = [
    {"do": "path", "player": "ateş", "keys": {"left": "a", "right": "d", "jump": "w"}, "path": [
        {"x": 170, "y": 318}, {"x": 245, "y": 318, "jump": True}, {"x": 272, "y": 318}, {"x": 310, "y": 250, "jump": True}, {"x": 296, "y": 250},
        {"x": 250, "y": 182, "jump": True}, {"x": 228, "y": 182}, {"x": 172, "y": 182, "wait": {"object": "su", "in": [430, 290, 45, 45]}}]},
    {"do": "path", "player": "su", "keys": ["left", "right", "up"], "path": [
        {"x": 95, "y": 318}, {"x": 165, "y": 318, "jump": True}, {"x": 452, "y": 318}, {"x": 272, "y": 318, "wait": {"object": "ateş", "in": [150, 165, 45, 30]}},
        {"x": 310, "y": 250, "jump": True}, {"x": 296, "y": 250}, {"x": 250, "y": 182, "jump": True}, {"x": 190, "y": 182}]}]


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
        if name == "akor":
            yield json.dumps({"actions": [{"action": "wait", "seconds": 1}] if s.get("wait") else [{"action": "keys_together", "keys": ["all"], "seconds": 0.6}, {"action": "wait", "seconds": 2}]})
            return
        k = m["k"]
        x0, y0, w, h = ((s["canvas"][0] - m["left"]) * k, (s["canvas"][1] - m["top"]) * k, s["canvas"][2] * k, s["canvas"][3] * k)
        f = w / 720

        def at(x, y):
            return {"x": x0 + x * f, "y": y0 + y * f}

        def up(x, y):
            return at(x * 4 / 3, y * 4 / 3)

        def zone(b):
            p = up(b[0], b[1])
            return [p["x"], p["y"], b[2] * f * 4 / 3, b[3] * f * 4 / 3]
        ball, meet = {"name": "top", **at(307, 87)}, y0 + 444 * f
        plan = {"fare": ([ball], [{"do": "mouse", "object": "top", "axis": "x", "meet": meet}]),
                "tus": ([ball, {"name": "raket", **at(360, 458)}], [{"do": "steer", "player": "raket", "object": "top", "axis": "x", "keys": ["left", "right"], "meet": meet}]),
                "kosu": ([{"name": "ben", **at(81, 411)}, {"name": "engel", **at(651, 411), "many": True}],
                         [{"do": "press", "keys": "space", "when": {"object": "engel", "player": "ben", "within": 0.13}, "cooldown": 0.35}]),
                "iki": ([{"name": "ateş", **up(38, 320), "look": [16 * f * 4 / 3, 24 * f * 4 / 3]}, {"name": "su", **up(68, 320)}], [
                    {**r, "path": [{**p, **up(p["x"], p["y"]), **({"wait": {**p["wait"], "in": zone(p["wait"]["in"])}} if p.get("wait") else {})} for p in r["path"]]} for r in TWO]),
                "nisan": ([{"name": "hedef", "color": "#ff4d4f", "size": 34 * f}], [{"do": "aim", "object": "hedef", "fire": "left", "cooldown": 0.12}]),
                "hedef": ([{"name": "hedef", **at(360, 240), "many": True}], [{"do": "click", "object": "hedef", "cooldown": 0.05}])}[name]
        yield json.dumps({"actions": [{"action": "play", "region": [x0, y0, w, h], "seconds": 80 if name == "iki" else 40, "still": 5, "objects": plan[0], "rules": plan[1]}]})
    return brain


def github(name: str):
    """A real model that has never seen these games: it gets what FRIDAY's own gets, the words, the list and the picture."""
    import base64
    import os
    import urllib.error
    import urllib.request

    from core import skydive

    def brain(words, view, jpeg, m, history, extra, _heavy, film=()):
        pic = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(j).decode()}} for j in [jpeg, *(f[1] for f in film[:1])]]
        body = {"model": name, "messages": [{"role": "user", "content": [{"type": "text", "text": skydive.question(words, view, m, history, extra)}, *pic]}]}
        req = urllib.request.Request("https://models.github.ai/inference/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"})
        at = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                raw = r.read()
            if not raw.lstrip().startswith(b"{"):
                print("    MODEL yerine başka bir şey geldi:", raw[:300])
            said = json.loads(raw)["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as exc:
            print("    MODEL cevap vermedi:", exc.code, exc.read()[:300])
            raise
        print(f"    MODEL {time.monotonic() - at:.0f} sn:", " ".join(said.split())[:1500])
        yield said
    return brain


def main() -> int:
    from core import skydive, skydive_exam
    skydive_exam.PAGE = PAGE
    page = skydive_exam.Page(own_profile="--own-profile" in sys.argv)
    print(page.open() or "sayfa açık")
    time.sleep(2.5)
    said: list = []
    other = github(sys.argv[sys.argv.index("--github") + 1]) if "--github" in sys.argv else None
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else [g[0] for g in GAMES]
    extra = {} if "--model" in sys.argv else {"brain": other or reader(page)}
    s = skydive.Session(recipes=None, rules=[], keep=False, log=lambda t: said.append(t), **extra).open()
    s.coach_s = 1e9 if extra and not other else s.coach_s
    bad = 0
    try:
        for name, _label, words, need in GAMES:
            if name not in only:
                continue
            s.played = ""
            s.tell(words)
            end = time.monotonic() + (90 if name == "iki" else 45)
            while time.monotonic() < end and not (page.state.get("game") == name and page.state.get("over") and not s.busy and s.jobs.empty()):
                time.sleep(0.1)
            st = page.state
            good, wrong = st.get("good") or 0, st.get("bad") or 0
            share = good / max(1, good + wrong)
            react = f", tepki ortanca {statistics.median(st['react']):.0f} ms" if st.get("react") else ""
            ok = share >= need and good >= LEAST.get(name, 8) and st.get("game") == name
            bad += not ok
            print(f"{'✓' if ok else '✗'} {words}: {good} iyi, {wrong} kötü (%{100 * share:.0f}){react} | {s.played}" + (f" | en çok {st.get('most')} tuş aynı anda" if st.get("most") else "") + (f" | {st['took']:.1f} sn'de bitti" if st.get("took") else ""))
            if not ok:
                print("   ", said[-4:], [(h.action, h.note) for h in s.pilot.history][-4:])
            time.sleep(0.5)
    finally:
        s.close()
        page.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
