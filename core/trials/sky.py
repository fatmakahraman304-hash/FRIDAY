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
                                 look=self.look, settle=lambda _stop=None: self.look()[0],
                                 open_app=lambda n: self.hands.did.append(("open_app", n)) or "açıldı", **{"front": lambda: "deneme.exe", "open_page": lambda url: self.hands.did.append(("page", url)) or True, "speed": "fast",
                                    "rules": [], "recipes": None, "asks": False, "brain": self.brain, **parts})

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


@trial("skydive_hearing", "sahte ses ve model")
def _hearing(_tmp):
    """His voice beside the words, one order said in many ways, a breath in the middle of a sentence, small talk without the screen."""
    from core import skydive, skydive_hear
    for text, keys in (("bi kaydeder misin", "ctrl+s"), ("geri alıversene", "ctrl+z"), ("yeni sekme açar mısın", "ctrl+t")):
        need(skydive.quick(text) == [{"action": "press", "keys": keys}], f"'{text}' anlaşılmadı")
    need(skydive.quick("krom'u açar mısın") == [{"action": "open_app", "text": "Google Chrome"}], "krom Chrome olarak anlaşılmadı")
    need(not skydive.quick("kaydetme") and not skydive.quick("kaydetmez misin"), "'kaydetme' kaydet sanıldı")
    heard = []

    def brain(words, *_a, **more):
        heard.append((words, more.get("sound")))
        yield json.dumps({"heard": "şunu keser misin", "actions": [{"action": "click", "element": 1}, {"action": "done"}]} if len(heard) == 1 else {"actions": [{"action": "done"}]})
    d = Desk(["Kes"], brain=brain, hears=True, talker=lambda ask, _s: iter(("İyiyim ", "patron.")) if ask.endswith("Kullanıcı: nasılsın\nFRIDAY:") else iter(()))
    d.s.sound = lambda _now: skydive_hear.wav(b"\0\0" * 1600)
    d.s.open()
    d.s.ear.hear("şunu")
    d.s.ear.turn_over("şunu")
    need(d.idle() and not heard, "yarım cümleyi bütün sandı")
    d.s.ear.hear("geçer misin")
    d.s.ear.turn_over("geçer misin")
    need(d.until(lambda: ("click", "Kes") in d.hands.did), "işi yapmadı")
    d.idle()
    need(len(heard) >= 1 and "şunu geçer misin" in heard[0][0] and heard[0][1][:4] == b"RIFF", "kullanıcının sesi modele gitmedi")
    need(("heard", {"text": "şunu keser misin"}) in d.shown, "duyduğu doğru cümle panele yazılmadı")
    n = len(heard)
    d.s.tell("nasılsın")
    d.idle()
    need(len(heard) == n and any(name == "bubble" and x["text"] == "İyiyim patron." for name, x in d.shown), "sohbet için ekrana baktı ya da cevap yazmadı")
    d.s.close()
    return True, "sesi modelle birlikte dinledi, yanlış yazılanı düzeltti, yarım cümleyi bekledi, sohbete ekrana bakmadan cevap yazdı"


@trial("skydive_swift", "sahte modeller")
def _swift(_tmp):
    """A plain order is done by the quick model before the slow answer comes; a wrong quick answer and a dangerous order do nothing."""
    from core import local_brain, skydive_swift
    need(local_brain.URL.startswith("http://127.0.0.1:"), "yerel model yalnız bu bilgisayarda dinlemiyor")
    pick, asked = [2], []

    def slow(*_a, **_k):
        time.sleep(1.2)
        yield json.dumps({"actions": [{"action": "done"}]})
    d = Desk(["Ayarlar", "Yardım", "Gönder"], brain=slow, quick_ones=lambda: [lambda still, new: asked.append(new) or json.dumps({"actions": [{"action": "click", "element": pick[0]}, {"action": "done"}]})])
    d.s.open()
    began = time.monotonic()
    d.s.tell("yardım bölümüne giriver")
    need(d.idle() and d.hands.did == [("click", "Yardım")], f"hızlı model işi yapmadı: {d.hands.did}")
    took = time.monotonic() - began
    need(took < 1.1, f"yavaş cevabı bekledi: {took:.1f} sn")
    pick[0] = 1
    d.s.tell("yardım kısmını açıver")
    d.idle()
    need(len(d.hands.did) == 1 and len(asked) == 2, "yanlış düğmeyi seçen cevaba inandı")
    d.s.tell("mesajı gönder")
    d.idle()
    need(len(asked) == 2, "göndermeyi kısa yoldan sordu")
    d.s.close()
    need(skydive_swift.sure('{"actions":[{"action":"open_app","text":"x"}]}', "yardımı aç", d.look()[0]) == [], "söylenmeyen programa inandı")
    return True, f"basit iş {took:.1f} saniyede, yavaş cevap beklenmeden yapıldı; yanlış cevap ve gönderme emri geri çevrildi"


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


