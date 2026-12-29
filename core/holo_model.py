"""Realistic 3D models from a camera frame or a photo, through Hugging Face.

FRIDAY's Holo Masa shows simple shapes and OBJ files locally. For a real-looking
model of whatever the user holds up to the camera, one frame (only when the user
presses the button) goes to an image-to-3D Space on Hugging Face with the user's
own token. The Space returns a textured GLB; it is kept in FRIDAY's data folder
for Blender, and a light copy of its geometry is drawn on the Holo Masa where
the hands can turn, move and scale it.

Spaces change their API now and then, so each known Space has a recipe, and any
other Space is driven by reading its published API. Every step can fail; the
error says which Space and which step.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import inspect
import json
import shutil
import struct
import time
from pathlib import Path

import numpy as np

from core import holo_engines

# Tried in order: core/holo_engines.py says why. A user can put their own Space first with save_settings(space="owner/name").
SPACES = tuple(e["space"] for e in holo_engines.MAKERS if e["auto"])
# a Space's own trouble (paused, broken build, waking up) — not the owner's key or setup
SPACE_DOWN = ("invalid state", "runtime_error", "config_error", "build_error", "timed out", "timeout",
              "sleeping", "paused", "503", "502", "queue is full")
PREVIEW_FACES = 9000            # Holo Masa draws at most 10000 triangles
NAMESPACE = "hologram"


# ── the user's Hugging Face token ─────────────────────────────────────────────
def _config() -> dict:
    try:
        from memory.config_manager import load_api_keys
        data = load_api_keys()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _find_hf(value, depth=0) -> str:
    """A token saved under an older name is still found: any 'hf_…' string."""
    if depth > 4:
        return ""
    if isinstance(value, str):
        v = value.strip()
        return v if v.startswith("hf_") and len(v) >= 30 and " " not in v else ""
    if isinstance(value, dict):
        for key in ("hf_token", "huggingface_token", "huggingface_api_key", "hf_api_key", "hugging_face"):
            found = _find_hf(value.get(key), depth + 1)
            if found:
                return found
        for item in value.values():
            found = _find_hf(item, depth + 1)
            if found:
                return found
    return ""


def token() -> str:
    try:
        from memory.config_manager import get_plugin_setting
        saved = str(get_plugin_setting(NAMESPACE, "hf_token", "") or "").strip()
        if saved:
            return saved
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return _find_hf(_config())


def clean(text: str) -> str:
    """The key out of whatever was pasted: spaces, line ends, quotes and "Bearer" around it do not count. "" when there is none."""
    import re
    found = re.search(r"hf_[A-Za-z0-9_]{20,}", "".join(str(text).split()))
    return found.group(0) if found else ""


def ask_owner(tok: str, seconds: float = 12) -> tuple[bool | None, str]:
    """Asks Hugging Face whose key this is. (True, account), (False, why it does not work), (None, why it could not be asked)."""
    import requests
    try:
        r = requests.get("https://huggingface.co/api/whoami-v2", headers={"Authorization": f"Bearer {tok}"}, timeout=seconds)
    except requests.RequestException as exc:
        _swallowed(exc)
        return None, "Hugging Face'e ulaşılamadı; internet bağlantısını kontrol et"
    if r.status_code in (401, 403):
        return False, "Hugging Face bu anahtarı kabul etmiyor: silinmiş, yenilenmiş ya da eksik kopyalanmış"
    if r.status_code != 200:
        return None, f"Hugging Face şu an yanıt vermiyor ({r.status_code})"
    try:
        return True, str(r.json().get("name") or "hesabın")
    except (ValueError, AttributeError):
        return None, "Hugging Face'in yanıtı anlaşılmadı"


def why(exc: Exception) -> str:
    """A Space's error in words that say what to do; whether it is the key, the free time or the Space itself."""
    text = str(exc).strip().splitlines()[0][:160] if str(exc).strip() else type(exc).__name__
    low = text.lower()
    if "quota" in low:
        return "bugünkü ücretsiz ekran kartı süren dolmuş ya da bu iş için yetmiyor, yarın yenilenir (anahtarın çalışıyor)"
    if "401" in low or "invalid user token" in low or "invalid username or password" in low or "unauthorized" in low:
        return "Hugging Face anahtarını kabul etmedi; Anahtarlar menüsünden yenisini ekle"
    if "show_error" in low or "verbose error" in low:
        return "Space kendi içinde hata verdi (anahtarınla ilgisi yok)"
    if any(m in low for m in SPACE_DOWN):
        return "Space şu an kapalı ya da yanıt vermiyor (anahtarınla ilgisi yok)"
    return text


