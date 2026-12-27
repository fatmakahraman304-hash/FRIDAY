"""Photoshop, live: "bu fotoğrafı Photoshop'a gönder, şunu sil, şunu ekle, şöyle yap".

Through Photoshop's automation interface (COM + its own JavaScript, ExtendScript)
on Windows:

    status      is Photoshop open, which document, its size and layers
    open        send a photo to Photoshop (a path, or the last picture FRIDAY drew
                or showed)
    edit        any change in words. FRIDAY decides how:
                  · exact edits — crop, resize, rotate, levels, curves, colour,
                    brightness, sharpen, blur, text, layers, masks, selections,
                    removing the background, filters, canvas — as a Photoshop
                    script it writes, runs, and rewrites from Photoshop's own
                    error when it fails (up to 3 times); what worked is learned
                  · content changes — remove a person or a car, add a tree, put
                    a pool in the garden, change the sky — drawn by FRIDAY's
                    image model on a copy of the picture and placed back into the
                    same document as a NEW LAYER, so nothing is lost
                Every edit is one history step group the user can undo, and a
                preview of the result is shown on FRIDAY's screen.
    undo        step back in Photoshop's history
    save        save (PSD, JPG or PNG; a path optional)
    shortcuts   Photoshop's keyboard shortcuts (all of them FRIDAY knows, or one)
    guide       "Photoshop'ta X nasıl yapılır": steps, tools, shortcuts
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import re
import tempfile
import time
from pathlib import Path

PLUGIN = {
    "name": "photoshop",
    "description": (
        "Photoshop'ta CANLI çalış (Windows): open (fotoğrafı Photoshop'a gönder; path yoksa son çizilen/gösterilen resim), "
        "edit (Türkçe her değişiklik: 'şunu sil', 'buraya ağaç ekle', 'gökyüzünü gün batımı yap', 'arka planı kaldır', "
        "'kontrastı artır', 'yazı ekle', 'kırp', 'boyutu 1920 yap' — FRIDAY Photoshop betiği yazar ya da içerik "
        "değişikliğini resim modeliyle yeni KATMAN olarak ekler; önizlemeyi ekranda gösterir), undo (geri al), "
        "layers (op: list | show | hide | opacity | rename; layer = katmanın adı, value: 'ağaç katmanını gizle', 'gökyüzünü yüzde 60 yap'), copy ('web için 1920 piksel JPG çıkar', 'mail için küçült': width; açık belge değişmez), save "
        "(kaydet: psd/jpg/png), shortcuts (Photoshop kısayolları; topic ile tek bir araç), guide ('Photoshop'ta X nasıl "
        "yapılır'), status. request alanına isteği eksiksiz, kendi sözleriyle yaz."),
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "status | open | edit | layers | copy | undo | save | shortcuts | guide"},
        "op": {"type": "STRING", "description": "layers: list | show | hide | opacity | rename"},
        "layer": {"type": "STRING", "description": "layers: the layer's name as the user says it"},
        "value": {"type": "STRING", "description": "layers: opacity 0-100, or the new name"},
        "width": {"type": "INTEGER", "description": "copy: width in pixels (default 1920)"},
        "request": {"type": "STRING", "description": "edit/guide: the change or question, complete, in the user's words"},
        "path": {"type": "STRING", "description": "open: the photo; save: where (optional; .psd/.jpg/.png)"},
        "topic": {"type": "STRING", "description": "shortcuts: a tool or task to filter by (optional)"},
    }, "required": ["action"]},
}

PROGID = "Photoshop.Application"
_last = {"status": "Photoshop'ta henüz bir şey yapılmadı."}

# Windows shortcuts of Photoshop CC (default keyboard set). Mac: Ctrl → Cmd, Alt → Option.
SHORTCUTS = [
    ("Araçlar", [("V", "Taşıma aracı"), ("M", "Seçim çerçevesi (dikdörtgen/elips)"), ("L", "Kement"),
                 ("W", "Nesne seçimi / Hızlı seçim / Sihirli değnek"), ("C", "Kırpma"), ("I", "Damlalık"),
                 ("J", "Leke düzeltme / Yama / Kaldır aracı"), ("B", "Fırça"), ("S", "Klon damgası"),
                 ("Y", "Geçmiş fırçası"), ("E", "Silgi"), ("G", "Degrade / Boya kovası"), ("O", "Soldurma / Yakma"),
                 ("P", "Kalem (pen)"), ("T", "Yazı"), ("A", "Yol seçimi"), ("U", "Şekiller"), ("H", "El"),
                 ("R", "Görünümü döndür"), ("Z", "Yakınlaştırma"), ("Shift + araç harfi", "Aynı gruptaki araçlar arasında geç")]),
    ("Renk ve görünüm", [("D", "Varsayılan renkler (siyah/beyaz)"), ("X", "Ön/arka plan rengini değiştir"),
                         ("Q", "Hızlı maske"), ("F", "Ekran modları"), ("Tab", "Panelleri gizle/göster"),
                         ("Boşluk (basılı)", "Geçici el aracı"), ("Ctrl + +  /  Ctrl + -", "Yakınlaş / uzaklaş"),
                         ("Ctrl + 0", "Ekrana sığdır"), ("Ctrl + 1", "%100 görünüm"), ("Ctrl + R", "Cetveller"),
                         ("Ctrl + '", "Izgara"), ("Ctrl + ;", "Kılavuzlar")]),
    ("Fırça", [("[  /  ]", "Fırça boyutu küçült / büyüt"), ("Shift + [  /  ]", "Fırça sertliği azalt / artır"),
               ("1 … 0", "Opaklık %10 … %100"), ("Alt + tık (klon/yama)", "Kaynak noktası al")]),
    ("Katmanlar", [("Ctrl + Shift + N", "Yeni katman (iletişim kutusuyla)"), ("Ctrl + J", "Katmanı / seçimi kopyala"),
                   ("Ctrl + E", "Aşağıyla birleştir"), ("Ctrl + Shift + E", "Görünenleri birleştir"),
                   ("Ctrl + Alt + Shift + E", "Görünenleri yeni katmana damgala"), ("Ctrl + G", "Katmanları grupla"),
                   ("Ctrl + Alt + G", "Kırpma maskesi"), ("Ctrl + ]  /  Ctrl + [", "Katmanı bir yukarı / aşağı"),
                   ("Ctrl + Shift + ]  /  [", "En üste / en alta"), ("Ctrl + tık (küçük resim)", "Katmanı seçime çevir"),
                   ("Ctrl + Alt + A", "Tüm katmanları seç")]),
    ("Seçim", [("Ctrl + A", "Tümünü seç"), ("Ctrl + D", "Seçimi kaldır"), ("Ctrl + Shift + D", "Seçimi geri getir"),
               ("Ctrl + Shift + I", "Seçimi ters çevir"), ("Shift + F6", "Seçimi yumuşat (feather)"),
               ("Shift + F5", "Doldur (İçeriğe duyarlı dahil)"), ("Alt + Backspace", "Ön plan rengiyle doldur"),
               ("Ctrl + Backspace", "Arka plan rengiyle doldur")]),
    ("Dönüştürme ve düzen", [("Ctrl + T", "Serbest dönüştür"), ("Ctrl + Alt + T", "Kopyasını dönüştür"),
                             ("Ctrl + Alt + I", "Görüntü boyutu"), ("Ctrl + Alt + C", "Tuval boyutu"),
                             ("Ctrl + Shift + X", "Sıvılaştır (Liquify)"), ("Ctrl + Shift + A", "Camera Raw filtresi")]),
    ("Ayarlamalar", [("Ctrl + L", "Düzeyler (Levels)"), ("Ctrl + M", "Eğriler (Curves)"), ("Ctrl + U", "Ton/Doygunluk"),
                     ("Ctrl + B", "Renk dengesi"), ("Ctrl + I", "Negatif (Invert)"), ("Ctrl + Shift + U", "Renksizleştir"),
                     ("Ctrl + Shift + L", "Otomatik ton"), ("Ctrl + Alt + Shift + L", "Otomatik kontrast"),
                     ("Ctrl + Shift + B", "Otomatik renk")]),
    ("Dosya ve geçmiş", [("Ctrl + N", "Yeni belge"), ("Ctrl + O", "Aç"), ("Ctrl + S", "Kaydet"),
                         ("Ctrl + Shift + S", "Farklı kaydet"), ("Ctrl + Alt + Shift + W", "Farklı dışa aktar"),
                         ("Ctrl + Z", "Geri al (tekrar basınca daha geri)"), ("Ctrl + Shift + Z", "Yinele"),
                         ("Ctrl + Alt + Z", "Geri al/Yinele arası geç (eski klavye ayarı)"), ("Ctrl + P", "Yazdır"),
                         ("Ctrl + W", "Belgeyi kapat")]),
]

JSX_DOC = """Write Adobe Photoshop ExtendScript (JavaScript) that does exactly the user's request on app.activeDocument.
Return JSON {"script": "...", "explain": "one Turkish sentence"}. The script is the BODY of a function: use
var doc = app.activeDocument; work on it; finish with return "<short Turkish summary of what changed>".
Units: set app.preferences.rulerUnits = Units.PIXELS at the start (restore is not needed).
Keep everything the user did not mention exactly as it is. Prefer new layers / adjustment layers over
destroying pixels. Do not save, close, or open other files unless asked.
Facts:
- size: doc.width.as("px"), doc.height.as("px"); doc.resizeImage(UnitValue(w,"px"), UnitValue(h,"px"), 300, ResampleMethod.BICUBIC);
  doc.resizeCanvas(w, h, AnchorPosition.MIDDLECENTER); doc.crop([left, top, right, bottom]); doc.rotateCanvas(deg);
  doc.flipCanvas(Direction.HORIZONTAL)