@trial("skydive_text", "sahte ekran ve model, ekransız pencere")
def _text(_tmp):
    """Her words on the screen, growing while they are written; comments on what he does; captions; the answer that is there early."""
    from PyQt6.QtWidgets import QApplication

    from core import gemini, skydive, skydive_text
    from gui import ui_tour
    from gui.skydive import SkyDesk, SkySettings
    d = Desk(["Oyun"], {"say": "Güzel başladın, devam et!", "actions": [{"action": "sketch", "shapes": [{"kind": "circle", "x": 300, "y": 300, "r": 40}]}, {"action": "done"}]},
             {"say": "Bu yakındı 😅", "actions": [{"action": "done"}]}, {"actions": [{"action": "click", "element": 1}, {"action": "done"}]})
    d.s.follow_s, d.s.translate = 0.1, lambda _ask: iter(["Hello"])
    d.s.open()

    def bubbles():
        return [x for n, x in d.shown if n == "bubble"]
    try:
        d.s.tell("ben oynarken yorum yap")
        need(d.until(lambda: any(b["text"] == "Güzel başladın, devam et!" and not b["busy"] for b in bubbles())), f"balon yazmadı: {bubbles()[:2]}")
        need(bubbles()[0]["busy"] and len(bubbles()) > 1, "yazılırken görünmedi")
        need(d.until(lambda: any(n == "sketch" for n, _x in d.shown)), "ekranın üstüne çizmedi")
        d.hands.did.append(("oyun", "sahne"))
        need(d.until(lambda: any("yakındı" in b["text"] for b in bubbles())), "ekran değişince yeniden yazmadı")
        d.s.tell("dur")
        d.idle()
        with patch.object(skydive, "_save", lambda **_v: None):
            d.s.tell("balonları sarı yap")
        need(d.s.look["background"] == skydive_text.COLOURS["sari"], f"renk değişmedi: {d.s.look}")
        d.s.tell("ekrana Merhaba patron yaz")
        need(bubbles()[-1]["text"] == "Merhaba patron" and bubbles()[-1]["stay"], "istenen yazıyı ekrana yazmadı")
        d.s.tell("söylediklerimi İngilizce altyazı yap")
        d.s.tell("Merhaba")
        need(d.until(lambda: bubbles()[-1]["text"] == "Hello"), "altyazı yazmadı")
        d.s.tell("altyazıyı kapat")
        d.idle()
        d.s.ahead_too = True
        d.s.ear.hear("şu düğmeye bir basar mısın")
        need(d.until(lambda: ("click", "Oyun") in d.hands.did) and d.s.meter.ahead == 1, "cevap cümle biterken hazır değildi")
        d.idle()
    finally:
        d.s.close()

    def slow(_cl, model, *_a):
        time.sleep(0.5 if model == "a" else 0)
        yield model
    with patch.object(gemini, "_pieces", slow):
        need(list(gemini._raced(None, ["a", "b"], [], None, 2.0, 0.05)) == ["b"], "susan modelin yerine öbürü konuşmadı")
    app = QApplication.instance() or QApplication(["friday-deneme"])
    with ui_tour._Errors() as caught:
        desk = SkyDesk()
        desk.command("open", {"speed": "hızlı"})
        desk.command("look", d.s.look)
        for b in bubbles()[-3:]:
            desk.command("bubble", b)
        ui_tour.pump(0.4)
        need(desk.layer.isVisible() and desk.layer.bubbles, "balon pencerede görünmedi")
        desk.panel.grow(False)
        need(desk.panel.width() < 320 and desk.panel.halt.isVisible(), "panel küçülmedi")
        desk.command("answer", {"text": "Hangi dosya?"})
        need(desk.panel.width() == 620, "soru gelince panel büyümedi")
        desk.command("close", {})
        box, got = SkySettings(skydive.settings()), []
        box.on_apply = got.append
        box.picks["speed", "fast"].click()
        box.save.click()
        need(got and got[0]["speed"] == "fast", "ayar penceresi kaydetmedi")
    need(app and not caught.items, "; ".join(caught.items)[:300])
    return True, "balon yazılırken göründü, oyuna eşlik etti, altyazı çevirdi, rengi değişti; cevap cümle biterken hazırdı"


