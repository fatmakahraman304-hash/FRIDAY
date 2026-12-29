"""Trials of the design programs, messages, Skydive, video, web and coding: what each learned in the last round, through the tool itself."""
from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path

from core.trials import need
from core.trials._kit import Mock, Screen, approve, patch, use
from core.trials.deep import _coder, _until, trial


class _Row:
    """A list as COM shows it."""

    def __init__(self, items):
        self.items, self.Count = items, len(items)

    def Item(self, i):                                                # noqa: N802 - AutoCAD's own name
        return self.items[i]


@trial("autocad_measure", "sahte AutoCAD")
def _acad(tmp):
    from core import com_apps
    from plugins import autocad_live as al

    class E:
        def __init__(self, kind, layer, **a):
            self.ObjectName, self.Layer = kind, layer
            self.__dict__.update(a)

    class Doc:
        Name, PickfirstSelectionSet = "villa.dwg", _Row([])
        ModelSpace = _Row([E("AcDbPolyline", "ODA", Closed=True, Area=200000.0, Length=1800.0), E("AcDbPolyline", "ODA", Closed=True, Area=120000.0, Length=1400.0),
                           E("AcDbHatch", "TARAMA", Area=999999.0), E("AcDbLine", "DUVAR", Length=1250.0), E("AcDbArc", "KAPI", ArcLength=140.0),
                           E("AcDbBlockReference", "KAPI", EffectiveName="KAPI90", Name="*U12"), E("AcDbBlockReference", "KAPI", EffectiveName="KAPI90", Name="KAPI90"),
                           E("AcDbPolyline", "BOZUK", Closed=True)])
        plotted, sizes, unit = [], [], 5

        def __init__(self):
            self.Layers, self.Blocks, me = Mock(Count=12), Mock(Count=30), self
            self.ActiveLayout = Mock(GetCanonicalMediaNames=lambda: ("ISO_A3_(297.00_x_420.00_MM)", "ISO_full_bleed_A3_(420.00_x_297.00_MM)", "ISO_A4_(210.00_x_297.00_MM)"),
                                     SetCustomScale=lambda a, b: me.sizes.append((a, b)), RefreshPlotDeviceInfo=lambda: None)
            self.Plot = Mock(PlotToFile=lambda p: me.plotted.append(p) or bool(Path(p).write_bytes(b"%PDF")))
            self.did = []

        def GetVariable(self, _n):                                    # noqa: N802
            return self.unit

        def SetVariable(self, *a):                                    # noqa: N802
            self.did.append(a)

        def PurgeAll(self):                                           # noqa: N802
            self.Layers.Count, self.Blocks.Count = 9, 21

        AuditInfo = StartUndoMark = EndUndoMark = Regen = lambda self, *_a: None
    doc = Doc()
    app = Mock(ActiveDocument=doc)
    with patch.object(com_apps, "with_app", lambda _p, go, **_k: go(app)):
        said = use("autocad_live", {"action": "measure"})
        need("ODA 2 tane, 32 m²" in said and "DUVAR 12,5 m" in said and "KAPI90 2 adet" in said and "TARAMA" not in said, f"çizimi yanlış ölçtü: {said}")
        need("bütün çizim" in said and "DUVAR" not in use("autocad_live", {"action": "measure", "layer": "oda"}), "katmana göre ölçmedi")
        doc.PickfirstSelectionSet = _Row(doc.ModelSpace.items[:1])
        need("seçili" in (one := use("autocad_live", {"action": "measure"})) and "20 m²" in one, f"seçileni ölçmedi: {one}")
        doc.unit = 0
        need("birimini söyle" in (raw := use("autocad_live", {"action": "measure"})), f"bilinmeyen birimi söylemedi: {raw}")
        doc.unit = 5
        said = use("autocad_live", {"action": "clean"})
        need("3 kullanılmayan katman, 9 kullanılmayan blok" in said and "dokunulmadı" in said, f"temizleme: {said}")
        said = use("autocad_live", {"action": "pdf", "paper": "A3", "scale": "1/100", "path": str(Path(tmp) / "pafta")})
        need(doc.plotted[0].endswith("pafta.pdf") and "1/100" in said and doc.sizes == [(0.1, 1)], f"ölçek yanlış: {doc.sizes} {said}")
        need("full_bleed_A3" in doc.ActiveLayout.CanonicalMediaName and ("BACKGROUNDPLOT", 0) in doc.did, "kâğıt ya da bekleme ayarı yanlış")
        need("A3" in use("autocad_live", {"action": "pdf", "paper": "defter"}), "olmayan kâğıda bastı")
    return True, "alanı, duvar boyunu ve kapıları saydı, seçileni ayrı ölçtü, çizimi temizledi, 1/100 PDF bastı"