- layers: doc.artLayers.add(); doc.activeLayer; layer.duplicate(); layer.name; layer.opacity; layer.blendMode = BlendMode.MULTIPLY;
  layer.visible; doc.flatten(); doc.mergeVisibleLayers()
- adjustments on the active pixel layer: layer.adjustBrightnessContrast(b, c); layer.adjustLevels(inBlack, inWhite, gamma, outBlack, outWhite);
  layer.adjustCurves([[0,0],[128,150],[255,255]]); layer.desaturate(); layer.autoContrast(); layer.autoLevels();
  layer.applyGaussianBlur(r); layer.applyUnSharpMask(amount, radius, threshold); layer.applySharpen(); layer.invert();
  hue/saturation: executeAction(charIDToTypeID("HStr"), desc) with "Adjs" list or use layer.adjustColorBalance(...)
- selections: doc.selection.selectAll(); doc.selection.select([[x1,y1],[x2,y1],[x2,y2],[x1,y2]]); doc.selection.invert();
  doc.selection.feather(px); doc.selection.clear(); doc.selection.fill(color); doc.selection.deselect()
  select subject: executeAction(stringIDToTypeID("autoCutout"), (function(){var d=new ActionDescriptor(); d.putBoolean(stringIDToTypeID("sampleAllLayers"), false); return d;})(), DialogModes.NO)
  content-aware fill of the selection: var d=new ActionDescriptor(); d.putEnumerated(charIDToTypeID("Usng"), charIDToTypeID("FlCn"), stringIDToTypeID("contentAware")); executeAction(charIDToTypeID("Fl  "), d, DialogModes.NO)
  layer mask from selection: var d=new ActionDescriptor(); d.putClass(charIDToTypeID("Nw  "), charIDToTypeID("Chnl")); var r=new ActionReference(); r.putEnumerated(charIDToTypeID("Chnl"), charIDToTypeID("Chnl"), charIDToTypeID("Msk ")); d.putReference(charIDToTypeID("At  "), r); d.putEnumerated(charIDToTypeID("Usng"), charIDToTypeID("UsrM"), charIDToTypeID("RvlS")); executeAction(charIDToTypeID("Mk  "), d, DialogModes.NO)