@trial("skydive_play", "sahte oyun ve saat")
def _play(_tmp):
    """A ball that crosses the field in half a second is caught by the reflexes; a guarded game is left alone; movement goes to the model as film."""
    import numpy as np

    from core import reflex, screen_stream

    class Ball:
        t, x, y, vx, vy, px, put, down = 0.0, 200.0, 60.0, 500.0, 640.0, 240.0, None, frozenset()
        caught = missed = 0

        def draw(self):
            p = np.full((360, 480, 3), 20, np.uint8)
            p[int(self.y):int(self.y) + 12, max(0, int(self.x)):int(self.x) + 12] = 240
            return p

        def go(self, dt):
            while dt > 1e-9:
                step = min(0.004, dt)
                dt, self.t, self.x, self.y = dt - step, self.t + step, self.x + self.vx * step, self.y + self.vy * step
                if self.x < 0 and self.vx < 0 or self.x > 468 and self.vx > 0:
                    self.vx = -self.vx
                if self.y < 0 and self.vy < 0:
                    self.vy = -self.vy
                if self.y > 318 and self.vy > 0:
                    self.vy, hit = -self.vy, abs(self.x + 6 - self.px) < 43
                    self.caught, self.missed = self.caught + hit, self.missed + (not hit)

        def __call__(self):
            p = self.draw()
            self.go(0.018)
            return p

        def move(self, x, y):
            self.put, self.px = (int(x), int(y)), x

        def where(self):
            return self.put or (0, 0)

        def release(self):
            return None
    g = Ball()
    plan = reflex.Plan.from_model({"region": [0, 0, 480, 360], "seconds": 15, "objects": [{"name": "top", "x": 206, "y": 66}], "rules": [{"do": "mouse", "object": "top", "axis": "x", "meet": 325}]},
                                  g.draw(), {"left": 0, "top": 0, "k": 1.0})
    player = reflex.Player(plan, eyes=g, hands=g, clock=lambda: g.t, sleep=g.go)
    player.play()
    need(g.caught >= 8 and g.missed <= 1, f"{g.caught} top yakaladı, {g.missed} kaçırdı")
    need(reflex.GUARDED.match("cs2.exe") and not reflex.GUARDED.match("chrome.exe"), "hile korumalı oyunu tanımadı")
    try:
        reflex.key("alt")
        refused = False
    except ValueError:
        refused = True
    need(refused, "oyunda Alt tuşuna basmaya razı oldu")
    stream = screen_stream.ScreenStream(grab=lambda: np.zeros((90, 160), np.int16))
    now = time.monotonic()
    stream.film.extend((now - 1.6 + i * 0.16, np.zeros((4, 4, 3), np.uint8)) for i in range(10))
    film = stream.recent(4, 1.8)
    need(len(film) == 4 and film[0][0] > film[-1][0], f"film kareleri: {len(film)}")
    return True, f"hızlı topu {g.caught} kez yakaladı, {g.missed} kez kaçırdı; hile korumalı oyuna girmedi; hareket film olarak gitti"


