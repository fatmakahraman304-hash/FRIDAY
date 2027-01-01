"""The free 3D makers the Holo Masa knows: what each is good at, whose it is, what it costs and how it is asked.

All of them are open models that run on Hugging Face, without a key too (a free one gives more time a day). The table's "Motorlar" sheet shows
this list; core/holo_model.py asks them in its order. A Space is driven by the steps it really has (its published API),
not by its name, so a copy of the same model under another name works too.
"""
from __future__ import annotations

from core.swallowed import note as _swallowed

# seconds: the graphics card time one model reserves at normal quality, 0 where its page does not say (a free account has a few minutes a day)
MAKERS = (
    {"id": "trellis2", "space": "Upsampler/trellis-2", "title": "TRELLIS.2", "by": "Microsoft (sayfa: Upsampler)", "licence": "MIT", "seconds": 45, "auto": True,
     "good": "En dengelisi: ayrıntılı şekil, metal ve cam gibi gerçek yüzeyler. Az süre harcar, bu yüzden ilk o denenir."},
    {"id": "trellis2_ms", "space": "microsoft/TRELLIS.2", "title": "TRELLIS.2 (Microsoft'un sayfası)", "by": "Microsoft", "licence": "MIT", "seconds": 240, "auto": True,
     "good": "Aynı motorun asıl sayfası. Çok süre ayırır; ilki kapalıysa devreye girer."},
    {"id": "trellis", "space": "trellis-community/TRELLIS", "title": "TRELLIS", "by": "Microsoft", "licence": "MIT", "seconds": 0, "auto": True,
     "good": "Bir önceki sürüm. Mat eşyalarda iyi, cam ve metalde zayıf."},
    {"id": "trellis_x", "space": "JeffreyXiang/TRELLIS", "title": "TRELLIS (yedek)", "by": "Microsoft", "licence": "MIT", "seconds": 0, "auto": True, "hidden": True, "good": ""},
    {"id": "triposr", "space": "stabilityai/TripoSR", "title": "TripoSR", "by": "Tripo ve Stability AI", "licence": "MIT", "seconds": 0, "auto": True,
     "good": "Çok hızlı, kaba bir ön izleme. Kalite için değil, fikir için."},
    {"id": "pixal3d", "space": "TencentARC/Pixal3D", "title": "Pixal3D", "by": "Tencent ARC", "licence": "MIT", "seconds": 390, "auto": False,
     "good": "Fotoğrafa en sadık kalan. Günlük ücretsiz sürenin tamamını isteyebilir; yalnız sen seçersen kullanılır."},
    {"id": "hunyuan", "space": "tencent/Hunyuan3D-2", "title": "Hunyuan3D-2", "by": "Tencent", "licence": "Tencent (AB, Birleşik Krallık ve Güney Kore dışında)", "seconds": 0, "auto": True,
     "good": "Güçlü bir seçenek. Anahtarlar menüsünden koşullarını kabul edersen kullanılır."},
)
MANY = {"id": "cok_foto", "space": "cpuai/Trellis.2.multiview", "title": "TRELLIS.2, birden çok fotoğraf", "by": "Topluluk", "licence": "Ticari işte kullanılamaz", "seconds": 240,
        "good": "Aynı nesnenin 2-6 fotoğrafından yapar; arka yüzü tahmin etmez. “Fotoğraftan 3D”de birkaç resim seç."}
DRESSER = {"id": "yuzey", "space": "Upsampler/trellis-2", "title": "TRELLIS.2 yüzey", "by": "Microsoft (sayfa: Upsampler)", "licence": "MIT", "seconds": 60,
           "good": "Masadaki modelin şekline dokunmadan yüzeyini yeniler: “bunu ceviz ağacı yap”."}
