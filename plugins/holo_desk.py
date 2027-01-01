"""Voice control of the Holo Masa, with the table's own answer: what is on it, what was done, or why not."""
from __future__ import annotations

import threading

from core.holo_desk import BRINGS, STAGE
from core.holo_engines import IDS, MAKERS, QUALITY

SHAPES = ("Çekirdek", "Küp", "Küre", "Piramit")
LOOKS = {"real": "gerçek", "holo": "hologram", "clay": "beyaz maket", "xray": "röntgen", "wire": "tel kafes"}
KINDS = ("all", "load", "drop", "tip", "weight")
WINDOW = ("open", "close", "reset", "object", "status", "scan3d")
PLUGIN = {
    "name": "holo_desk",
    "description": (
        "Holo Masa (Holo Desk): FRIDAY's 3D table. It brings ANYTHING the user wants to see as a real 3D model and lets them take it apart, look inside, cut it open and measure it. "
        "mode=show query='uçak motoru' english='jet engine' — 'masaya X getir', 'bana X'i göster/incele', 'X'in 3D'sini aç'; english = the 1-4 word English name (always give it). how: auto (default) | library (a ready-made realistic model) | "
        "generate (AI makes a new realistic model, one skin) | pieces (AI makes a new model of whole separate parts; count = how many, 2-16; picture=true or path uses a picture) | parts (drawn as separate named parts: when they want to see inside, how it works, or take it apart). size_m = its real longest side in metres when you know it. The result is told when it stands on the table; do not say it is there before that. "
        "make query='…' — a thing that does not exist or that the user describes in their own words ('üç katlı uçan bir ev yap', 'şöyle bir lamba tasarla'): FRIDAY draws it; pass EVERYTHING they said, unshortened. With path=… (a picture file) or picture=true (the picture now on the table) it draws what the picture shows: 'bu resimdekinin 3D\'sini çiz'. "
        "save format=glb|stl|blender — 'kaydet', '3D yazıcı için ver' (stl), 'Blender\'a gönder' (blender). "
        "change query='kanatlarını iki kat büyüt' — anything they want different on the drawing that stands there: size, colour, material, place, adding or removing parts ('şunu kırmızı yap', 'arkasına motor ekle', 'pencereleri kaldır'); pass their words as they are, one call for each wish. "
        "Use change, not make or show, while they go on about the thing on the table. undo — 'geri al', 'eski haline getir' for the last change. "
        "find_parts ('gerçek parçalarına ayır', 'parçalarını bul': finds the parts of a model that is one skin, on this computer, in seconds; n=6 for '6 parçaya ayır'), name_parts ('parçaların adını bul': writes on every part what it is). "
        "dress query='ceviz ağacı' — a new surface on a downloaded or AI-made model, shape unchanged ('bunu paslı demir yap'); on a drawing use change. again — the same picture made once more by another engine, to compare ('başka motorla dene'); engine=… names one. "
        "howto query='zırh' — 'bunu nasıl yaparız', 'X nasıl yapılır', 'yol haritası çiz': FRIDAY works out how the user can really build the thing: every part, material and tool, and the road step by step from start to finish, shown on the screen while the model is put together on the table. Leave query empty for what stands on the table; wish='3D yazıcım yok, bütçem az' for how they want to make it. It takes a few minutes. replan query='metal yerine ahşap olsun' — the road written again for what they say. detail n=5 — step 5 (or the present one) in much smaller moves ('bunu daha ayrıntılı anlat'). step to=next|back|done or n=5 — 'sonraki adım', 'bitti', '5. adımı anlat'; read the answer out. plan — what is still needed ('neler lazım'). print — the whole guide as a page to print. "
        "inside part='klavye' — opens ONE part down to its own smallest pieces, as a model of its own ('bunun içini aç', 'en ince detayına kadar ayır'); can be done again and again, deeper each time; outside — back to the whole thing. "
        "THE WORKSHOP — to try a thing before making it for real: fabricate ('montajını göster', 'robotlar kursun', 'üret bakalım'; on=false stops) robot arms put it together part by part. test kind=load|drop|tip|weight|all — really worked out from its shape, size and materials: kg=80 ('80 kilo taşır mı', without kg: how much it bears), part='raf' loads that part, height=1.5 metres ('1,5 metreden düşse'), tip ('devrilir mi'), weight ('kaç kilo'), all ('dene', 'sağlam mı'). Tell its numbers as they are, never your own. "
        "mark — 'bunu Mark olarak sakla' keeps this state as Mark 1, 2, 3… (query = their note); to_mark n=2 — 'Mark 2'ye dön'. produce — 'üretim dosyalarını hazırla', 'bunu gerçekten üreteceğim': a folder with every part as an STL in millimetres and the list of material, weight and how each is made. "
        "engines — shows the list of free 3D engines ('hangi motorlar var'). quality=fast|normal|best and engine=… also go with show how=generate ('en iyi kalitede üret'). "
        "next — 'başka modeli', 'öbürünü getir'. file path='…' — their own GLB, OBJ, STL, FBX, BLEND, DXF plan or picture on the table. blender — the building made last in Blender. "
        "On the table: explode ('parçala', 'parçalarına ayır'; amount 0-1), assemble ('birleştir', 'topla'), part part='piston' (points at a part and tells what it does), isolate part=… ('yalnız onu göster'), pull part=… ('şunu çıkar'), hide part=…, show_all, "
        "section axis=x|y|z at=0-1 ('kesit al', 'ortadan kes'; on=false closes it), look look=real|clay|holo|xray|wire (clay: 'beyaz maket gibi'), dims ('ölçülerini göster'; on=false hides), run ('çalıştır'; on=false stops), turn (turns by itself), rotate degrees axis, scale factor (2 = twice as big, .5 = half), size meters=4.5 ('bu 4,5 metre'), "
        "choose name=… (another thing on the table), remove, clear ('masayı temizle'), explain (looks at the table and tells what is seen; question=…), photo is only on the screen. "
        "open, close, reset, status (what is on the table and its parts), object shape=… (cube, sphere, pyramid, core), scan3d (what the user shows the open camera becomes a 3D model: 'kameradakini 3D model yap'). "
        "The camera is opened only by the user's own button on the screen, never by this tool. It is not a 3D printer and does not move the mouse."),
    "parameters": {"type": "OBJECT", "properties": {
        "mode": {"type": "STRING", "enum": [*WINDOW, *(m for m in BRINGS if m != "photos"), *(m for m in STAGE if m not in ("photo", "state")), "explain"]},
        "query": {"type": "STRING", "description": "show/make: what to bring or draw; change: what must be different — in the user's own words, complete"},
        "english": {"type": "STRING", "description": "show: its short English name"},
        "how": {"type": "STRING", "enum": ["auto", "library", "generate", "parts", "pieces"]}, "count": {"type": "INTEGER"},
        "size_m": {"type": "NUMBER"}, "path": {"type": "STRING", "description": "file: full path"},
        "part": {"type": "STRING", "description": "name or number of a part"}, "name": {"type": "STRING", "description": "choose/remove: which thing"},
        "amount": {"type": "NUMBER"}, "axis": {"type": "STRING", "enum": ["x", "y", "z"]}, "at": {"type": "NUMBER"}, "on": {"type": "BOOLEAN"},
        "look": {"type": "STRING", "enum": list(LOOKS)}, "degrees": {"type": "NUMBER"}, "factor": {"type": "NUMBER"}, "meters": {"type": "NUMBER"},
        "picture": {"type": "BOOLEAN", "description": "make: draw what the picture on the table shows"}, "format": {"type": "STRING", "enum": ["glb", "stl", "blender"], "description": "save"},
        "engine": {"type": "STRING", "enum": list(IDS), "description": "only when the user names one"}, "quality": {"type": "STRING", "enum": list(QUALITY)}, "question": {"type": "STRING"}, "wish": {"type": "STRING", "description": "howto: their conditions, in their words"}, "n": {"type": "INTEGER", "description": "step/detail: number of the step; to_mark: number of the Mark; find_parts: how many parts"}, "kind": {"type": "STRING", "enum": list(KINDS), "description": "test"}, "kg": {"type": "NUMBER"}, "height": {"type": "NUMBER", "description": "test drop: metres"}, "to": {"type": "STRING", "enum": ["next", "back", "done"]}, "shape": {"type": "STRING", "enum": list(SHAPES)},
    }, "required": ["mode"]}}
