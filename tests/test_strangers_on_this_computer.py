"""A website open in the browser here, or a stranger on the Wi-Fi, gets nothing from FRIDAY's own little servers."""
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path


from core import web_studio

class Preview(unittest.TestCase):
    def test_only_the_opened_site_and_only_from_here(self):
        root = Path(tempfile.mkdtemp())
        site = root / "Web" / "site"
        site.mkdir(parents=True)
        (site / "index.html").write_text("merhaba", "utf-8")
        (root / "Toplantilar").mkdir()
        (root / "Toplantilar" / "not.txt").write_text("gizli", "utf-8")
        url = web_studio.url_for(site)
        base = url.split("/Web/")[0]
        self.addCleanup(web_studio._shown.discard, site.resolve())
        self.assertEqual(self.get(url), 200)
        for path in ("/", "/Toplantilar/", "/Toplantilar/not.txt", "/Web/site/../../Toplantilar/not.txt", "/Web/site/%2e%2e/%2e%2e/Toplantilar/not.txt", "/Web/"):
            with self.subTest(path):
                self.assertEqual(self.get(base + path), 404)
        self.assertEqual(self.get(url, Host="kotu.example"), 404)

    def get(self, url, **headers):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as exc:
            exc.close()
            return exc.code


if __name__ == "__main__":
    unittest.main()