OTHERS = (
    ("Parçalarına ayıranlar", (
        {"id": "friday", "title": "FRIDAY", "by": "Kendi bilgisayarında", "licence": "", "seconds": 0, "good": "Modeli şekline bakarak ayırır. Anahtar ve süre istemez, saniyeler sürer; önce o denenir."},
        {"id": "segvigen", "space": "fenghora/SegviGen", "title": "SegviGen", "by": "", "licence": "", "seconds": 0, "good": "Tek parça modelin gerçek parçalarını bulur."},
        {"id": "partcrafter", "space": "alexnasa/PartCrafter", "title": "PartCrafter", "by": "", "licence": "", "seconds": 0, "good": "Modeli baştan 2-16 ayrı parça halinde üretir."})),
    ("Hazır model kütüphaneleri", (
        {"id": "sketchfab", "page": "https://sketchfab.com/3d-models?features=downloadable", "title": "Sketchfab ve Objaverse", "by": "", "licence": "Her modelin kendi lisansı", "seconds": 0, "good": "Gerçek kişilerin yaptığı modeller. Çoğu zaman üretilenden iyidir, bu yüzden önce buraya bakılır."},
        {"id": "polyhaven", "page": "https://polyhaven.com/models", "title": "Poly Haven", "by": "", "licence": "CC0, serbest", "seconds": 0, "good": "Az ama çok kaliteli eşya ve bitki."})),
    ("Kendi bilgisayarında", (
        {"id": "blender", "page": "https://www.blender.org", "title": "Blender", "by": "", "licence": "GPL, ücretsiz", "seconds": 0, "good": "Masadakini “Blender'a gönder” ile orada elle düzeltirsin."},
        {"id": "modly", "page": "https://github.com/lightningpixel/modly", "title": "Modly", "by": "", "licence": "MIT", "seconds": 0, "good": "Güçlü ekran kartın varsa fotoğraftan 3D'yi internetsiz ve sınırsız yapar. Ayrı bir programdır, kendin kurarsın."})),
)
QUALITY = {"fast": ("512", 120_000, 1024, "Hızlı"), "normal": ("1024", 300_000, 2048, "Normal"), "best": ("1536", 500_000, 4096, "En iyi")}
IDS = tuple(e["id"] for e in MAKERS if not e.get("hidden"))


def known(ident: str) -> dict | None:
    return next((e for e in (*MAKERS, MANY, DRESSER, *(x for _t, l in OTHERS for x in l)) if e["id"] == ident), None)


def named(space: str) -> str:
    return next((e["title"] for e in (*MAKERS, MANY) if e["space"] == space), space)


def seconds(space: str) -> int:
    return next((e["seconds"] for e in (*MAKERS, MANY) if e["space"] == space), 0)


def page(ident: str) -> str:
    """The maker's own page; only addresses from this file are ever opened."""
    e = known(ident) or {}
    return e.get("page") or (f"https://huggingface.co/spaces/{e['space']}" if e.get("space") else "")


# ── what the user chose ──────────────────────────────────────────────────────
def _saved(name: str) -> str:
    try:
        from memory.config_manager import get_plugin_setting
        return str(get_plugin_setting("hologram", name, "") or "")
    except Exception as exc:
        _swallowed(exc)
        return ""


def chosen() -> str:
    return _saved("engine") if _saved("engine") in IDS else ""


def quality() -> str:
    return _saved("quality") if _saved("quality") in QUALITY else "normal"


def choose(engine: str | None = None, quality: str | None = None) -> None:
    from memory.config_manager import save_plugin_config
    values = {}
    if engine is not None and engine in ("", *IDS):
        values["engine"] = engine
    if quality in QUALITY:
        values["quality"] = quality
    if values:
        save_plugin_config("hologram", values)


# ── is it open now ───────────────────────────────────────────────────────────
def state(space: str, seconds: float = 8) -> str:
    """"on", "sleep", "off" or "" (could not be learnt). Costs no graphics card time."""
    import requests
    try:
        stage = str(requests.get(f"https://huggingface.co/api/spaces/{space}/runtime", timeout=seconds).json().get("stage") or "")
    except (requests.RequestException, ValueError, AttributeError) as exc:
        _swallowed(exc)
        return ""
    if stage.startswith("RUNNING"):
        return "on"
    return "sleep" if stage in ("SLEEPING", "BUILDING", "APP_STARTING") else "off" if stage else ""


def states() -> dict[str, str]:
    from concurrent.futures import ThreadPoolExecutor
    all_ = {e["space"] for e in (*MAKERS, MANY, DRESSER, *(x for _t, l in OTHERS for x in l)) if e.get("space") and not e.get("hidden")}
    with ThreadPoolExecutor(6) as pool:
        return dict(zip(all_, pool.map(state, all_)))


def sheet(now: dict[str, str] | None = None) -> dict:
    """The list as the page shows it."""
    now = now or {}

    def card(e, pick=False):
        cost = f"{e['seconds']} sn ekran kartı süresi" if e["seconds"] else ""
        return {"id": e["id"], "title": e["title"], "good": e["good"], "small": " · ".join(x for x in (e["by"], e["licence"], cost) if x), "state": now.get(e.get("space", ""), ""), "pick": pick, "page": bool(page(e["id"]))}
    from core.holo_model import tencent_allowed
    makers = [card(e, not e["space"].startswith("tencent/") or tencent_allowed()) for e in MAKERS if not e.get("hidden")]
    return {"chosen": chosen(), "quality": quality(), "qualities": [{"id": k, "title": v[3]} for k, v in QUALITY.items()],
            "groups": [{"title": "Resimden ve sözden üretenler", "list": makers}, {"title": "Özel işler", "list": [card(MANY), card(DRESSER)]}, *({"title": t, "list": [card(e) for e in l]} for t, l in OTHERS)]}


