"""A CycloneDX 1.5 SBOM for a FRIDAY source release: the declared Python dependencies
(requirements.txt, with their version bounds and platform markers) and the release archive.

Stdlib only, deterministic (no wall clock unless asked), so two builds of one commit agree.
Usage: python tools/sbom.py --requirements requirements.txt --artifact build/release/friday-source.zip
                            --commit <sha> --version <n> --out build/release/friday-sbom.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re


def components(requirements: str) -> list[dict]:
    out = []
    for line in requirements.splitlines():
        line = line.partition("#")[0].strip()
        if not line:
            continue
        spec, _, marker = line.partition(";")
        m = re.match(r"([A-Za-z0-9_.\-]+)(\[[^\]]*\])?\s*(.*)", spec.strip())
        if not m:
            continue
        name = m.group(1)
        item = {"type": "library", "name": name, "purl": f"pkg:pypi/{name.lower()}",
                "properties": [{"name": "friday:version-range", "value": m.group(3).strip() or "*"}]}
        if marker.strip():
            item["properties"].append({"name": "friday:marker", "value": marker.strip()})
        out.append(item)
    return sorted(out, key=lambda c: c["name"].lower())


def sbom(requirements: str, artifact: bytes, commit: str, version: int) -> dict:
    return {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
            "serialNumber": "urn:uuid:" + hashlib.sha256(f"friday-{commit}".encode()).hexdigest()[:32],
            "metadata": {"component": {
                "type": "application", "name": "FRIDAY", "version": str(version),
                "hashes": [{"alg": "SHA-256", "content": hashlib.sha256(artifact).hexdigest()}],
                "properties": [{"name": "friday:source-commit", "value": commit}]}},
            "components": components(requirements)}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--requirements", required=True); p.add_argument("--artifact", required=True)
    p.add_argument("--commit", required=True); p.add_argument("--version", type=int, required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    doc = sbom(Path(a.requirements).read_text("utf-8"), Path(a.artifact).read_bytes(), a.commit, a.version)
    Path(a.out).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