- colour: var c = new SolidColor(); c.rgb.hexValue = "FF8800";
- text: var t = doc.artLayers.add(); t.kind = LayerKind.TEXT; t.textItem.contents = "..."; t.textItem.size = UnitValue(48,"px");
  t.textItem.position = [x, y]; t.textItem.color = c; t.textItem.font = "ArialMT"
Remove-background requests: select subject, invert, then add a layer mask that hides the background (never delete pixels)."""

ROUTE_DOC = """Decide how to do this Photoshop request. Return JSON {"mode": "script" | "generative", "prompt": "..."}.
"script": exact edits Photoshop's scripting can do: crop, size, rotation, canvas, brightness/contrast, levels,
curves, colour, saturation, black and white, blur, sharpen, noise, text, layers, opacity, masks, selections by
coordinates, select subject, remove or blur the background, flip, frames, borders, filters.
"generative": changing the CONTENT of the picture — remove/add/replace an object or person, change the sky or
season, add furniture, a pool, trees, people, a different facade material, restyle a room. Then "prompt" is an
English instruction for an image model to apply to the picture, telling it to keep everything else identical
(same framing, perspective, lighting and size)."""


# ── Photoshop through COM ───────────────────────────────────────────────────
def _js(code: str, timeout=240) -> str:
    """Run ExtendScript in Photoshop; returns 'OK:<summary>' or 'ERR:<message> (line n)'."""
    from core.com_apps import with_app
    wrapped = ("try { var __r = (function(){\n" + code + "\n})(); 'OK:' + (__r === undefined ? '' : __r); }"
               " catch (e) { 'ERR:' + e.message + ' (satır ' + e.line + ')'; }")
    return str(with_app(PROGID, lambda app: app.DoJavaScript(wrapped), timeout=timeout))


def _jstr(s) -> str:
    return json.dumps(str(s))


DOC_INFO_JS = r"""
function q(s) { s = String(s); var o = '"'; for (var i = 0; i < s.length; i++) { var c = s.charAt(i);
  if (c == '"' || c == '\\') o += '\\'; o += c; } return o + '"'; }