_NUMBERS = {"amount": (0, 1), "at": (0, 1), "degrees": (-3600, 3600), "factor": (.05, 20), "meters": (1e-6, 1e9), "size_m": (1e-6, 1e9), "count": (2, 16), "n": (1, 200), "kg": (.001, 1e9), "height": (.01, 1000)}


def _clean(p: dict) -> dict:
    out = {"mode": p["mode"]}
    for k in ("query", "english", "path", "part", "name", "wish"):
        if str(p.get(k) or "").strip():
            out[k] = str(p[k]).strip()[:900 if k == "query" else 400]
    for k, (low, high) in _NUMBERS.items():
        if p.get(k) is not None:
            v = float(p[k])
            if v != v:
                raise ValueError(f"{k} bir sayı değil")
            out[k] = max(low, min(high, v))
    for k, known in (("how", ("auto", "library", "generate", "parts", "pieces")), ("axis", ("x", "y", "z")), ("look", LOOKS), ("format", ("glb", "stl", "blender")), ("engine", IDS), ("quality", QUALITY), ("kind", KINDS), ("to", ("next", "back", "done"))):
        if p.get(k) in known:
            out[k] = p[k]
    if p.get("picture") and str(p["picture"]).lower() not in ("false", "0"):
        out["picture"] = True
    if p.get("on") is not None:
        out["on"] = str(p["on"]).lower() not in ("false", "0", "no", "hayır")
    return out