def save_settings(hf_token: str | None = None, space: str | None = None) -> None:
    from memory.config_manager import save_plugin_config
    values = {}
    if hf_token is not None:
        values["hf_token"] = hf_token.strip()
    if space is not None:
        values["space"] = space.strip()
    if values:
        save_plugin_config(NAMESPACE, values)


def spaces(engine: str = "") -> list[str]:
    """The Spaces to ask, best first. An engine named for this one model is asked alone: the user wants to see that one."""
    if engine:
        one = holo_engines.known(engine)
        if one is None or not one.get("space"):
            raise ValueError("Böyle bir motor yok; Motorlar listesinden seç.")
        if one["space"].startswith("tencent/") and not tencent_allowed():
            raise ValueError(f"{one['title']} için önce Anahtarlar menüsünden Tencent koşullarını kabul etmen gerekir.")
        return [one["space"]]
    try:
        from memory.config_manager import get_plugin_setting
        own = str(get_plugin_setting(NAMESPACE, "space", "") or "").strip()
    except Exception:
        own = ""
    liked = (holo_engines.known(holo_engines.chosen()) or {}).get("space", "")
    # Tencent's licence does not hold everywhere: its Space is asked only when the user said so (or put it first)
    first = [s for s in dict.fromkeys((own, liked)) if s and (s == own or not s.startswith("tencent/") or tencent_allowed())]
    return first + [s for s in SPACES if s not in first and (not s.startswith("tencent/") or tencent_allowed())]


def tencent_allowed() -> bool:
    try:
        from memory.config_manager import get_plugin_setting
        return get_plugin_setting(NAMESPACE, "tencent_terms", False) is True
    except Exception as exc:
        _swallowed(exc)
        return False


def allow_tencent(yes: bool) -> None:
    from memory.config_manager import save_plugin_config
    save_plugin_config(NAMESPACE, {"tencent_terms": bool(yes)})


def models_dir() -> Path:
    from memory.continuity import data_dir
    path = data_dir() / "holo-desk" / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


# ── Hugging Face Spaces ──────────────────────────────────────────────────────
def _client(space: str, tok: str):
    from gradio_client import Client
    params = inspect.signature(Client.__init__).parameters
    kw = {"verbose": False} if "verbose" in params else {}
    if tok:
        kw["token" if "token" in params else "hf_token"] = tok
    return Client(space, **kw)


def _file(value):
    """The local path inside whatever a Space returned (str, dict, tuple…)."""
    if isinstance(value, str) and Path(value).is_file():
        return value
    if isinstance(value, dict):
        for key in ("path", "value", "name", "file"):
            found = _file(value.get(key))
            if found:
                return found
    if isinstance(value, (list, tuple)):
        for item in value:
            found = _file(item)
            if found and Path(found).suffix.lower() in (".glb", ".obj", ".gltf", ".ply"):
                return found
        for item in value:
            found = _file(item)
            if found:
                return found
    return None


def _trellis(client, image, log):
    from gradio_client import handle_file
    try:
        client.predict(api_name="/start_session")
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    log("Görüntü hazırlanıyor (arka plan siliniyor)…")
    pre = client.predict(image=handle_file(image), api_name="/preprocess_image")
    log("3D yapı üretiliyor; kuyruk varsa birkaç dakika sürebilir…")
    client.predict(image=handle_file(_file(pre) or image), multiimages=[], seed=0,
                   ss_guidance_strength=7.5, ss_sampling_steps=12,
                   slat_guidance_strength=3, slat_sampling_steps=12,
                   multiimage_algo="stochastic", api_name="/image_to_3d")
    log("Dokulu GLB çıkarılıyor…")
    return _file(client.predict(mesh_simplify=0.95, texture_size=1024, api_name="/extract_glb"))


def _triposr(client, image, log):
    from gradio_client import handle_file
    log("Görüntü hazırlanıyor…")
    pre = client.predict(handle_file(image), True, 0.85, api_name="/preprocess")
    log("3D model üretiliyor…")
    return _file(client.predict(handle_file(_file(pre) or image), 256, api_name="/generate"))


def _generic(client, image, log):
    """Any other Space: the first endpoint that takes an image and returns a model."""
    from gradio_client import handle_file
    api = client.view_api(print_info=False, return_format="dict") or {}
    for name, info in (api.get("named_endpoints") or {}).items():
        params = info.get("parameters") or []
        returns = json.dumps(info.get("returns") or []).casefold()
        if not params or not any(w in returns for w in ("model3d", ".glb", "glb", "obj")):
            continue
        if "image" not in json.dumps(params[0]).casefold():
            continue
        log(f"{name} uç noktası deneniyor…")
        args = [handle_file(image)] + [p.get("parameter_default") for p in params[1:]]
        found = _file(client.predict(*args, api_name=name))
        if found:
            return found
    raise RuntimeError("Bu Space'te görüntüden 3D model üreten bir uç nokta bulunamadı")