if (!app.documents.length) return '{}';
app.preferences.rulerUnits = Units.PIXELS;
var d = app.activeDocument, names = [];
for (var i = 0; i < d.layers.length && i < 40; i++) names.push(q(d.layers[i].name));
return '{"name":' + q(d.name) + ',"w":' + d.width.as('px') + ',"h":' + d.height.as('px') + ',"layers":[' + names.join(',') + ']}';
"""


def doc_info() -> dict:
    out = _js(DOC_INFO_JS, timeout=60)
    if not out.startswith("OK:"):
        raise RuntimeError(out)
    try:
        return json.loads(out[3:] or "{}")
    except ValueError:
        return {}


def preview() -> Path | None:
    """A flattened PNG copy of the active document (max 1600 px) for FRIDAY's screen."""
    path = Path(tempfile.gettempdir()) / f"friday-photoshop-{int(time.time())}.png"
    out = _js("if (!app.documents.length) return 'yok'; var d = app.activeDocument.duplicate('FRIDAY önizleme', true);"
              "app.preferences.rulerUnits = Units.PIXELS; var k = 1600 / Math.max(d.width.as('px'), d.height.as('px'));"
              "if (k < 1) d.resizeImage(UnitValue(d.width.as('px') * k, 'px'), UnitValue(d.height.as('px') * k, 'px'), 72,"
              " ResampleMethod.BICUBIC);"
              f"d.saveAs(new File({_jstr(path.as_posix())}), new PNGSaveOptions(), true); d.close(SaveOptions.DONOTSAVECHANGES);"
              "return 'tamam';")
    return path if out.startswith("OK:") and path.is_file() else None