@trial("skydive_level", "sahte oyun ve saat")
def _level(tmp):
    """Two figures walk and leap at the same time, a view is turned onto its target, many keys go down together, the best plan is kept."""
    import numpy as np

    from core import reflex, skydive_play

    class Level:
        t, put, view, hits = 0.0, None, 150.0, 0

        def __init__(self):
            self.down, self.at = set(), {"a": [40.0, 200.0, 0.0], "b": [80.0, 200.0, 0.0]}

        def draw(self):
            p = np.full((260, 480, 3), 20, np.uint8)
            p[216:] = 90
            for n, c in (("a", (240, 40, 40)), ("b", (40, 140, 250))):
                x, y, _v = self.at[n]
                p[max(0, int(y)):int(y) + 16, int(x):int(x) + 14] = c
            return p

        def go(self, dt):
            while dt > 1e-9:
                step = min(0.004, dt)
                dt, self.t = dt - step, self.t + step
                for n, (left, right, up) in (("a", ("a", "d", "w")), ("b", ("left", "right", "up"))):
                    p = self.at[n]
                    p[0] += 160 * step * ((right in self.down) - (left in self.down))
                    if up in self.down and p[1] >= 200:
                        p[2] = -400.0
                    p[1], p[2] = min(200.0, p[1] + p[2] * step), p[2] + 1200 * step

        def __call__(self):
            p = self.draw()
            self.go(0.02)
            return p[:, :, ::-1]

        press, lift, release = (lambda s, k: s.down.add(k)), (lambda s, k: s.down.discard(k)), (lambda s: s.down.clear())
        where = staticmethod(lambda: (0, 0))
    g = Level()
    way = [{"x": 200, "y": 208}, {"x": 290, "y": 208, "jump": True}]
    plan = reflex.Plan.from_model({"region": [0, 0, 480, 260], "objects": [{"name": "a", "x": 47, "y": 208}, {"name": "b", "x": 87, "y": 208}], "rules": [
        {"do": "path", "player": "a", "keys": ["a", "d", "w"], "path": way}, {"do": "path", "player": "b", "keys": ["left", "right", "up"], "path": [{"x": p["x"] + 60, **{k: v for k, v in p.items() if k != "x"}} for p in way]}]},
        g.draw(), {"left": 0, "top": 0, "k": 1.0})
    player = reflex.Player(plan, eyes=g, hands=g, clock=lambda: g.t, sleep=g.go)
    need(player.play() == "yol bitti" and not g.down, player.report)
    sight, off, shot = reflex.Sight(), 180.0, 0.0
    for i in range(200):
        shot += 0.02
        off -= sight.turn((off, 0.0), shot)[0] * 0.5
    need(abs(off) < 6, f"görüş hedeften {off:.0f} nokta uzakta kaldı")
    need(len(reflex.keys_of(["all"])) == len(reflex.KEYS) and reflex.keys_of("w+d") == ["w", "d"], "birden basılacak tuşlar")
    f = tmp / "oyun.json"
    skydive_play.keep("Deneme Oyunu", {"rules": [1]}, {"w": 1, "h": 1}, 20, True, f)
    need("yolu bitirdi" in skydive_play.kept("deneme oyunu 2", f), "iyi plan saklanmadı")
    return True, "iki karakter yolunu birlikte bitirdi; görüş hedefe döndü; tuşlara birden bastı; iyi planı sakladı"


@trial("skydive_drawing", "sahte program")
def _drawing(_tmp):
    """Names of design programs, one that is not there, lines for the command line, what is refused, and the way she writes."""
    from core import skydive, skydive_programs as programs
    need(skydive.quick("autocad aç") == [{"action": "open_app", "text": "AutoCAD"}], "“autocad aç” anlaşılmadı")
    said = programs.missing("AutoCAD", lambda: {"autocad": False, "blender": True})
    need("kurulu değil" in said and "Blender" in said, said)
    need("ÇİZİM KOMUTLA" in programs.how("acad.exe", "") and "blender_studio" in programs.how("", "blender de bir ev yap"), "program bilgisi")
    need(programs.script(["LINE", "0,0", ""]) == ["LINE", "0,0", ""], "komut satırları")
    try:
        programs.script(["SHELL"])
        refused = False
    except ValueError:
        refused = True
    need(refused, "çizim dışına çıkan komutu yazdı")
    need(set(skydive.HUMOUR) == {"funny", "serious"}, "üslup")
    return True, "program adları, kurulu olmayan, komutla çizim ve şakacı/ciddi üslup"