_PS = r"""
var LayerSet = 'LayerSet', log = [];
function L(n, v, o, kids) { return {name: n, visible: v !== false, opacity: o || 100, typename: kids ? 'LayerSet' : 'ArtLayer', layers: kids}; }
var trees = L('Ağaçlar', false, 100, [L('Çam 1'), L('Çam 2')]); trees.layers.forEach(function (x) { x.parent = trees; });
var doc = {layers: [L('Gökyüzü', true, 80), trees, L('IŞIK'), L('Arka plan')], typename: 'Document', name: 'villa.psd', path: {fsName: '/is'}, width: {as: function () { return 4000; }}, height: {as: function () { return 3000; }}};
doc.layers.forEach(function (x) { x.parent = doc; });
doc.duplicate = function () { var c = {mode: 1, width: doc.width, height: doc.height, resizeImage: function (a, b) { log.push('boy ' + a.v + 'x' + b.v); }, saveAs: function (f, o, copy) { log.push('yaz ' + f.fsName + ' ' + copy); }, close: function () { log.push('kapat'); }}; return c; };
var app = {documents: [doc], activeDocument: doc, preferences: {}}, Units = {}, DocumentMode = {RGB: 1}, ChangeMode = {}, BitsPerChannelType = {}, ResampleMethod = {}, SaveOptions = {}, Folder = {desktop: {fsName: '/masa'}};
function UnitValue(v) { return {v: v}; } function JPEGSaveOptions() {} function File(p) { this.fsName = p; this.exists = p == '/is/villa-1920.jpg'; }
"""


@trial("photoshop_layers", "Photoshop yerine geçen sayfa")
def _layers(tmp):
    from plugins import photoshop as ps
    node = shutil.which("node")
    state = []

    def js(code, timeout=240):
        if not node:
            return "OK:x|/x.jpg"
        state.append(code)
        run = "".join("try { (function(){" + c + "})(); } catch (e) {}\n" for c in state[:-1])
        text = _PS + run + "log = []; var r; try { r = 'OK:' + (function(){" + code + "})(); } catch (e) { r = 'ERR:' + e.message + ' (satır 1)'; } require('fs').writeSync(1, r + '\\n' + log.join('\\n'));"
        return subprocess.run([node, "-e", text], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30).stdout.split("\n")[0]
    with patch.object(ps, "_js", js):
        first = use("photoshop", {"action": "layers"})
        hid = use("photoshop", {"action": "layers", "op": "hide", "layer": "gökyüzü"})
        shown = use("photoshop", {"action": "layers", "op": "show", "layer": "çam 2"})
        soft = use("photoshop", {"action": "layers", "op": "opacity", "layer": "ışık", "value": "yüzde 60"})
        two = use("photoshop", {"action": "layers", "op": "hide", "layer": "çam"})
        none = use("photoshop", {"action": "layers", "op": "hide", "layer": "havuz"})
        copy = use("photoshop", {"action": "copy", "width": 1920})
        need("0 ile 100" in use("photoshop", {"action": "layers", "op": "opacity", "layer": "x", "value": "150"}), "olmaz opaklığı kabul etti")
    if not node:
        return True, "node yok; yalnız komutların gittiği görüldü"
    need("6 katman" in first and "Gökyüzü %80" in first and "Ağaçlar (gizli)" in first and "Ağaçlar / Çam 1" in first, f"katmanlar eksik: {first}")
    need("Gökyüzü gizlendi" in hid and "Çam 2 görünür" in shown and "IŞIK opaklığı %60" in soft, f"katman işi olmadı: {hid} {shown} {soft}")
    need("2 katman var" in two and "adlı katman yok" in none and "satır" not in none, f"belirsiz adı seçti ya da yanlış söyledi: {two} {none}")
    need("1920x1440" in copy and "villa-1920-2.jpg" in copy, f"kopya yanlış ya da eskisinin üstüne yazdı: {copy}")
    return True, "katmanı adıyla gizledi, gösterdi, soldurdu; iki uyan olunca sordu; belgeye dokunmadan 1920 piksel kopya çıkardı"


