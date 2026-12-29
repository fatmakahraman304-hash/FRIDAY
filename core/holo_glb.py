"""Model files made ready for the Holo Masa: one .glb with everything inside, its old kinds of material turned into today's.

    settle(path, out)   -> out         a .glb, or a .gltf with the files beside it; ValueError when it is not one
    unzip(data, folder) -> path        the model inside a downloaded archive (only model and picture files are taken out)
"""
from __future__ import annotations

import base64
import io
import json
import re
import struct
import zipfile
from pathlib import Path
from urllib.parse import unquote

JSON, BIN = 0x4E4F534A, 0x004E4942
MOST_OPEN = 700_000_000
_PICTURES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def _chunks(raw: bytes) -> tuple[dict, bytes]:
    if len(raw) < 20 or raw[:4] != b"glTF":
        raise ValueError("Bu dosya bir 3D model (GLB) değil.")
    at, doc, binary = 12, None, b""
    while at + 8 <= len(raw):
        size, kind = struct.unpack_from("<II", raw, at)
        if at + 8 + size > len(raw):
            raise ValueError("Model dosyası yarım inmiş.")
        part = raw[at + 8:at + 8 + size]
        if kind == JSON and doc is None:
            doc = json.loads(part.decode("utf-8"))
        elif kind == BIN and not binary:
            binary = part
        at += 8 + size
    if not isinstance(doc, dict):
        raise ValueError("Model dosyasında sahne bilgisi yok.")
    return doc, binary


def _beside(root: Path, uri: str) -> bytes:
    if uri.startswith("data:"):
        head, _, body = uri.partition(",")
        return base64.b64decode(body) if head.endswith(";base64") else unquote(body).encode("latin-1")
    path = (root / unquote(uri)).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():            # a model may only bring its own files
        raise ValueError(f"Modelin yanındaki dosya eksik: {Path(unquote(uri)).name}")
    return path.read_bytes()


def _materials(doc: dict) -> None:
    """Old "specular-glossiness" materials (most of Sketchfab's) as metal and roughness; without this they are drawn plain white."""
    old = "KHR_materials_pbrSpecularGlossiness"
    for m in doc.get("materials") or []:
        d = (m.get("extensions") or {}).pop(old, None)
        if not isinstance(d, dict):
            continue
        shine = d.get("specularFactor", [1, 1, 1])
        base = {"baseColorFactor": d.get("diffuseFactor", [1, 1, 1, 1]), "metallicFactor": 0, "roughnessFactor": max(.05, 1 - d.get("glossinessFactor", 1) * (.55 if "specularGlossinessTexture" in d else 1))}
        if "diffuseTexture" in d:
            base["baseColorTexture"] = d["diffuseTexture"]
        elif max(shine) > .45 and max(base["baseColorFactor"][:3]) < .2:         # dark with a bright shine: a metal
            base.update(baseColorFactor=[*shine[:3], base["baseColorFactor"][3]], metallicFactor=1)
        m["pbrMetallicRoughness"] = base
        if not m["extensions"]:
            del m["extensions"]
    for name in ("extensionsUsed", "extensionsRequired"):
        if old in (doc.get(name) or []):
            doc[name].remove(old)
            if not doc[name]:
                del doc[name]


def settle(path, out) -> Path:
    path, out = Path(path), Path(out)
    if path.suffix.lower() == ".gltf":
        try:
            doc, binary = json.loads(path.read_text(encoding="utf-8")), b""
        except ValueError:
            raise ValueError("Model dosyası (gltf) bozuk.") from None
    else:
        doc, binary = _chunks(path.read_bytes())
    need = set(doc.get("extensionsRequired") or [])
    if need & {"KHR_draco_mesh_compression", "KHR_texture_basisu"}:
        raise ValueError("Bu model Holo Masa'nın açamadığı bir sıkıştırmayla kaydedilmiş (Draco/KTX2). Sıkıştırmasız GLB olarak kaydedersen açılır.")
    if not doc.get("meshes"):
        raise ValueError("Model dosyasında gösterilecek bir şekil yok.")
    whole, views = bytearray(), doc.setdefault("bufferViews", [])

    def put(data: bytes) -> int:
        while len(whole) % 4:
            whole.append(0)
        whole.extend(data)
        return len(whole) - len(data)
    starts = [put(_beside(path.parent, b["uri"]) if b.get("uri") else binary) for b in doc.get("buffers") or []]
    for v in views:
        v["byteOffset"] = v.get("byteOffset", 0) + starts[v.get("buffer", 0)]
        v["buffer"] = 0
    for img in doc.get("images") or []:
        if img.get("uri"):
            uri = img.pop("uri")
            data = _beside(path.parent, uri)
            img["mimeType"] = _PICTURES.get(Path(unquote(uri.split(",")[0])).suffix.lower()) or ("image/png" if data[:4] == b"\x89PNG" else "image/webp" if data[8:12] == b"WEBP" else "image/jpeg")
            views.append({"buffer": 0, "byteOffset": put(data), "byteLength": len(data)})
            img["bufferView"] = len(views) - 1
    _materials(doc)
    return write(doc, whole, out)


def write(doc: dict, whole: bytearray, out: Path) -> Path:
    while len(whole) % 4:
        whole.append(0)
    if whole:
        doc["buffers"] = [{"byteLength": len(whole)}]
    head = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    head += b" " * (-len(head) % 4)
    body = struct.pack("<II", len(head), JSON) + head + (struct.pack("<II", len(whole), BIN) + bytes(whole) if whole else b"")
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part")
    part.write_bytes(b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body)
    part.replace(out)
    return out


def unzip(data: bytes, folder) -> Path:
    folder, wanted, total = Path(folder), None, 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for info in z.infolist():
                name = info.filename.replace("\\", "/")
                kind = Path(name).suffix.lower()
                if info.is_dir() or kind not in {".gltf", ".glb", ".bin", *_PICTURES} or name.startswith("/") or ".." in name.split("/") or re.match(r"[A-Za-z]:", name):
                    continue
                total += info.file_size
                if total > MOST_OPEN:
                    raise ValueError("Model arşivi çok büyük.")
                to = folder / name
                to.parent.mkdir(parents=True, exist_ok=True)
                to.write_bytes(z.read(info))
                if kind in (".gltf", ".glb") and wanted is None:
                    wanted = to
    except zipfile.BadZipFile:
        raise ValueError("Model arşivi bozuk indi.") from None
    if wanted is None:
        raise ValueError("Arşivin içinde model yok.")
    return wanted
