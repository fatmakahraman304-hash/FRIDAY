"""The parts finder that works on this computer (core/holo_split.py), on shapes whose parts are known."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from core import holo_glb, holo_parts, holo_split


def ball(at, r, n=24):
    """A closed sphere, one skin."""
    a, b = np.linspace(0, np.pi, n + 1), np.linspace(0, 2 * np.pi, 2 * n + 1)
    p = np.stack([np.sin(a)[:, None] * np.cos(b), np.cos(a)[:, None] * np.ones_like(b), np.sin(a)[:, None] * np.sin(b)], -1) * r + at
    q = [(p[i, j], p[i, j + 1], p[i + 1, j + 1]) for i in range(1, n) for j in range(2 * n)] + [(p[i, j], p[i + 1, j + 1], p[i + 1, j]) for i in range(n - 1) for j in range(2 * n)]
    return np.array(q)


def turned(radii, around=40):
    """One skin turned on a lathe: a radius for each height."""
    a = np.linspace(0, 2 * np.pi, around + 1)
    y = np.linspace(0, 4, len(radii))
    p = np.stack([np.outer(radii, np.cos(a)), np.repeat(y[:, None], around + 1, 1), np.outer(radii, np.sin(a))], -1)
    p[:, -1] = p[:, 0]
    return np.array([t for i in range(len(y) - 1) for j in range(around) for t in ((p[i, j], p[i + 1, j + 1], p[i, j + 1]), (p[i, j], p[i + 1, j], p[i + 1, j + 1]))])


class Split(unittest.TestCase):
    def test_a_skin_is_cut_at_its_neck(self):
        y = np.linspace(0, 4, 81)
        two = np.maximum(np.sqrt(np.maximum(1 - (y - 1) ** 2, 0)), np.sqrt(np.maximum(1 - (y - 3) ** 2, 0))).clip(.18)            # two balls that run into each other
        for c in (turned(two), turned(two)[:, ::-1]):                          # wound outwards or inwards
            part = holo_split.parts(c)
            self.assertEqual(part.max(), 1)
            below = c.mean(1)[:, 1] < 2
            self.assertGreater(max((part[below] == k).mean() * (part[~below] != k).mean() for k in (0, 1)), .97)

    def test_a_smooth_thing_stays_whole_unless_a_number_is_asked(self):
        y = np.linspace(-1, 1, 61)
        egg = turned(np.sqrt(np.maximum(1 - y ** 2, 1e-6)))
        self.assertEqual(holo_split.parts(egg).max(), 0)
        self.assertEqual(holo_split.parts(egg, 3).max(), 2)

    def test_hundreds_of_bodies_become_a_handful(self):
        rng = np.random.default_rng(1)
        c = np.concatenate([ball((0, 0, 0), 1, 8), ball((5, 0, 0), 1, 8), *[ball((5 * (i % 2), 1, 0) + rng.random(3) * .2, .02, 4) for i in range(300)]])
        part = holo_split.parts(c, 2)
        self.assertEqual(part.max(), 1)
        right = c.mean(1)[:, 0] > 2.5
        self.assertEqual((len(set(part[right])), len(set(part[~right]))), (1, 1))

    def test_what_hangs_on_bones_is_divided_as_it_stands(self):
        """Two boxes' worth of skin on two bones; the second bone stands 3 to the right at rest, its skin is stored at home."""
        skin = np.concatenate([ball((0, 0, 0), 1, 8), ball((0, 0, 0), 1, 8)]).astype("<f4")
        n = len(skin) * 3
        pos, nor = skin.reshape(-1, 3), skin.reshape(-1, 3)
        joint = np.zeros((n, 4), np.uint8)
        joint[n // 2:, 0] = 1
        weight = np.tile(np.array([255, 0, 0, 0], np.uint8), (n, 1))
        data = [pos.tobytes(), nor.tobytes(), joint.tobytes(), weight.tobytes()]
        at = np.cumsum([0] + [len(d) for d in data])
        acc = [{"bufferView": i, "componentType": t, "count": n, "type": k} for i, (t, k) in enumerate(((5126, "VEC3"), (5126, "VEC3"), (5121, "VEC4"), (5121, "VEC4")))]
        doc = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0, 1]}], "nodes": [{"mesh": 0, "skin": 0, "translation": [99, 0, 0]}, {"children": [2]}, {"translation": [3, 0, 0]}], "skins": [{"joints": [1, 2]}],
               "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "JOINTS_0": 2, "WEIGHTS_0": 3}}]}], "accessors": acc, "bufferViews": [{"buffer": 0, "byteOffset": int(a), "byteLength": len(d)} for a, d in zip(at, data)]}
        with tempfile.TemporaryDirectory() as tmp:
            path = holo_glb.write(doc, bytearray(b"".join(data)), Path(tmp) / "a.glb")
            out, count, _who = holo_parts.find(path, Path(tmp) / "b.glb", lambda *_: None)
            new, binary = holo_glb._chunks(out.read_bytes())
        self.assertEqual(count, 2)
        self.assertNotIn("skins", new)
        self.assertEqual(sorted(round(float(p["points"].mean(0)[0])) for p in holo_parts._pieces(new, binary)), [0, 3])


if __name__ == "__main__":
    unittest.main()