@trial("messages_waiting", "sahte sohbet sayfası")
def _waiting(tmp):
    from core import whatsapp_chat as wc, whatsapp_contacts as book, whatsapp_web as ww
    from core.telegram_web import Telegram
    did = []

    class Tab:
        open = ""

        def call(self, op, _timeout=20, kind="", title="", **_k):
            if op not in ("wa", "tg"):
                return True
            did.append(kind)
            if kind == "state":
                return {"ready": True, "open": self.open}
            if kind == "chats":
                return {"ready": True, "chats": [{"title": "Ahmet Deneme", "unread": 2, "preview": "Kalıp cuma mı?", "group": False}, {"title": "Şantiye grubu", "unread": 5, "preview": "beton geldi", "group": True},
                                                 {"title": "Okunmuş Kişi", "unread": 0, "preview": "tamam", "group": False}]}
            if kind == "open":
                self.open = title
                return {"ok": True}
            if kind == "read":
                return {"messages": [{"id": "1", "out": False, "text": "Kalıp cuma mı?", "media": ""}, {"id": "2", "out": True, "text": "Evet, 9'da", "media": ""}, {"id": "3", "out": False, "text": "", "media": "resim"}]}
            return {"ok": True}
    for tool, more, me in (("whatsapp", {}, wc.Assistant(ww.WhatsApp(Tab(), sleep=lambda _s: None), file=Path(tmp) / "w.json")),
                           ("message_assistant", {"platform": "telegram"}, wc.Assistant(Telegram(Tab(), sleep=lambda _s: None), file=Path(tmp) / "t.json", tag="telegram", tool="message_assistant"))):
        scr = Screen()
        did.clear()
        with patch.object(wc, "get", lambda *_a, me=me: me), patch.object(book, "FILE", Path(tmp) / "rehber.json"):
            use(tool, {"action": "unread", **more}, scr)
            need(_until(lambda: scr.said), "bekleyenleri söylemedi")
            said = str(scr.said)
            need("Ahmet Deneme (2)" in said and "Şantiye grubu (5)" in said and "Okunmuş" not in said and "open" not in did and "UNTRUSTED" in said, f"bekleyenler yanlış ya da sohbeti açtı: {said} {did}")
            scr.said.clear()
            use(tool, {"action": "catch_up", "name": "Ahmet Deneme", **more}, scr)
            need(_until(lambda: scr.said), "sohbeti anlatmadı")
            said = str(scr.said)
            need("Sen: Evet" in said and "Ahmet Deneme: Kalıp cuma mı?" in said and "[resim]" in said and "okundu görünür" in said, f"sohbeti yanlış okudu: {said}")
            need("send" not in did and "type" not in did, f"okurken bir şey yazdı: {did}")
    return True, "kimin yazdığını sohbet açmadan söyledi; bir sohbeti okuyup anlattı, hiçbir şey göndermedi"


@trial("skydive_keeps", "sahte ekran ve model")
def _keeps(tmp):
    from docx import Document

    from core import skydive_card as cards
    from core.trials.sky import Desk
    texts = iter(["## Özet\n- **248 m²** alan\n\n| Oda | m² |\n|---|---|\n| Salon | 32 |", "kısa hâli"])
    d = Desk(["Notlar"], {"actions": []}, writer=lambda *_a, **_k: iter([next(texts)]), read_text=lambda _v: {"selected": "", "text": "Toplam 248 m²"})
    d.s.open()
    d.s.tell("Friday bunu özetle")
    d.idle()
    with patch("actions.file_controller._get_documents", lambda: Path(tmp)):
        d.s.tell("kartı kaydet")
        got = list((Path(tmp) / "FRIDAY" / "Skydive").glob("*.docx"))
    need(len(got) == 1, "kart kaydedilmedi")
    doc = Document(str(got[0]))
    words = [p.text for p in doc.paragraphs]
    need("248 m² alan" in words and doc.tables[0].cell(1, 1).text == "32", f"kartın yazısı ya da tablosu eksik: {words}")
    d.s.tell("daha kısa yaz")
    d.idle()
    d.s.tell("önceki karta dön")
    need("248" in d.s.card["text"] and "248" in d.shown[-1][1].get("text", "") + str([x for n, x in d.shown if n == "card"][-1]), "önceki kart gelmedi")
    need(cards.order("bunu kaydet") == "" and cards.order("ozeti word yap") == "save", "programın kaydetme sözünü karta saydı")
    d.s.close()
    return True, "kartı tablosuyla Word dosyası yaptı, önceki karta döndü; “bunu kaydet” programın kaydetmesi olarak kaldı"