def _recipe(space: str):
    s = space.casefold()
    if "trellis" in s:
        return _trellis
    if "triposr" in s:
        return _triposr
    return _generic


def _key() -> str:
    tok = token()
    if not tok:
        raise RuntimeError("Hugging Face anahtarı kayıtlı değil. Holo Masa'da 'Hugging Face anahtarı' düğmesiyle ekle.")
    good, said = ask_owner(tok)
    if good is False:
        raise RuntimeError(f"{said}. huggingface.co/settings/tokens adresinden yeni bir anahtar al (türü: Read) ve yeniden ekle.")
    return tok


def _taken(result) -> Path:
    """What a Space gave, in FRIDAY's own folder."""
    found = _file(result)
    if not found or not Path(found).is_file():
        raise RuntimeError("model dosyası dönmedi")
    out = models_dir() / f"model-{time.strftime('%Y%m%d-%H%M%S')}{Path(found).suffix.lower() or '.glb'}"
    shutil.copyfile(found, out)
    return out


def build(images, log=print, engine: str = "", quality: str = "") -> tuple[Path, str]:
    """One picture (or several of the same thing) → (textured model, the Space that made it). Raises with every Space's reason."""
    tok, images = _key(), [str(i) for i in images]
    quality = quality if quality in holo_engines.QUALITY else holo_engines.quality()
    reasons, dry = [], None
    for space in [holo_engines.MANY["space"]] if len(images) > 1 else spaces(engine):
        need = holo_engines.seconds(space)
        if dry is not None and need >= dry:                 # the free time was too short for less than this already
            continue
        started = time.monotonic()
        try:
            log(f"{holo_engines.named(space)} bağlanıyor…")
            client = _client(space, tok)
            ask = holo_engines.recipe(client)
            out = _taken(ask(images, log, quality) if ask else _recipe(space)(client, images[0], log))
            log(f"Model hazır ({holo_engines.named(space)}, {time.monotonic() - started:.0f} sn)")
            return out, space
        except Exception as exc:
            if need and "quota" in str(exc).lower():
                dry = need
            text = why(exc)
            reasons.append(f"{space}: {text}")
            log(f"{holo_engines.named(space)} olmadı: {text}")
    raise RuntimeError("Hiçbir 3D motoru model üretemedi — " + " | ".join(reasons))


def generate(image_path: str | Path, log=print) -> Path:
    """Image → textured GLB in FRIDAY's data folder. Raises with every Space's reason."""
    return build([image_path], log)[0]


def dress(model: str | Path, picture: str | Path, log=print, quality: str = "") -> Path:
    """The same shape with a new surface, as the picture shows it."""
    space = holo_engines.DRESSER["space"]
    tok = _key()
    try:
        return _taken(holo_engines.dress(_client(space, tok), str(model), str(picture), log, quality if quality in holo_engines.QUALITY else holo_engines.quality()))
    except Exception as exc:
        raise RuntimeError(f"Yüzeyi yenileyemedim: {why(exc)}") from exc


def check(timeout: float = 15.0) -> tuple[str, str]:
    """('ok'|'warn'|'fail', detail) — token present and a Space answers. No GPU time is used."""
    import concurrent.futures as cf
    tok = token()
    if not tok:
        return "fail", "Hugging Face anahtarı FRIDAY'da kayıtlı değil"
    try:
        import gradio_client  # noqa: F401
    except Exception:
        return "fail", "gradio_client paketi kurulu değil (pip install gradio_client)"
    good, said = ask_owner(tok, 8)
    if good is False:
        return "fail", said
    if good is None:
        return "warn", said
    owner = f"Anahtar çalışıyor ({said})"

    def probe():
        errors = []
        for space in spaces():
            try:
                api = _client(space, tok).view_api(print_info=False, return_format="dict") or {}
                return space, len(api.get("named_endpoints") or {}), errors
            except Exception as exc:
                errors.append(f"{space}: {str(exc)[:90]}")
        return None, 0, errors

    pool = cf.ThreadPoolExecutor(max_workers=1)
    try:
        space, n, errors = pool.submit(probe).result(timeout=timeout)
    except cf.TimeoutError:
        return "warn", f"Hugging Face {timeout:.0f} sn içinde yanıt vermedi"
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if space:
        return "ok", f"{owner} · {space} hazır ({n} uç nokta)"
    if errors and all(any(m in e.lower() for m in SPACE_DOWN) for e in errors):
        return "warn", (f"{owner} ama Hugging Face'teki 3D motorlarının hepsi şu an kapalı ya da bozuk "
                        "(sahiplerinin sorunu) — " + " | ".join(e[:70] for e in errors))
    return "fail", "3D motorlarına ulaşılamadı — " + " | ".join(errors)