def open_photo(path: str) -> str:
    from core.com_apps import with_app
    p = Path(path)
    if not p.is_file():
        return f"Fotoğraf bulunamadı: {path}"

    def go(app):
        return app.Open(str(p)).Name
    name = with_app(PROGID, go, timeout=180)
    return f"Photoshop'ta açıldı: {name}"


def _lessons() -> list:
    try:
        from memory import config_manager as cm
        return list((cm.get_plugin_config("photoshop") or {}).get("lessons") or [])
    except Exception:
        return []


def _learn(request: str, script: str) -> None:
    try:
        from memory import config_manager as cm
        lessons = [x for x in _lessons() if x.get("request") != request] + [{"request": request[:200], "script": script[:3000]}]
        cm.save_plugin_config("photoshop", {"lessons": lessons[-40:]})
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)


def _similar_lessons(request: str, k=3) -> str:
    words = set(re.findall(r"\w{4,}", request.casefold()))
    scored = sorted(_lessons(), key=lambda x: -len(words & set(re.findall(r"\w{4,}", x.get("request", "").casefold()))))
    picked = [x for x in scored[:k] if words & set(re.findall(r"\w{4,}", x.get("request", "").casefold()))]
    return "".join(f"\nA script that worked for '{x['request']}':\n{x['script']}\n" for x in picked)


def script_edit(request: str, info: dict) -> str:
    from core import gemini
    error, script = "", ""
    for attempt in range(3):
        ask = (JSX_DOC + _similar_lessons(request) + f"\nDocument: {json.dumps(info, ensure_ascii=False)}\nRequest: {request}")
        if error:
            ask += f"\n\nYour previous script failed in Photoshop.\nScript:\n{script}\nError: {error}\nFix it."
        data = gemini.as_json(ask, tier=gemini.SMART) or {}
        script = str(data.get("script") or "")
        if not script.strip():
            return "ERR:betik yazılamadı (model yanıt vermedi)"
        result = _js(f"app.activeDocument.suspendHistory({_jstr('FRIDAY: ' + request[:40])}, "
                     f"{_jstr('__fr = (function(){' + script + '})();')}); return __fr;")
        if result.startswith("OK:"):
            _learn(request, script)
            return result
        error = result[4:]
    return f"ERR:{error}"


def generative_edit(request: str, prompt: str) -> str:
    """The image model changes a copy; the result comes back as a new layer of the same size."""
    from core import image_studio
    src = Path(tempfile.gettempdir()) / f"friday-ps-kaynak-{int(time.time())}.png"
    out = _js("app.preferences.rulerUnits = Units.PIXELS; var d = app.activeDocument.duplicate('FRIDAY kaynak', true);"
              f"d.saveAs(new File({_jstr(src.as_posix())}), new PNGSaveOptions(), true); d.close(SaveOptions.DONOTSAVECHANGES);"
              "return 'tamam';")
    if not out.startswith("OK:") or not src.is_file():
        return f"ERR:Photoshop'taki resim dışa alınamadı: {out}"
    made, info = image_studio.make(prompt or request, edit_from=src)
    if made is None:
        return f"ERR:resim modeli değişikliği yapamadı: {info}"
    name = "FRIDAY: " + request[:40]
    return _js("app.preferences.rulerUnits = Units.PIXELS; var target = app.activeDocument;"
               f"var src = app.open(new File({_jstr(Path(made).as_posix())}));"
               "src.selection.selectAll(); src.flatten(); src.selection.copy(); src.close(SaveOptions.DONOTSAVECHANGES);"
               "app.activeDocument = target; var l = target.paste(); l.name = " + _jstr(name) + ";"
               "var b = l.bounds; var w = b[2].as('px') - b[0].as('px'), h = b[3].as('px') - b[1].as('px');"
               "var W = target.width.as('px'), H = target.height.as('px');"
               "l.resize(W / w * 100, H / h * 100, AnchorPosition.MIDDLECENTER);"
               "b = l.bounds; l.translate(-b[0].as('px'), -b[1].as('px'));"
               "return 'yeni katman: ' + l.name;")