def _told(player, text: str) -> None:
    say = getattr(player, "request_say", None)
    if callable(say):
        say(text)


def _report(player):
    def arrived(r: dict) -> None:
        if r.get("error"):
            text = f"[HOLO MASA] Could not bring “{r.get('asked')}” to the table: {r['error']} Tell the user in one or two plain sentences, with what they can do."
        elif r.get("guide"):
            text = (f"[HOLO MASA] The guide for “{r.get('asked')}” is on the screen, beside the model. {r['guide']} Tell the user in 3-5 plain sentences how it will be made, what cannot be done at home, and what to start with; "
                    "then say they can go on with “sonraki adım”. Do not read the whole list out.")
        elif r.get("tested"):
            text = f"[HOLO MASA] “{r.get('asked')}” was tried on the table: {r['tested']} Tell the user the result in 1-3 plain sentences with these numbers and, when it broke, what to change; you may offer to change it. It is a rough sum, say so when they mean to build it."
        elif r.get("did"):
            text = f"[HOLO MASA] Done with what stands on the table: {r['did']} Tell the user in one short sentence and stay ready for the next change."
        else:
            st = r.get("state") or {}
            parts = st.get("parts") or []
            text = (f"[HOLO MASA] “{r.get('title')}” now stands on the table: {r.get('parts', 0)} parts" + (f" ({', '.join(parts[:14])})" if 1 < len(parts) else "") + (", it can also run" if r.get("moves") else "")
                    + f". Source: {r.get('credit') or 'FRIDAY’s own drawing'}. Tell the user in one or two short sentences; you may offer to take it apart or cut it open."
                    + (" It is a drawing: they can change it by just saying what should be different." if r.get("drawn") else ""))
        # not on the Qt thread: speaking may wait for the session
        threading.Thread(target=_told, args=(player, text), daemon=True, name="friday-holo-söyle").start()
    return arrived


def _explain(player, question: str) -> str:
    """What stands on the table, looked at: a part nobody named still gets a name."""
    got = player.holo_desk_command({"mode": "photo"})
    if got.get("status") != "done" or not str(got.get("data", "")).startswith("data:image/png;base64,"):
        return f"[failed] Masaya bakamadım: {got.get('error') or got.get('reason', 'görüntü gelmedi')}"
    state = (player.holo_desk_command({"mode": "status"}).get("table")) or {}

    def look():
        import base64
        import io

        from PIL import Image

        from core import gemini
        try:
            img = Image.open(io.BytesIO(base64.b64decode(got["data"].split(",", 1)[1]))).convert("RGB")
            said = gemini.text([f"This is a 3D model on FRIDAY's table: “{state.get('current')}”. " + (f"The highlighted part is called “{state['picked']}” in the file. " if state.get("picked") else "")
                                + f"Parts by name: {', '.join(state.get('parts', [])[:40])}. The user asks: {question or 'Bu ne, ne işe yarar?'} Answer in Turkish in 2-4 plain sentences. Say so when you are not sure.", img], tier=gemini.SMART, timeout_ms=40_000)
        except Exception as exc:
            said = ""
            print(f"[Holo Masa] bakılamadı: {exc}")
        _told(player, f"[HOLO MASA] Seen on the table, tell the user: {said}" if said else "[HOLO MASA] Looking at the table did not work just now; say so and offer to try again.")
    threading.Thread(target=look, daemon=True, name="friday-holo-bak").start()
    return "[started] Masadakine bakıyorum; ne gördüğümü birazdan söyleyeceğim."