# ── GLB → light mesh for the Holo Masa ────────────────────────────────────────
_COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _accessor(doc, binary, index):
    acc = doc["accessors"][index]
    view = doc["bufferViews"][acc["bufferView"]]
    dtype = np.dtype(_COMPONENT[acc["componentType"]])
    width = _WIDTH[acc["type"]]
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = view.get("byteStride") or dtype.itemsize * width
    count = acc["count"]
    if stride == dtype.itemsize * width:
        data = np.frombuffer(binary, dtype, count * width, start)
    else:
        rows = [np.frombuffer(binary, dtype, width, start + i * stride) for i in range(count)]
        data = np.concatenate(rows) if rows else np.zeros(0, dtype)
    return data.reshape(count, width) if width > 1 else data


def load_glb(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    raw = Path(path).read_bytes()
    if len(raw) < 20 or raw[:4] != b"glTF":
        raise ValueError("GLB dosyası değil")
    offset, doc, binary = 12, None, b""
    while offset + 8 <= len(raw):
        length, kind = struct.unpack_from("<II", raw, offset)
        chunk = raw[offset + 8: offset + 8 + length]
        if kind == 0x4E4F534A:
            doc = json.loads(chunk.decode("utf-8"))
        elif kind == 0x004E4942:
            binary = chunk
        offset += 8 + length
    if not doc:
        raise ValueError("GLB içinde sahne bilgisi yok")
    verts, faces = [], []
    for mesh in doc.get("meshes", []):
        for prim in mesh.get("primitives", []):
            if prim.get("mode", 4) != 4 or "POSITION" not in prim.get("attributes", {}):
                continue
            v = _accessor(doc, binary, prim["attributes"]["POSITION"]).astype(float)
            idx = (_accessor(doc, binary, prim["indices"]).astype(np.int64)
                   if "indices" in prim else np.arange(len(v)))
            faces.append(idx.reshape(-1, 3) + sum(len(x) for x in verts))
            verts.append(v)
    if not verts:
        raise ValueError("GLB içinde üçgen ağ yok")
    return np.concatenate(verts), np.concatenate(faces)


def load_any(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    path = Path(path)
    if path.suffix.lower() == ".obj":
        verts, faces = [], []
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.split()
            if parts[:1] == ["v"] and len(parts) >= 4:
                verts.append([float(x) for x in parts[1:4]])
            elif parts[:1] == ["f"] and len(parts) >= 4:
                ids = [int(p.split("/")[0]) - 1 for p in parts[1:]]
                faces.extend([[ids[0], ids[j], ids[j + 1]] for j in range(1, len(ids) - 1)])
        return np.array(verts, float), np.array(faces, np.int64)
    return load_glb(path)


def simplify(vertices: np.ndarray, faces: np.ndarray, target: int = PREVIEW_FACES):
    """Vertex clustering: the shape stays, the triangle count fits the Holo Masa.
    Returns centred vertices scaled like core.holo_desk.parse_obj does."""
    v = np.asarray(vertices, float)
    f = np.asarray(faces, np.int64)
    if not len(v) or not len(f):
        raise ValueError("Boş model")
    v = v - (v.max(0) + v.min(0)) / 2
    span = float(np.max(np.linalg.norm(v, axis=1))) or 1.0
    v = v / span * 1.25
    grid = 160
    while len(f) > target and grid >= 8:
        cells = np.floor((v + 1.3) / 2.6 * grid).astype(np.int64)
        key = (cells[:, 0] * grid + cells[:, 1]) * grid + cells[:, 2]
        uniq, inverse = np.unique(key, return_inverse=True)
        counts = np.bincount(inverse)
        merged = np.zeros((len(uniq), 3))
        np.add.at(merged, inverse, v)
        merged /= counts[:, None]
        nf = inverse[f]
        nf = nf[(nf[:, 0] != nf[:, 1]) & (nf[:, 1] != nf[:, 2]) & (nf[:, 0] != nf[:, 2])]
        if len(nf):                       # drop duplicates, keep each face's winding
            _, first = np.unique(np.sort(nf, axis=1), axis=0, return_index=True)
            nf = nf[np.sort(first)]
        if len(nf) <= target:
            return merged, nf
        grid = int(grid * 0.8)
    if len(f) > target:
        f = f[np.linspace(0, len(f) - 1, target).astype(np.int64)]
    return v, f