# ── how a Space is asked ─────────────────────────────────────────────────────
def _ends(client) -> dict:
    ends = client.view_api(print_info=False, return_format="dict")
    ends = ends.get("named_endpoints") if isinstance(ends, dict) else None
    return ends if isinstance(ends, dict) else {}


def _call(client, api, **known_):
    from core.holo_parts import _call as call
    return call(client, api, **known_)


def _wake(client, ends) -> None:
    if "/start_session" in ends:
        try:
            client.predict(api_name="/start_session")
        except Exception as exc:
            _swallowed(exc)


def _one_step(client, ends, images, log, q):
    from gradio_client import handle_file
    log("3D model üretiliyor; kuyruk varsa birkaç dakika sürebilir…")
    return _call(client, "/image_to_glb", image=handle_file(images[0]), seed=-1, resolution=q[0], decimation_target=q[1], texture_size=q[2])


def _prepared(client, ends, image, log):
    from gradio_client import handle_file

    from core.holo_model import _file
    step = next((s for s in ("/preprocess_image", "/preprocess") if s in ends), "")
    if not step:
        return handle_file(image)
    log("Görüntü hazırlanıyor (arka plan siliniyor)…")
    return handle_file(_file(_call(client, step, image=handle_file(image), input=handle_file(image))) or image)


def _direct(client, ends, images, log, q):
    _wake(client, ends)
    image = _prepared(client, ends, images[0], log)
    log("3D model üretiliyor; kuyruk varsa birkaç dakika sürebilir…")
    return _call(client, "/generate_glb", image=image, seed=0, resolution=q[0], decimation_target=q[1], texture_size=q[2])


def _pixal(client, ends, images, log, q):
    image = _prepared(client, ends, images[0], log)
    log("Pixal3D modeli kuruyor…")
    got = _call(client, "/generate_3d", image=image, seed=0, resolution=1536 if q[0] == "1536" else 1024)
    path = got.get("state_path") if isinstance(got, dict) else None
    if not path:
        raise RuntimeError("Space değişmiş, ara sonuç gelmedi")
    log("Dokulu model çıkarılıyor…")
    return _call(client, "/extract_glb_api", state_path=path, decimation_target=q[1], texture_size=q[2])


def _two_steps(client, ends, images, log, q):
    from gradio_client import handle_file
    _wake(client, ends)
    names = {p.get("parameter_name") for p in ends["/image_to_3d"].get("parameters") or []}
    if len(images) > 1 and "multiimages" not in names:
        raise RuntimeError("bu motor tek fotoğraf alıyor")
    single = {} if "image" not in names else {"image": _prepared(client, ends, images[0], log)}
    log("3D yapı üretiliyor; kuyruk varsa birkaç dakika sürebilir…")
    _call(client, "/image_to_3d", **single, multiimages=[{"image": handle_file(i), "caption": None} for i in images], seed=0, resolution=q[0])
    log("Dokulu model çıkarılıyor…")
    return _call(client, "/extract_glb", decimation_target=q[1], texture_size=q[2])


def recipe(client):
    """How this Space is asked, by the steps it has; None: core/holo_model.py knows it by its name or reads its API."""
    ends = _ends(client)
    if "/image_to_glb" in ends:
        way = _one_step
    elif "/generate_glb" in ends:
        way = _direct
    elif {"/generate_3d", "/extract_glb_api"} <= set(ends):
        way = _pixal
    elif {"/image_to_3d", "/extract_glb"} <= set(ends) and "resolution" in {p.get("parameter_name") for p in ends["/image_to_3d"].get("parameters") or []}:
        way = _two_steps                                                        # TRELLIS.2 in two steps; the first TRELLIS has no "resolution"
    else:
        return None
    return lambda images, log, q: way(client, ends, images, log, QUALITY[q])


def dress(client, model: str, picture: str, log, q: str):
    from gradio_client import handle_file
    log("Yüzeyi yenileniyor; kuyruk varsa birkaç dakika sürebilir…")
    r = QUALITY[q]
    return _call(client, "/texture_mesh", mesh_file=handle_file(model), image=handle_file(picture), seed=-1, resolution=r[0], texture_size=r[2])