def _status(r: dict) -> str:
    control = "duraklatıldı" if r.get("hand_control_paused") else "etkin"
    release = " Yeniden tutmak için parmaklarını ayır." if r.get("awaiting_hand_release") else ""
    t = r.get("table") or {}
    on = f" Masada: {', '.join(t['items'])}." if t.get("items") else ""
    if t.get("parts") and len(t["parts"]) > 1:
        on += f" {t['current']} parçaları: {', '.join(t['parts'][:40])}."
    on += f" Seçili parça: {t['picked']}." if t.get("picked") else ""
    on += f" Ölçülen uzaklık: {t['measured']}." if t.get("measured") else ""
    on += f" Boyutları: {t['size']}." if t.get("size") else ""
    on += f" Şu an hazırlanan: {r['bringing']}." if r.get("bringing") else ""
    return (f"[done] Holo Masa {'açık' if r.get('visible') else 'kapalı'}; kamera isteği {'açık' if r.get('camera_requested') else 'kapalı'}; kamera işlemi {'çalışıyor' if r.get('camera_thread_alive') else 'çalışmıyor'}; "
            f"el kontrolü {control}; izlenen el: {r.get('hands', 0)}.{release}{on}")


def _said(mode: str, p: dict, r: dict) -> str:
    part = f"{r.get('part', '')}" + (f": {r['info']}" if r.get("info") else "")
    if mode == "explode":
        return ("[done] Model tek parçaymış; yerine göre bölümlere ayırdım, bunlar gerçek parçaları değil." if r.get("invented") else f"[done] Parçalarına ayrıldı: {', '.join(r.get('parts', [])[:20])}.")
    return {"assemble": "[done] Parçalar yerine oturdu.", "part": f"[done] Gösterilen parça: {part}", "isolate": f"[done] Yalnız bu parça görünüyor: {part}", "pull": f"[done] Yerinden çıkarıldı: {part}",
            "hide": f"[done] Gizlendi: {r.get('part')}" + (f" ({r['count']} tane)" if r.get("count", 1) > 1 else ""), "show_all": "[done] Bütün parçalar görünüyor.",
            "section": "[done] Kesit kapatıldı." if p.get("on") is False else "[done] Kesit alındı; içi görünüyor.", "look": f"[done] Görünüm: {LOOKS.get(p.get('look'), '')}.", "run": "[done] Durduruldu." if p.get("on") is False else "[done] Çalışıyor.",
            "turn": "[done] Dönüş durdu." if p.get("on") is False else "[done] Kendi kendine dönüyor.", "rotate": "[done] Döndürüldü.", "scale": "[done] Boyu değişti.", "dims": "[done] Ölçüler gizlendi." if p.get("on") is False else f"[done] Ölçüler gösteriliyor{': ' + r['size'] if r.get('size') else '; gerçek boyu bilinmediği için birim olarak'}.", "size": f"[done] Gerçek ölçüsü ayarlandı: {r.get('size')}. Ölçümler artık metre olarak okunur.",
            "choose": f"[done] Öne alındı: {r.get('title')}.", "remove": f"[done] Masadan kaldırıldı: {r.get('title')}.", "clear": "[done] Masa boş.", "fabricate": "[done] Montaj durduruldu." if p.get("on") is False else f"[done] Robot kollar {r.get('parts')} parçayı sırayla yerine koyuyor; yaklaşık {r.get('seconds')} saniye sürer.", "mark": f"[done] Mark {r.get('n')} olarak saklandı; toplam {r.get('marks')} Mark var.", "step": f"[done] {r.get('text', '')} Kalan adım: {r.get('left', '?')}.", "print": f"[done] Yol haritası kaydedildi ve açıldı: {r.get('path', '')}",
            "plan": f"[done] {r.get('text', '')} Daha gerekenler: {', '.join(r.get('needs', [])) or 'yok, malzeme tamam'}. Aletler: {', '.join(r.get('tools', [])) or 'tamam'}.",
            "engines": "[done] Motorlar listesi ekranda. Üretenler: " + "; ".join(f"{e['title']}: {e['good']}" for e in MAKERS if not e.get("hidden"))}[mode]


