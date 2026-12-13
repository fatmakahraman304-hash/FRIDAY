import io
import json
import unittest
from unittest import mock

from plugins import image_search as P


class ImageSearch(unittest.TestCase):
    def test_finds_and_builds_one_sheet(self):
        from PIL import Image
        buf = io.BytesIO(); Image.new("RGB", (40, 30), (200, 10, 10)).save(buf, "PNG"); png = buf.getvalue()
        api = json.dumps({"results": [{"title": f"t{i}", "url": f"https://x/{i}", "thumbnail": f"https://x/t{i}",
                                       "foreign_landing_url": "https://x"} for i in range(5)]}).encode()

        def get(url, timeout=15.0):
            return api if "openverse" in url else png
        with mock.patch.object(P, "_get", side_effect=get):
            items = P.find("eagle", 5)
            self.assertEqual(len(items), 5)
            sheet = P.contact_sheet(items)
        self.assertTrue(sheet.startswith(b"\xff\xd8"))

    def test_run_returns_at_once_and_never_raises(self):
        with mock.patch.object(P, "_show"):
            self.assertIn("arıyorum", P.run({"query": "kartal"}))
        self.assertEqual(P.run({}), "Neyin fotoğrafı?")