# Layers by name and a copy for the web need no model: done at once, the same way each time.
LAYER_JS = r"""
function walk(set, fn, path) { for (var i = 0; i < set.layers.length; i++) { var l = set.layers[i]; fn(l, path); if (l.typename == 'LayerSet') walk(l, fn, path + l.name + ' / '); } }
function low(s) { return String(s).replace(/\u0130/g, 'i').replace(/I/g, '\u0131').toLowerCase(); }
if (!app.documents.length) throw new Error('a\u00e7\u0131k belge yok');
var d = app.activeDocument, rows = [], hits = [], exact = [];
walk(d, function (l, path) {
  rows.push(path + l.name + (l.visible ? '' : ' (gizli)') + (l.opacity < 100 ? ' %' + Math.round(l.opacity) : ''));
  if (WANT) { if (low(l.name) == low(WANT)) exact.push(l); else if (low(l.name).indexOf(low(WANT)) >= 0) hits.push(l); }
}, '');
if (OP == 'list') return rows.length + ' katman: ' + rows.slice(0, 60).join('; ');
if (exact.length) hits = exact;
if (!hits.length) throw new Error("'" + WANT + "' adl\u0131 katman yok. Olanlar: " + rows.slice(0, 20).join('; '));
if (hits.length > 1) { var n = []; for (var i = 0; i < hits.length && i < 8; i++) n.push(hits[i].name); throw new Error('bu ada uyan ' + hits.length + ' katman var: ' + n.join(', ')); }
var l = hits[0];
if (OP == 'show') { l.visible = true; for (var p = l.parent; p && p.typename == 'LayerSet'; p = p.parent) p.visible = true; return l.name + ' g\u00f6r\u00fcn\u00fcr'; }
if (OP == 'hide') { l.visible = false; return l.name + ' gizlendi'; }
if (OP == 'opacity') { l.opacity = VALUE; return l.name + ' opakl\u0131\u011f\u0131 %' + VALUE; }
if (OP == 'rename') { var old = l.name; l.name = VALUE; return old + ' katman\u0131n\u0131n ad\u0131 ' + VALUE; }
"""


def layers(op: str, name: str = "", value: str = "") -> str:
    op = op.strip().lower() or "list"
    if op not in ("list", "show", "hide", "opacity", "rename"):
        return "Katman için list, show, hide, opacity ya da rename."
    if op != "list" and not name.strip():
        return "Hangi katman?"
    amount: str = _jstr(value)
    if op == "opacity":
        n = re.search(r"\d+(?:[.,]\d+)?", value)
        if not n or not 0 <= float(n[0].replace(",", ".")) <= 100:
            return "Opaklık 0 ile 100 arasında olmalı."
        amount = str(round(float(n[0].replace(",", "."))))
    if op == "rename" and not value.strip():
        return "Yeni adı ne olsun?"
    out = _js(f"var OP = {_jstr(op)}, WANT = {_jstr(name.strip())}, VALUE = {amount};" + LAYER_JS, timeout=60)
    return f"Photoshop: {out[3:]}." if out.startswith("OK:") else f"Olmadı: {re.sub(r' .satır [0-9]+.$', '', out[4:])}."