def run(parameters, player=None):
    try:
        mode, shape = parameters.get("mode", "open"), parameters.get("shape", "Küp")
        if mode not in {*WINDOW, *BRINGS, *STAGE, "explain"} - {"photo", "state", "photos"} or shape not in SHAPES:
            return "[failed] Geçersiz Holo Masa işlemi."
        command = getattr(player, "holo_desk_command", None)
        if not callable(command):
            return "[unverified] Holo Masa için masaüstü arayüzü gerekli."
        if mode == "explain":
            return _explain(player, str(parameters.get("question") or "")[:300])
        if mode in WINDOW:
            result = command({"mode": mode, "shape": shape})
        else:
            p = _clean({**parameters, "mode": mode})
            if mode not in ("step", "detail", "to_mark"):
                p.pop("n", None)
            lacks = {"show": "query", "make": "query", "change": "query", "dress": "query", "replan": "query", "file": "path", "look": "look", "size": "meters", "choose": "name", "to_mark": "n"}.get(mode)
            if lacks and lacks not in p and not ((mode == "make" or p.get("how") == "pieces") and (p.get("picture") or p.get("path"))):
                return {"query": "[failed] Ne istendiği söylenmedi.", "path": "[failed] Dosyanın yolu gerekli.", "look": "[failed] Hangi görünüm: gerçek, hologram, röntgen, tel?", "meters": "[failed] Kaç metre olduğu gerekli.",
                        "name": "[failed] Hangisi olduğu söylenmedi.", "n": "[failed] Kaçıncı Mark olduğu söylenmedi."}[lacks]
            result = command({**p, "report": _report(player)} if mode in BRINGS else p)
        if mode in BRINGS and result.get("status") == "started":
            if mode in ("change", "undo"):
                return "[started] Değiştiriyorum; bitince haber vereceğim. (Not changed yet.)"
            if mode in ("find_parts", "name_parts"):
                return "[started] Parçalarına bakıyorum; bitince haber vereceğim. (Not done yet.)"
            if mode in ("howto", "replan", "detail"):
                return "[started] Yol haritasını çıkarıyorum; birkaç dakika sürebilir, hazır olunca anlatacağım. (Not ready yet; do not make up the steps.)"
            if mode in ("inside", "outside"):
                return "[started] Açıyorum; masaya gelince haber vereceğim. (Not on the table yet.)"
            if mode == "dress":
                return "[started] Yüzeyini yeniliyorum; bitince haber vereceğim. (Not changed yet.)"
            if mode == "test":
                return "[started] Masada deniyorum; kuvvetler hesaplanınca sonucu söyleyeceğim. (Not known yet; do not guess the result.)"
            if mode == "produce":
                return "[started] Parçaların üretim dosyalarını hazırlıyorum; bitince klasörünü söyleyeceğim. (Not saved yet.)"
            if mode == "to_mark":
                return "[started] O Mark'ı masaya koyuyorum. (Not on the table yet.)"
            if mode == "save":
                return "[started] Dosyayı hazırlıyorum; kaydedilince yerini söyleyeceğim. (Not saved yet.)"
            return "[started] Hazırlıyorum; masaya gelince haber vereceğim. (Not on the table yet.)"
        if result.get("status") != "done":
            return f"[{result.get('status', 'unverified')}] Holo Masa doğrulanmadı: {result.get('error') or result.get('reason', 'sonuç yok')}"
        if mode == "status":
            return _status(result)
        if mode in STAGE:
            return _said(mode, parameters if parameters.get("on") is None else {**parameters, "on": _clean({"mode": mode, "on": parameters["on"]})["on"]}, result)
        return {"open": "[done] Holo Masa açıldı. Kamera yalnızca ekrandaki düğmeyle açılır.",
                "close": "[done] Holo Masa kapatıldı; kamera durduruldu.",
                "reset": "[done] 3D görünüm sıfırlandı.",
                "object": f"[done] {shape} Holo Masa üzerinde gösterildi.",
                "scan3d": "[started] Kameradaki görüntü Hugging Face'e gönderildi; gerçekçi 3D model hazırlanıyor (birkaç dakika sürebilir). Hazır olunca Holo Masa'da görünür."}[mode]
    except Exception as exc:
        return f"[failed] Holo Masa çalışmadı: {exc}"