@trial("skydive_card_picture", "sahte arama")
def _card_picture(_tmp):
    """The picture for a card: a real one in parts first, else a photo and then a drawing that says it is one."""
    import io
    import os

    from PIL import Image

    from core import skydive_card, skydive_picture
    buf = io.BytesIO()
    Image.new("RGB", (80, 60), "white").save(buf, "JPEG")
    need(skydive_card.picture_of("[[resim: V8 engine | parçalı]]\nMetin") == ("V8 engine", True, "Metin"), "resim satırı")
    rows = [{"thumb": "t", "full": "f", "title": "Motor", "page": "https://ornek.org/1"}]

    def run(choose):
        out = list(skydive_picture.pictures("V8 engine", True, find=lambda _q: rows, get=lambda _u: buf.getvalue(), choose=choose, make=lambda _p: ("cizim.png", "")))
        for g in out:
            if not g["drawn"]:
                os.unlink(g["path"])
        return out
    need([g["drawn"] for g in run(lambda _j, _a: 1)] == [False], "parçalı gerçek resim")
    got = run(lambda _j, a: 1 if "fotoğraf" in a else 0)
    need([g["drawn"] for g in got] == [False, True] and got[1]["under"] == skydive_picture.DRAWN, "önce fotoğraf, sonra çizim")
    return True, "parçalı resim bulundu; bulunamayınca önce fotoğraf, sonra çizim olduğu yazılı çizim geldi"