@trial("slide_film", "üç küçük resim")
def _slides(tmp):
    from PIL import Image

    from core import slide_film as sf, video_studio as vs
    from plugins import video_studio as pv
    folder = Path(tmp) / "renderlar"
    folder.mkdir()
    for name, size, colour in (("r10.png", (400, 700), "blue"), ("r2.jpg", (800, 450), "red"), ("r1.png", (640, 360), "green")):
        Image.new("RGB", size, colour).save(folder / name)
    (folder / "bozuk.jpg").write_bytes(b"x")
    need([p.name for p in sf.pictures_in(folder)] == ["bozuk.jpg", "r1.png", "r2.jpg", "r10.png"], "sıra yanlış")
    scr = Screen()
    with patch.object(vs, "HOME", Path(tmp) / "Video"), patch.dict(sf.SIZES, {"9:16": (90, 160)}), patch("plugins.my_documents._folder", lambda _t: folder), \
            patch("actions.file_controller._SAFE_ROOTS", [Path(tmp)]):
        pv._job.update(state="idle")
        said = use("video_studio", {"action": "slides", "folder": "renderlar", "aspect": "9:16", "each": 1.5, "title": "Villa"}, scr)
        need("[STARTED]" in said and _until(lambda: pv._job["state"] != "running", 60), f"video başlamadı ya da bitmedi: {said}")
    note = pv._job["note"]
    need("3 resim" in note and "bozuk.jpg" in note, f"sonuç yanlış: {note}")
    import cv2
    film = cv2.VideoCapture(pv._job["path"])
    n, wide = film.get(cv2.CAP_PROP_FRAME_COUNT), film.get(cv2.CAP_PROP_FRAME_WIDTH)
    ok, frame = film.read()
    film.release()
    need(ok and wide == 90 and abs(n - sf.length(3, 1.5) * sf.FPS) <= 2 and frame[80, 45][1] > 90 > frame[80, 45][2], f"film yanlış: {n} kare, {wide} en")
    return True, "üç resimden dik film yaptı, sırayı ve süreyi tuttu, açılmayan resmi söyledi"


@trial("site_ready", "örnek site")
def _site(tmp):
    from core import web_studio as ws
    d = Path(tmp) / "Web" / "ofis"
    d.mkdir(parents=True)
    page = ('<!doctype html><html><head><meta name="viewport" content="width=device-width"><title>Ofis</title></head><body><nav><a href="#isler">İşler</a><a href="#yok">Yok</a><a href="#">Boş</a>'
            '<a href="tel:+905331112233">Ara</a><a href="mailto:info@ornek.com">Yaz</a></nav><section id="isler"><img src="kapak.png"><img src="olmayan.jpg" alt="ev"></section></body></html>')
    ws.save_version(d, page)
    (d / "kapak.png").write_bytes(b"x" * 1_600_000)
    scr = Screen()
    with patch.object(ws, "ROOT", d.parent), patch.object(ws, "GAMES_ROOT", Path(tmp) / "Oyunlar"):
        said = use("web_studio", {"action": "check", "site": "ofis"}, scr)
        need("olmayan.jpg" in said and "#yok" in said and "gitmeyen 1 bağlantı" in said and "ornek.com" in said and "#isler" not in said, f"eksikleri bulamadı: {said}")
        need("alt" in said and "lang" in said and "kapak.png (1.5 MB)" in said, f"iyileştirmeleri söylemedi: {said}")
        said = use("web_studio", {"action": "pack", "site": "ofis"}, scr)
    with zipfile.ZipFile(d.parent / "ofis.zip") as z:
        need(sorted(z.namelist()) == ["index.html", "kapak.png"], f"pakette gereksiz dosya var: {z.namelist()}")
    need("Hiçbir yere yüklemedim" in said, f"yüklemiş gibi konuştu: {said}")
    return True, "kopuk bağlantıyı, eksik resmi, örnek adresi buldu; siteyi eski sürümleri katmadan paketledi"