def web_copy(width: int, path: str = "") -> str:
    """A smaller JPG beside the document; the document itself stays as it is, open and unsaved."""
    if not 100 <= width <= 12000:
        return "Genişlik 100 ile 12.000 piksel arasında olmalı."
    where = _jstr(Path(path).as_posix()) if path else "null"
    out = _js("if (!app.documents.length) throw new Error('açık belge yok'); app.preferences.rulerUnits = Units.PIXELS; var d = app.activeDocument, to = " + where + ";"
              "var stem = d.name.replace(/\\.[^.]+$/, ''), base; if (to) base = new File(to); else { var dir = null; try { dir = d.path; } catch (e) { dir = Folder.desktop; }"
              f"base = new File(dir.fsName + '/' + stem + '-{width}.jpg'); for (var n = 2; base.exists; n++) base = new File(dir.fsName + '/' + stem + '-{width}-' + n + '.jpg'); }}"
              "var c = d.duplicate('FRIDAY kopya', true); try { if (c.mode != DocumentMode.RGB) c.changeMode(ChangeMode.RGB); c.bitsPerChannel = BitsPerChannelType.EIGHT;"
              f"var w = c.width.as('px'), h = c.height.as('px'), k = Math.min(1, {width} / w); if (k < 1) c.resizeImage(UnitValue(Math.round(w * k), 'px'), UnitValue(Math.round(h * k), 'px'), 72, ResampleMethod.BICUBICSHARPER);"
              "var o = new JPEGSaveOptions(); o.quality = 9; o.embedColorProfile = true; c.saveAs(base, o, true);"
              "var said = Math.round(w * k) + 'x' + Math.round(h * k) + ' piksel' + (w < " + str(width) + " ? ' (resim zaten daha küçüktü, büyütmedim)' : ''); } finally { c.close(SaveOptions.DONOTSAVECHANGES); app.activeDocument = d; }"
              "return said + '|' + base.fsName;")
    if not out.startswith("OK:") or "|" not in out:
        return f"Kopya çıkarılamadı: {out[4:]}"
    said, file = out[3:].split("|", 1)
    return f"JPG kopya hazır: {said}. Açık belge değişmedi. Dosya: {file}"


def edit(request: str, player=None) -> str:
    from core import gemini
    info = doc_info()
    if not info:
        return "Photoshop'ta açık bir belge yok; önce fotoğrafı gönder ('open')."
    route = gemini.as_json(ROUTE_DOC + f"\nRequest: {request}", tier=gemini.FAST) or {}
    mode = str(route.get("mode") or "script")
    result = generative_edit(request, str(route.get("prompt") or "")) if mode == "generative" else script_edit(request, info)
    if result.startswith("ERR:"):
        if mode == "script":            # what scripting cannot do, the image model may
            alt = generative_edit(request, "")
            if alt.startswith("OK:"):
                result, mode = alt, "generative"
        if result.startswith("ERR:"):
            return f"Photoshop'ta yapılamadı: {result[4:]}"
    shot = preview()
    if shot and player is not None and hasattr(player, "show_image"):
        player.show_image(str(shot), f"Photoshop: {request[:40]}")
    how = ("resim modeliyle yeni katman olarak eklendi (orijinal katman duruyor)" if mode == "generative"
           else "Photoshop betiğiyle yapıldı (geçmişte tek adım; Ctrl+Z ile geri alınır)")
    _last["status"] = f"Photoshop: {request[:60]} — {how}"
    return f"Photoshop'ta yaptım: {result[3:]} — {how}."


def shortcuts(topic: str = "") -> str:
    t = topic.casefold().strip()
    lines = []
    for group, items in SHORTCUTS:
        hits = [(k, v) for k, v in items if not t or t in v.casefold() or t in group.casefold() or t == k.casefold()]
        if hits:
            lines.append(f"{group}:")
            lines += [f"  {k} — {v}" for k, v in hits]
    return ("Photoshop kısayolları (Windows; Mac'te Ctrl yerine Cmd, Alt yerine Option):\n" + "\n".join(lines)) if lines \
        else f"'{topic}' için kayıtlı kısayol bulamadım."


