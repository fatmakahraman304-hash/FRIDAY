"""Trials: Skydive. The screen, the model, the mouse and the microphone are stand-ins; the session, its rules and its windows are real."""
from __future__ import annotations

import asyncio
import json
import threading
import time
import types

from core.trials import need, trial
from core.trials._kit import Mock, Screen, patch, use


class Hands:
    """Writes down what it is told to do."""
    MOVE_S = HOVER_S = AFTER_CLICK_S = AFTER_KEY_S = 0.0

    def __init__(self):
        self.did, self.each = [], lambda: None

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def hand(*a, **_k):
            what = a[0] if a else ""
            self.did.append((name, getattr(what, "label", what)))
            self.each()
            return True
        hand.__name__ = name
        return hand

    def release_all(self):
        return None


class Desk:
    """A screen with named buttons and a scripted model. Every hand movement changes the screen."""

    def __init__(self, labels, *answers, **parts):
        from core import screenview as sv
        from core import skydive
        self.away = None
        self.labels, self.answers, self.asked = labels, list(answers), []
        self.hands, self.shown, self.said, self.mouse = Hands(), [], [], [100, 100]
        self.sv = sv
        self.s = skydive.Session(show=lambda n, d, w: self.shown.append((n, d)), say=self.said.append, hands=self.hands, mouse=lambda: tuple(self.mouse),
                                 look=self.look, settle=lambda _stop=None: self.look()[0], brain=self.brain,
                                 open_app=lambda n: self.hands.did.append(("open_app", n)) or "açıldı", **{"front": lambda: "deneme.exe", "open_page": lambda url: self.hands.did.append(("page", url)) or True, "speed": "fast",
                                    "rules": [], "recipes": None, **parts})

    def look(self):
        els = [self.sv.Element(i + 1, "button", name, "", 100, 100 + 40 * i, 80, 30) for i, name in enumerate(self.labels)]
        v = self.sv.View(source="uia", degraded=False, app="deneme", title="Deneme", pid=4242, bounds=(0, 0, 1000, 800), window_rect=(0, 0, 1000, 800), elements=els)
        v.digest = str(len(self.hands.did))
        v.away = self.away() if self.away else []
        return v, b"jpg", {"left": 0, "top": 0, "k": 1.0, "w": 1000, "h": 800}

    def brain(self, words, _view, _jpeg, _map, _history, extra, _heavy):
        self.asked.append(words + "\n" + extra)
        got = self.answers.pop(0) if self.answers else {"actions": [{"action": "done", "text": "bitti"}]}
        if callable(got):
            yield from got()
            return
        raw = json.dumps(got, ensure_ascii=False)
        for i in range(0, len(raw), 17):
            yield raw[i:i + 17]

    def until(self, test, seconds=6.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if test():
                return True
            time.sleep(0.01)
        return False

    def idle(self):
        return self.until(lambda: self.s.jobs.empty() and not self.s.busy) and not time.sleep(0.03)


@trial("skydive", "sahte ekran ve model")
def _skydive(_tmp):
    from core import skydive
    d = Desk(["Kaydet", "Gönder"])
    d.s.open()
    # a finished part is done before the sentence is over, and not a second time after it
    d.s.ear.hear("Chrome'u aç")
    d.s.ear.hear("Chrome'u aç ve Kaydet'e")
    need(d.until(lambda: ("open_app", "Google Chrome") in d.hands.did), "cümle bitmeden başlamadı")
    d.s.ear.hear("Chrome'u aç ve Kaydet'e tıkla")
    d.s.ear.turn_over("Chrome'u aç ve Kaydet'e tıkla")
    d.idle()
    # the words are thought about together only when they need it
    need(d.hands.did[0] == ("open_app", "Google Chrome") and d.hands.did.count(("open_app", "Google Chrome")) == 1, f"iki kez açtı: {d.hands.did}")
    # new words while she works: the old chain is dropped
    gate = threading.Event()

    def slow():
        yield '{"actions":[{"action":"click","element":1},'
        gate.wait(3)
        yield '{"action":"click","element":2}]}'
    d.answers = [slow, {"actions": [{"action": "type", "text": "selam"}, {"action": "done", "text": "yazdım"}]}]
    n = len(d.hands.did)
    d.s.tell("formu doldur")
    need(d.until(lambda: len(d.hands.did) > n), "cevap bitmeden ilk hamleyi yapmadı")
    d.s.tell("yok, selam yaz")
    gate.set()
    d.idle()
    after = d.hands.did[n:]
    need(("click", "Kaydet") in after and ("click", "Gönder") not in after and ("type_text", "selam") in after, f"yeni sözle dönmedi: {after}")
    need("formu doldur" in d.asked[-1] and "SON SÖZÜ: yok, selam yaz" in d.asked[-1], "önceki sözü unuttu")
    d.s.close()
    # speed, wishes, Esc
    need("hızlı" in use("skydive", {"action": "speed", "value": "fast"}) and skydive._config()["speed"] == "fast", "hız kalmadı")
    use("skydive", {"action": "rule", "value": "hep D diskine kaydet"})
    need("D diskine" in use("skydive", {"action": "status"}), "kalıcı isteği unuttu")
    need("Kaldırdım" in use("skydive", {"action": "forget_rule", "value": "D diskine"}), "kalıcı istek kalkmadı")
    down, now, hits = [False], [10.0], []
    esc = skydive.EscTwice(lambda: hits.append(1), down=lambda: down[0], clock=lambda: now[0])
    for t in (10.0, 10.1, 10.4, 10.5):
        now[0], down[0] = t, not down[0]
        esc.look()
    need(hits == [1], "iki Esc durdurmadı")
    # opened and closed by the tool
    from core import screenact
    screen = Screen()
    with patch.object(screenact, "available", lambda: (True, "")), patch.object(skydive.Session, "_live", lambda _s: None):
        need("[STARTED]" in use("skydive", {"action": "start"}, screen) and skydive.on(), "araçla açılmadı")
        need("kapandı" in use("skydive", {"action": "stop"}) and not skydive.on(), "araçla kapanmadı")
    need([a[0] for n, a, _k in screen.other if n == "skydive_ui"][0] == "open", "paneli açılmadı")
    return True, "cümle bitmeden başladı, yeni sözle döndü, iki kez yapmadı; hız ve istek kaldı"


@trial("skydive_show", "sahte ekran ve model")
def _show(_tmp):
    """Asked how: the button is circled, and nothing is pressed even when the model tries to."""
    d = Desk(["Katman maskesi"], {"say": "Şuna basacaksın patron.", "actions": [{"action": "click", "element": 1},
                                                                                {"action": "point", "element": 1, "shape": "circle", "text": "Buraya bas"}]})
    d.s.open()
    d.s.tell("katman maskesini nasıl ekleyeceğimi göster, hangi düğme nerede")
    need(d.until(lambda: any(n == "mark" for n, _d in d.shown)), "işaretlemedi")
    d.idle()
    mark = next(x for n, x in d.shown if n == "mark")
    need(not d.hands.did, f"gösterirken bastı: {d.hands.did}")
    need(mark["shape"] == "circle" and mark["text"] == "Buraya bas" and abs(mark["rect"][0] - 0.1) < 0.01 and abs(mark["rect"][2] - 0.08) < 0.01, f"yanlış yer: {mark}")
    need(d.said == ["Şuna basacaksın patron."], f"söylemedi: {d.said}")
    d.s.close()
    return True, "düğmeyi doğru yerde daire içine aldı, söyledi, kendisi basmadı"


@trial("skydive_card", "sahte ekran ve model, ekransız pencere")
def _card(_tmp):
    """"Bunu özetle": an empty card at once, the answer into it, then copied, written into the program and shut by word."""
    from PyQt6.QtWidgets import QApplication

    from gui import ui_tour
    from gui.skydive import SkyDesk
    asked = []

    def writer(ask, _view, _jpeg, got, before, results=""):
        asked.append((ask, got, before, results))
        yield "## Özet\n- **248 m²**"
        yield " alan"
    d = Desk(["Notlar"], {"actions": [{"action": "scroll", "direction": "down"}, {"action": "card", "text": "sayfanın sonunu açıkla"}]},
             writer=writer, read_text=lambda _v: {"selected": "Toplam alan 248 m²", "text": "Toplam alan 248 m². Teslim 14 Mart."})
    d.s.open()
    d.s.tell("Friday bunu özetle")
    d.idle()
    cards = [x for n, x in d.shown if n == "card"]
    need(cards[0] == {"title": "Özet", "text": "", "busy": True}, f"boş kart hemen açılmadı: {cards[:1]}")
    need(cards[-1] == {"text": "## Özet\n- **248 m²** alan", "busy": False}, f"cevap karta yazılmadı: {cards[-1]}")
    need(not d.hands.did and not d.asked, "okurken bir şeye bastı")
    d.s.tell("daha kısa yaz")
    d.idle()
    need(asked[-1][0] == "daha kısa yaz" and asked[-1][2]["text"].endswith("alan"), "kartın devamı olduğunu anlamadı")
    d.s.tell("sayfanın altına in ve sonunu bana açıkla")
    d.idle()
    need(d.hands.did[-1][0] == "scroll" and asked[-1][0] == "sayfanın sonunu açıkla", f"önce işi, sonra kartı yapmadı: {d.hands.did} {asked[-1][0]}")
    d.s.tell("bunu buraya yaz")
    d.idle()
    need(d.hands.did[-1] == ("type_text", "Özet\n- 248 m² alan"), f"kartı programa yazmadı: {d.hands.did[-1]}")
    d.s.tell("kartı kopyala")
    d.s.tell("kartı kapat")
    need(d.s.card is None and [n for n, _x in d.shown if n in ("card_copy", "card_close")] == ["card_copy", "card_close"], "kopyalamadı ya da kapanmadı")
    d.s.close()
    app = QApplication.instance() or QApplication(["friday-deneme"])
    with ui_tour._Errors() as caught:
        desk = SkyDesk()
        desk.command("open", {"speed": "hızlı"})
        desk.command("card", cards[0])
        ui_tour.pump(0.15)
        c = desk.card
        need(c.isVisible() and not c.put.isEnabled() and not c.page.toPlainText(), "boş kart görünmedi")
        desk.command("card", cards[-1])
        need("248 m² alan" in c.page.toPlainText() and c.put.isEnabled(), "yazı kartta görünmedi")
        spot = c.geometry().center()
        desk.command("make_way", {"x": spot.x(), "y": spot.y()})
        need(not c.geometry().contains(spot), "kart tıklanacak yerin üstünden çekilmedi")
        c.copy.click()
        need(app.clipboard().text() == "Özet\n- 248 m² alan", f"pano: {app.clipboard().text()!r}")
        desk.command("close", {})
        need(c.isVisible() and c.put.isHidden(), "Skydive kapanınca okunan kart da gitti")
        c.shut.click()
        need(not c.isVisible(), "kart kapanmadı")
    need(not caught.items, "; ".join(caught.items)[:300])
    return True, "boş kart hemen açıldı, cevap içine yazıldı; kısalttı, programa yazdı, kopyaladı, kapandı"


@trial("skydive_draw", "sahte tuval ve model")
def _draw(_tmp):
    """Drawn with the pressed mouse inside the canvas, painted in, a made picture pasted, and one of FRIDAY's tools used on the way."""
    from pathlib import Path
    ways, made, ran = [], [], []
    shapes = [{"kind": "circle", "x": 140, "y": 115, "r": 12, "fill": True, "gap": 6}, {"kind": "curve", "points": [[110, 105], [400, 110], [170, 125]]}, {"kind": "bozuk"}]
    d = Desk(["Tuval"], {"actions": [{"action": "tool", "tool": "web_search", "args": {"query": "bayrak"}}]},
             {"actions": [{"action": "draw", "element": 1, "shapes": shapes}, {"action": "picture", "text": "kırmızı bir ev"}, {"action": "tool", "tool": "send_message", "args": {}},
                          {"action": "done"}]},
             run_tool=lambda n, a: ran.append((n, a)) or "Ay yıldız", make_picture=lambda what, source: made.append((what, source)) or (Path("ev.png"), ""), front_title=lambda: "Deneme",
             tools=[{"name": "web_search", "description": "Arar", "parameters": {"properties": {"query": {}}}}, {"name": "send_message", "description": "Yollar"}])
    told = []
    old = d.s.brain
    d.s.brain = lambda *a, tools="", **k: told.append(tools) or old(*a, **k)

    def stroke(points, stop=None):
        ways.append(points)
        d.hands.did.append(("stroke", len(points)))
        return True
    d.hands.stroke = stroke
    d.s.open()
    d.s.tell("bana bayraklı bir ev çiz ve boya")
    d.idle()
    d.s.close()
    need(ran == [("web_search", {"query": "bayrak"})], f"araçlar: {ran}")
    need("web_search(query): Arar" in told[0] and "send_message" not in told[0], f"araç listesi: {told[0]}")
    need(len(ways) >= 3 and all(100 <= x <= 180 and 100 <= y <= 130 for w in ways for x, y in w), "çizgiler tuvalin dışına taştı")
    need(max(map(len, ways)) > 15, "düz çizgi çizdi, eğri değil")
    need(made == [("kırmızı bir ev", None)] and ("press", "ctrl+v") in d.hands.did and any(n == "clipboard_picture" for n, _x in d.shown), "resim yapıştırılmadı")
    return True, "tuvalin içinde çizdi, içini boyadı, resmi yapıştırdı; arama aracını kullandı, mesaj aracına dokunmadı"


@trial("skydive_voice", "sahte ses oturumu")
def _voice(_tmp):
    """The real receiving loop: what is said while Skydive is open goes to Skydive as it is said, and the conversation neither answers nor acts."""
    from core import skydive
    from core.trials.deep import _session
    _main, live = _session()
    ns = types.SimpleNamespace

    def turn(heard="", spoken=b"", call=None, over=False):
        return ns(data=spoken, session_resumption_update=None, go_away=None, tool_call=ns(function_calls=[call]) if call else None,
                  server_content=ns(interrupted=False, output_transcription=None, input_transcription=ns(text=heard) if heard else None, turn_complete=over))
    order = ns(name="file_controller", args={"action": "delete", "path": "a.docx"}, id="1")
    stream = [[turn("sayfayı"), turn("aşağı kaydır"), turn(call=order), turn(spoken=b"11"), turn(over=True)], [turn("Skydive'ı kapat"), turn(spoken=b"33"), turn(over=True)],
              [turn("Teşekkürler"), turn(spoken=b"22"), turn(over=True)]]
    ran, heard, said = [], [], []
    d = Desk([], on_close=live._sky_closed)

    class Line:
        async def receive(self):
            if not stream:
                raise ConnectionResetError("bitti")
            for r in stream.pop(0):
                yield r
                await asyncio.sleep(0.05)

        async def send_tool_response(self, function_responses):
            ran.extend(function_responses)

    async def play(data):
        heard.append(data)

    async def go():
        live.session, live._awake, live.audio_in_queue = Line(), True, asyncio.Queue()
        try:
            await live._receive_audio()
        except ConnectionResetError:
            return
    with patch.object(skydive, "_now", d.s.open()), patch.object(live, "_say_queue", said), patch.object(live, "_loop", object()), patch.object(live, "_queue_playback_audio", play), patch.object(live, "_persist_turn", lambda *_a: None):
        live.session = object()
        need(live._quiet() and live._hold_for_later("[HATIRLATMA] su iç") and not said, "Skydive açıkken kendiliğinden konuşabilirdi")
        asyncio.run(go())
        need(len(said) == 1 and "sohbet yeniden açık" in said[0][1], f"kapanınca konuşmaya dönmedi: {said}")
    need([n for n, _w in d.hands.did] == ["scroll"], f"yaptığı: {d.hands.did}")
    need("NOT EXECUTED" in str(ran[0].response), "Skydive açıkken sohbet de araç çalıştırdı")
    need(heard == [b"22"], f"araya girdi: {heard}")
    need(d.s.closed.is_set(), "'Skydive'ı kapat' kapatmadı")
    return True, "söz Skydive'a gitti ve bir kez yapıldı; açıkken hiç konuşmadı; sesle kapandı ve sohbete döndü"


@trial("skydive_window", "ekransız pencere")
def _window(_tmp):
    from PyQt6.QtWidgets import QApplication

    from core import confirm
    from gui import ui_tour
    from gui.skydive import SkyDesk
    app = QApplication.instance() or QApplication(["friday-deneme"])
    typed, answers = [], []
    with ui_tour._Errors() as caught:
        desk = SkyDesk()
        p, l = desk.panel, desk.layer
        p.on_text = typed.append
        desk.command("open", {"speed": "dengeli"})
        ui_tour.pump(0.1)
        need(p.isVisible(), "panel açılmadı")
        for state in ("looking", "working", "paused", "showing", "listening"):
            desk.command("state", {"state": state, "text": "Kaydet'e tıklıyorum " * 9})
            ui_tour.pump(0.05)
        need(p.width() == 620, "uzun yazı paneli büyüttü")
        for i, shape in enumerate(("circle", "box", "arrow", "note")):
            desk.command("mark", {"monitor": (0, 0), "shape": shape, "rect": (0.2 * i, 0.4, 0.1, 0.05), "text": "Buraya bas"})
        desk.command("ring", {})
        ui_tour.pump(0.6)
        need(l.isVisible() and len(l.marks) == 4, "işaretler görünmüyor")
        p._typing()
        p.edit.setText("aşağı kaydır")
        p._sent()
        need(typed == ["aşağı kaydır"], "yazılan söz gitmedi")
        with patch.object(confirm, "waiting", lambda: ("t1", "Gönderilsin mi?", "Ahmet'e")), patch.object(confirm, "press", lambda yes, token: answers.append((yes, token))):
            p._beat()
            need(not p.ask.isHidden(), "soru panelde görünmüyor")
            p.yes.click()
        need(answers == [(True, "t1")], f"onay gitmedi: {answers}")
        desk.command("aside", {"look": True})
        need(desk.unseen or not p.isVisible(), "bakarken panel görüntüde kaldı")
        desk.command("back", {})
        need(p.isVisible(), "bakıştan sonra panel dönmedi")
        spot = p.geometry().center()
        desk.command("make_way", {"x": spot.x(), "y": spot.y()})
        need(not p.geometry().contains(spot), "tıklanacak yerin üstünden çekilmedi")
        desk.command("close", {})
        need(not p.isVisible() and not l.isVisible(), "kapanmadı")
    need(app and not caught.items, "; ".join(caught.items)[:300])
    host = Mock()
    confirm.bind(host.show, host.hide)
    try:
        seen = []
        t = threading.Thread(target=lambda: seen.append(confirm.ask_and_wait("screen_agent", "Gönder", "x", timeout=5)))
        t.start()
        end = time.monotonic() + 3
        while not confirm.waiting() and time.monotonic() < end:
            time.sleep(0.01)
        confirm.press(True, confirm.waiting()[0])
        t.join(5)
        need(seen == [True] and host.hide.called, "paneldeki 'Onayla' sayılmadı")
    finally:
        confirm.bind(None, None)
    return True, "panel, işaretler, yazma, onay ve kenara çekilme çalıştı"


@trial("skydive_exam", "sahte sayfa ve model")
def _exam(_tmp):
    """The judge is the page: a job the model only says it did does not count, and one that was done does."""
    import urllib.request

    from core import friday_chrome, screenact, skydive
    from core import skydive_exam as ex
    page = ex.Page()

    def post(**state):
        urllib.request.urlopen(urllib.request.Request(page.url + "state", json.dumps(state).encode(), method="POST"), timeout=5).read()
    need("Proje formu" in urllib.request.urlopen(page.url, timeout=5).read().decode("utf-8"), "sınav sayfası gelmedi")
    post(clicks=[])
    page.open = lambda: ""
    d = Desk(["Önizle", "Havuz"], {"actions": [{"action": "click", "element": 1}, {"action": "done"}]}, {"actions": [{"action": "done", "text": "işaretledim"}]})
    d.hands.each = lambda: post(clicks=["onizle"])

    def make(show, say):
        d.s._show, d.s._say = show, say
        return d.s.open()
    got = ex.run(make, page, tasks=[t for t in ex.TASKS if t.name in ("adıyla düğme", "kutu işaretleme")][::-1], limit=8)
    need([r.ok for r in got.rows] == [True, False] and got.text().startswith("Skydive sınavı: 1/2"), got.text())
    screen = Screen()
    with patch.object(screenact, "available", lambda: (True, "")), patch.object(friday_chrome, "chrome_exe", lambda: None):
        need("[STARTED]" in use("skydive", {"action": "exam"}, screen), "sınav sesle başlamadı")
        need(d.until(lambda: screen.shown), "sonuç gösterilmedi")
    need("Chrome bulunamadı" in screen.shown[0][1] and not skydive.on(), f"neden olmadığını söylemedi: {screen.shown}")
    return True, "yapılanı saydı, yalnız 'yaptım' denileni saymadı; Chrome yoksa söyledi"