@trial("skydive_chess", "sahte tahta")
def _chess(tmp):
    """The rules, a board found in a picture and read, the other side's move, a page against people, and going on when the quota is gone."""
    import cv2
    import numpy as np

    from core import chess_brain, chess_play, gemini, skydive, skydive_play
    board = chess_brain.Board()
    need(sum(len(board.after(m).legal()) for m in board.legal()) == 400, "satranç kuralları")
    m = chess_brain.best(chess_brain.Board.fen("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1"), 1.0)
    need((chess_brain.name(m[0]), chess_brain.name(m[1])) == ("a1", "a8"), "bir hamlede matı görmedi")
    board = board.after((52, 36, ""))
    p = np.full((560, 700, 3), 25, np.uint8)
    for n in range(64):
        x, y = 90 + n % 8 * 60, 30 + n // 8 * 60
        p[y:y + 60, x:x + 60] = (181, 217, 240) if (n % 8 + n // 8) % 2 == 0 else (99, 136, 181)
        if board.at[n] != ".":
            cv2.circle(p, (x + 30, y + 30), 18, (250, 250, 250) if board.at[n].isupper() else (30, 30, 30), -1)
            cv2.circle(p, (x + 30, y + 30), 18, (15, 15, 15), 2)
    seen = chess_play.find(p)
    need(seen is not None and abs(seen.left - 90) < 2 and abs(seen.cell - 60) < 0.5, "tahtayı bulamadı")
    start = chess_play.beginning(chess_play.squares(p, seen))
    need(start is not None and not start[1] and start[2].at == board.at, "tahtayı okuyamadı")
    need(chess_play.against_people("lichess.org", "Rated Blitz") and not chess_play.against_people("lichess.org", "Stockfish level 3"), "insana karşı oyunu ayırmadı")
    need(chess_play.wanted(skydive.plain("Satranç oyna")), "“satranç oyna” anlaşılmadı")
    asked = []

    def stream(parts, **_k):
        asked.append(len(parts))
        return iter(()) if any(not isinstance(x, str) for x in parts) else iter(["tamam"])
    with patch.object(gemini, "stream", stream):
        need("".join(skydive._with_words(["soru", object()], gemini.FAST, 1000)) == "tamam" and asked == [2, 2], "kota bitince yazıyla sürmedi")
    f, m = tmp / "o.json", {"w": 320, "h": 200, "left": 0, "top": 0, "k": 1.0}
    pic = np.full((200, 320, 3), 20, np.uint8)
    pic[60:72, 100:112] = 240
    from core import reflex
    d = {"region": [0, 0, 320, 200], "objects": [{"name": "top", "x": 106, "y": 66}], "rules": [{"do": "mouse", "object": "top"}]}
    skydive_play.keep("Bilinen Oyun", skydive_play.with_colours(d, reflex.Plan.from_model(d, pic, m), m, pic), m, 20, False, f)
    need(skydive_play.again("Bilinen Oyun", pic, m, f) is not None, "bildiği oyunu tanımadı")
    need(skydive_play.again("Bilinen Oyun", 255 - pic, m, f) is None, "başka ekranı bildiği oyun sandı")
    return True, "satrancı okudu ve oynadı; bildiği oyunu modelsiz açtı; kota bitince yazıyla sürdü"


@trial("live_design", "ekransız pencere")
def _live_design(_tmp):
    """A plan sheet drawn line by line to its last dimension."""
    from PyQt6.QtWidgets import QApplication

    from core import arch_office, live_plan
    from gui.live_plan import LivePlan
    from plugins import architect
    sheet = arch_office.drawing_set(dict(architect.SAMPLE))[0]
    plan = live_plan.steps(sheet)
    need([w for w, _r in plan["steps"]][-1] == "Ölçüler", "çizim sırası")
    app = QApplication.instance() or QApplication(["friday-deneme"])
    w, told = LivePlan(2.0), []
    w.on_done = lambda: told.append(1)
    w.play([plan])
    w.timer.stop()
    for _ in range(200):
        w._tick()
    need(told and w.sheet.done == len(w.sheet.flat), "pafta tamamlanmadı")
    w.close()
    app.processEvents()
    return True, f"{len(w.sheet.flat)} çizgi sırayla çizildi, sonunda pafta tamam"


@trial("skydive_guard", "sahte ekran, model ve onay")
def _guard(_tmp):
    """Asked once before a deletion; nothing secret in what a model gets; and the way back from what was done."""
    import dataclasses
    import io

    from PIL import Image

    from core import confirm, screen_agent, screen_secrets, screenview, skydive
    asked = []
    for yes in (False, True):
        d = Desk(["Sil"], {"actions": [{"action": "click", "element": 1}, {"action": "done"}]}, asks=True)
        confirm.bind(lambda title, _detail, token, yes=yes: (asked.append(title), threading.Timer(0.03, confirm.press, (yes, token)).start()), lambda: None)
        try:
            d.s.open()
            d.s.tell("şu dosyayı siler misin")
            d.idle()
        finally:
            confirm.bind(None, None)
            d.s.close()
        need(d.hands.did == ([("click", "Sil")] if yes else []), f"onay {'verildi' if yes else 'verilmedi'}, yaptığı: {d.hands.did}")
    need(asked == ["Sil?", "Sil?"], f"sorduğu: {asked}")
    v = Desk(["Kart 4111 1111 1111 1111", "Doğrulama kodunuz 483920", "Kaydet"]).look()[0]
    with patch.object(screenview, "capture", lambda *_a: (Image.new("RGB", (1000, 800), "white"), {"left": 0, "top": 0, "width": 1000, "height": 800}, 1.0)):
        got, jpeg, _m = screen_agent.default_look(view=v)
    need("4111" not in skydive._list(got) and "483920" not in skydive._list(got) and "Kaydet" in skydive._list(got), "gizli bilgi listede kaldı")
    need(max(Image.open(io.BytesIO(jpeg)).getpixel((140, 115))) < 60, "gizli bilgi görüntüde karartılmadı")
    need(screen_secrets.refuses("4111 1111 1111 1111") and not screen_secrets.refuses("Toplam 248"), "kart numarasını tanımadı")
    box = {"on": "off"}
    d = Desk(["Havuz"], {"actions": [{"action": "check", "element": 1}, {"action": "done"}]})

    def look():
        now = Desk.look(d)
        now[0].elements = [dataclasses.replace(e, role="checkbox", value=box["on"]) for e in now[0].elements]
        return now
    d.s.pilot.look, d.hands.each = look, lambda: box.update(on="off" if box["on"] == "on" else "on")
    d.s.open()
    d.s.tell("havuz da olsun bence")
    d.idle()
    need(box["on"] == "on", "kutuyu işaretlemedi")
    d.s.tell("yaptığını geri al")
    d.idle()
    d.s.close()
    need(box["on"] == "off", "geri almadı")
    return True, "silmeden önce bir kez sordu, hayırda yapmadı; kart ve kod modele gitmedi; yaptığını geri aldı"


@trial("skydive_live", "sahte ekran, model, hat ve pencere listesi")
def _live(tmp):
    """What it sees by itself, waiting without a model, a line that breaks, lines read off a picture, and the numbers."""
    from pathlib import Path

    import numpy as np
    from PIL import Image

    from core import pdf_ocr, screen_agent, screen_stream, screen_watch, screenview, skydive, skydive_meter
    now, rows = [0.0], [("chrome.exe", "Sayfa")]
    w = screen_watch.Watch(windows=lambda: rows, clock=lambda: now[0])
    w.look()
    now[0], rows[:] = 1.0, [("winword.exe", "Belge1")]
    w.look()
    need(w.since(0) == ["Belge1 (winword.exe) açıldı", "Sayfa (chrome.exe) kapandı"], f"pencereler: {w.since(0)}")
    turn = [0]

    def grab():
        turn[0] += 1
        a = np.zeros((90, 160), np.int16)
        a[70:80, 100 + 10 * (turn[0] % 3):110 + 10 * (turn[0] % 3)] = 200
        return a
    stream = screen_stream.ScreenStream(grab=grab, fps=30).start()
    time.sleep(0.8)
    moving, cost = stream.motion(), stream.stats()
    stream.stop()
    need(moving["kind"] == "spot" and cost["fps"] > 3, f"hareketi görmedi: {moving} {cost}")
    up, file = [True], Path(tmp) / "yarim.json"

    def dead():
        up[0] = False
        yield from ()
    d = Desk(["İndiriliyor %40"], {"actions": [{"action": "wait_until", "until": "text", "text": "Dosyayı aç"}]}, dead, {"actions": [{"action": "click", "element": 1}, {"action": "done"}]},
             online=lambda: up[0], keep=True)
    with patch.object(skydive_meter, "_path", lambda: file):
        d.s.open()
        d.s.tell("indirme bitince dosyayı açıver")
        need(d.until(lambda: any("%40" in str(x.get("text")) for _n, x in d.shown)), "yüklemenin yüzdesini göstermedi")
        time.sleep(0.4)
        need(len(d.asked) == 1, f"beklerken modele {len(d.asked)} kez sordu")
        d.labels[:] = ["Dosyayı aç"]
        need(d.until(lambda: any("Bağlantı yok" in str(x.get("text")) for _n, x in d.shown)), "bağlantının koptuğunu anlamadı")
        need(skydive_meter.half_done()["words"] == ["indirme bitince dosyayı açıver"], "işi saklamadı")
        up[0] = True
        need(d.until(lambda: ("click", "Dosyayı aç") in d.hands.did), "bağlantı gelince sürdürmedi")
        d.idle()
        d.s.close()
        need(not file.exists(), "biten iş diskte kaldı")
    need("kez soruldu" in d.s.meter.text() and d.s.meter.saved, "ölçüm yok")
    v = screenview.View(source="uia", degraded=True, app="oyun", title="Oyun", bounds=(0, 0, 400, 200))
    with patch.object(pdf_ocr, "available", lambda: True), patch.object(pdf_ocr, "places", lambda _im: [("Başla", (40, 100, 80, 40))]), \
            patch.object(screenview, "capture", lambda *_a: (Image.new("RGB", (400, 200), "white"), {"left": 0, "top": 0, "width": 400, "height": 200}, 1.0)):
        got = screen_agent.default_look(view=v)[0]
    need([(e.name, e.center) for e in got.elements] == [("Başla", (80, 120))], "resimden okunan yazı listeye girmedi")
    with patch.object(skydive, "_save", lambda **k: need(k == {"fps": 12}, str(k))):
        need("12 kare" in use("skydive", {"action": "eyes", "value": "12"}), "kare hızı ayarlanmadı")
    kept: dict = {}
    from core import brains
    with patch.object(skydive, "_save", kept.update), patch.object(brains, "connected", lambda _s: True):
        need("yalnız ödemeyi" in use("skydive", {"action": "approval", "value": "off"}) and "dışarı çıkmaz" in use("skydive", {"action": "brain", "value": "local"}), "ayarlar kalmadı")
        need(kept == {"asks": False, "brain": "local"}, str(kept))
    with patch.object(brains, "connected", lambda _s: False):
        need("Ollama modeli seçili değil" in use("skydive", {"action": "brain", "value": "local"}), "bağlı olmayan yerel modele geçti")
    need("Skydive kapalı" in use("skydive", {"action": "undo"}), "kapalıyken geri aldığını söyledi")
    return True, "pencereleri, hareketi ve yüzdeyi gördü; beklerken modele sormadı; kopan hatta işi sakladı ve sürdürdü"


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