def status() -> str:
    from core.com_apps import WINDOWS
    if not WINDOWS:
        return "Photoshop'u canlı yönetmek Windows'ta çalışır."
    try:
        from core.com_apps import with_app
        version = with_app(PROGID, lambda app: app.Version, launch=False, timeout=20)
        info = doc_info()
        if info:
            return (f"Photoshop açık (sürüm {version}); belge: {info.get('name')} {info.get('w')}×{info.get('h')} px, "
                    f"{len(info.get('layers') or [])} katman.")
        return f"Photoshop açık (sürüm {version}); açık belge yok."
    except Exception:
        return "Photoshop şu an açık değil (ya da kurulu değil)."


def _default_photo(player) -> str:
    try:
        cur = getattr(player, "current_file", "") if player is not None else ""
        if cur and str(cur).lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".psd")):
            return str(cur)
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    try:
        from core import image_studio
        last = image_studio.last_image()
        return str(last) if last else ""
    except Exception:
        return ""


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        request = str(p.get("request") or "").strip()
        if action == "status":
            return status()
        if action == "shortcuts":
            return shortcuts(str(p.get("topic") or ""))
        if action == "guide":
            from core import gemini
            if not request:
                return "Photoshop'ta neyi öğrenmek istiyorsun?"
            return gemini.text("You are a Photoshop expert teaching an architect in Turkish. Give the exact steps, the "
                               "tools, menu paths (English menu names in brackets) and the Windows shortcuts, briefly. "
                               f"Known shortcuts:\n{shortcuts('')}\nQuestion: {request}", tier=gemini.SMART) \
                or "Şu an yanıt alınamadı."
        if action == "open":
            path = str(p.get("path") or "").strip() or _default_photo(player)
            if not path:
                return "Hangi fotoğrafı göndereyim? Dosyanın yolunu söyle ya da önce bir resmi ekranda aç."
            return open_photo(path)
        if action == "edit":
            if not request:
                return "Photoshop'ta ne yapayım?"
            return edit(request, player)
        if action == "layers":
            return layers(str(p.get("op") or "list"), str(p.get("layer") or ""), str(p.get("value") or ""))
        if action == "copy":
            try:
                width = int(float(p.get("width") or 1920))
            except (TypeError, ValueError, OverflowError):
                return "Genişlik kaç piksel olsun?"
            return web_copy(width, str(p.get("path") or "").strip())
        if action == "undo":
            out = _js("var d = app.activeDocument; var s = d.historyStates; "
                      "d.activeHistoryState = s[Math.max(0, s.length - 2)]; return 'geri alındı';")
            return "Photoshop'ta bir adım geri alındı." if out.startswith("OK:") else f"Geri alınamadı: {out[4:]}"
        if action == "save":
            path = str(p.get("path") or "").strip()
            if not path:
                out = _js("app.activeDocument.save(); return app.activeDocument.fullName.fsName;")
            else:
                ext = Path(path).suffix.lower()
                opts = {".jpg": "var o = new JPEGSaveOptions(); o.quality = 11;", ".jpeg": "var o = new JPEGSaveOptions(); o.quality = 11;",
                        ".png": "var o = new PNGSaveOptions();"}.get(ext, "var o = new PhotoshopSaveOptions();")
                out = _js(f"{opts} app.activeDocument.saveAs(new File({_jstr(Path(path).as_posix())}), o, true); return 'tamam';")
            return f"Kaydedildi: {out[3:] or path}" if out.startswith("OK:") else f"Kaydedilemedi: {out[4:]}"
        return f"Bilinmeyen işlem: {action}"
    except Exception as exc:                                    # a plugin never raises
        return f"Photoshop işlemi yapılamadı: {type(exc).__name__}: {exc}"