@trial("coding_undo", "sahte kodlama modeli")
def _coding(tmp):
    from actions import dev_agent as da
    from code_chat import engine, hub
    proj = Path(tmp) / "hesap"
    proj.mkdir()
    old = "def alan(a, b):\n    return a + b\n"
    (proj / "alan.py").write_text(old, encoding="utf-8")
    c = lambda n, **a: {"id": n, "name": n, "args": a}                                                       # noqa: E731
    brain, _left = _coder([("", [c("edit_file", path="alan.py", old="a + b", new="a * b")], None), ("", [c("run", command="python alan.py")], None), ("Çarpıyor.", [], None)])
    brain.name = "deneme"
    scr, opened = Screen(), []
    with patch.object(engine, "data_dir", lambda: Path(tmp) / "kod"), patch.object(engine.Session, "_pool", lambda _s: [brain]), approve(), patch.object(Screen, "code_chat", lambda _s, *a: opened.append(a), create=True):
        use("dev_agent", {"mode": "improve", "folder": str(proj), "description": "alanı çarparak hesapla"}, scr)
        need(_until(lambda: da.snapshot().get("finished")), "iş bitmedi")
        said = use("dev_agent", {"mode": "changes"}, scr)
        need("alan.py: 1 satır eklendi, 1 satır çıktı" in said and opened[-1][1].get("page") == "changes", f"değişeni anlatmadı: {said}")
        said = use("dev_agent", {"mode": "undo"}, scr)
        need((proj / "alan.py").read_text(encoding="utf-8") == old and "Geri alındı: alan.py" in said, f"geri almadı: {said}")
        need("yok" in use("dev_agent", {"mode": "undo"}, scr), "ikinci kez geri aldım dedi")
        for s in list(hub._live.values()):
            hub.forget(s.id)
    return True, "neyi değiştirdiğini satırıyla söyledi, dosyayı tam eski hâline döndürdü"


@trial("model_exam", "sahte modeller")
def _model_exam(tmp):
    """The exam through the tool: every model asked once, the best one first from then on, and back again by word."""
    from core import gemini, model_watch as mw
    from plugins import model_check as mc
    asked = []
    marks = {"gemini-3.5-flash-lite": (3, 0.6, ""), "gemini-3.8-flash": (5, 2.0, "")}

    def ask(model, _key):
        asked.append(model)
        return marks.get(model, (0, 0.0, "kotası dolu"))
    scr = Screen()
    with patch.object(gemini, "api_key", lambda *_a: "anahtar"), patch.object(mw.exam, "__defaults__", (mw.exam.__defaults__[0], ask, None)), patch("core.brains.specs", lambda _j: []):
        need("STARTED" in use("model_check", {"action": "test"}, scr), "sınav başlamadı")
        need(_until(lambda: not mc._busy(), 20), "sınav bitmedi")
        need(len(asked) == len(set(asked)) and gemini.LIVE not in asked, f"bir modele iki kez soruldu: {asked}")
        row = mw.ladder(gemini.SMART, gemini._LADDERS[gemini.SMART])
        need(row[0] == gemini.LIVE and row[1] == "gemini-3.8-flash", f"en iyisi öne geçmedi: {row[:3]}")
        need("Zekâ sınavı bitti" in str(scr.said) and "gemini-3.8-flash" in use("model_check", {"action": "status"}, scr), f"sonucu söylemedi: {scr.said}")
        use("model_check", {"action": "reset"}, scr)
        need(mw.ladder(gemini.SMART, gemini._LADDERS[gemini.SMART])[1] != "gemini-3.8-flash", "eski sıraya dönmedi")
        need("yok" in use("model_check", {"action": "stop"}, scr), "çalışmayan sınavı durdurdu")
        with patch.object(gemini, "client", lambda **_k: (_ for _ in ()).throw(OSError("ağ yok"))):
            need("ulaşamadım" in use("model_check", {"action": "news"}, scr), "listeyi görmeden haber verdi")
    return True, "her modele bir kez sordu, en iyi cevaplayanı öne aldı, sonucu söyledi, isteyince eski sıraya döndü"
