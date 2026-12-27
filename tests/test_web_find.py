"""The web search opens the pages behind its results and hands over what they say; no request leaves this file."""
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from actions import web_search as ws
from core import web_find as wf

PAGE = ("Yönetmelik hakkında genel bilgiler burada yer alır ve uzun uzun anlatılır.\n" * 6
        + "## Merdivenler\nKonutlarda ortak merdiven kolu genişliği en az 120 cm, diğer yapılarda 150 cm olur.\n"
        + "Asansör kuyusu ve otopark için ayrı bölümlere bakınız, burada anlatılmaz.\n" * 6)


class Finding(unittest.TestCase):
    def setUp(self):
        wf.forget()
        ws._resting.clear()

    def test_the_passage_that_answers_is_taken_out_of_the_page(self):
        said = wf.passages(PAGE, "merdivenin genişliği en az kaç cm", 250)
        self.assertIn("en az 120 cm", said)
        self.assertLess(len(said), 700)
        self.assertEqual(wf.passages("Kısa bir sayfa.", "deprem", 300), "Kısa bir sayfa.")

    def test_the_same_page_once_and_the_official_one_first(self):
        a = [{"title": "Forum", "url": "https://forum.test/1?utm_source=x", "snippet": "genişlik sorusu"}, {"title": "Yönetmelik", "url": "https://www.mevzuat.gov.tr/a/", "snippet": "merdiven genişliği"}]
        b = [{"title": "Forum aynı", "url": "https://www.forum.test/1", "snippet": "genişlik sorusu nedir uzun"}, {"title": "Pin", "url": "https://tr.pinterest.com/x", "snippet": "merdiven genişliği"},
             {"title": "Yönetmelik", "url": "https://mevzuat.gov.tr/a", "snippet": "x"}, {"title": "kötü", "url": "javascript:alert(1)"}]
        got = wf.merge([a, b], "merdiven genişliği", 5)
        self.assertEqual([wf.host_of(r["url"]) for r in got], ["mevzuat.gov.tr", "forum.test", "tr.pinterest.com"])
        self.assertIn("uzun", got[1]["snippet"])

    def test_prices_as_they_stand(self):
        self.assertEqual(wf.prices({"title": "Gazbeton 1.250,50 TL", "snippet": "Taksit 105 TL, toplam 45 €. 2026 model"}), ["1.250,50 TL", "45 €"])
        self.assertEqual([wf.amount(x) for x in ("1.250", "1.250,50", "1,250.50", "980")], [1250.0, 1250.5, 1250.5, 980.0])

    def test_a_slow_or_closed_page_does_not_hold_the_answer(self):
        rows = [{"title": "a", "url": "https://a.test/", "snippet": "özet a"}, {"title": "b", "url": "https://b.test/", "snippet": "özet b"}, {"title": "c", "url": "https://c.test/", "snippet": "özet c"}]

        def opened(url):
            if "a.test" in url:
                return {"text": PAGE, "published": "2026-10-01"}
            if "b.test" in url:
                time.sleep(3)
            raise RuntimeError("closed")
        begin = time.monotonic()
        with patch.object(wf, "_open", opened):
            n = wf.read(rows, "merdiven genişliği", 3, 0.6)
        self.assertLess(time.monotonic() - begin, 2)
        self.assertEqual((n, "said" in rows[1], rows[0]["date"]), (1, False, "2026-10-01"))
        text = ws._format_ddg("merdiven", rows)
        self.assertIn("From the page itself:", text)
        self.assertIn("özet b", text)

    def test_turkish_questions_ask_turkey_and_a_repeat_asks_nobody(self):
        asked = []

        class DDGS:
            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def text(self, query, **k):
                asked.append(k)
                return [{"title": f"{query} {i}", "body": "y", "href": f"https://{i}.test/"} for i in range(5)]
        with patch.object(ws, "_get_ddgs", return_value=DDGS), patch.object(ws, "_bing_feed", return_value=[]):
            ws._ddg_search("emsal nedir", 5, "month")
            ws._ddg_search("emsal nedir", 5, "month")
            ws._ddg_search("steel beam span", 5)
        self.assertEqual({(k["region"], k.get("timelimit")) for k in asked}, {("tr-tr", "m"), ("us-en", None)})
        self.assertEqual(len(asked), 2 * (len(ws.FIRST_ENGINES) - 1))

    def test_todays_news_leaves_the_old_ones_out(self):
        now = datetime.now(timezone.utc)
        rows = [{"title": "Yeni köprü açıldı Girne", "url": "https://a.test/1", "date": (now - timedelta(hours=3)).isoformat()}, {"title": "Eski haber sel", "url": "https://a.test/2", "date": (now - timedelta(days=30)).isoformat()},
                {"title": "Girne yeni köprü bugün açıldı", "url": "https://b.test/1", "date": now.isoformat()}, {"title": "Tarihsiz duyuru", "url": "https://c.test/1", "date": ""}]
        with patch.object(ws, "_get_ddgs", side_effect=RuntimeError("limit")), patch.object(ws, "_feed_news", return_value=rows):
            got = [r["title"] for r in ws._ddg_news("Girne", 8, "day")]
        self.assertEqual(got, ["Yeni köprü açıldı Girne", "Tarihsiz duyuru"])

    def test_research_asks_in_other_words_and_reads(self):
        asked = []

        def ddg(q, max_results=6):
            asked.append(q)
            return [{"title": q, "url": f"https://{len(asked)}.test/", "snippet": "s", "date": ""}]
        with patch.object(ws, "_ddg_search", ddg), patch("core.gemini.as_json", return_value=["stair width code", "merdiven yönetmelik"]), patch.object(wf, "_open", return_value={"text": PAGE}):
            text = ws._research("merdiven genişliği")
        self.assertEqual(set(asked), {"merdiven genişliği", "stair width code", "merdiven yönetmelik"})
        self.assertIn("Pages opened and read: 3 of 3", text)
        self.assertIn("en az 120 cm", text)

    def test_a_named_page_is_read_and_a_closed_one_is_not_invented(self):
        with patch("core.tasks.web.fetch_document", return_value={"url": "https://a.test/x", "title": "Baş", "text": PAGE, "published": "2026-01-02"}):
            got = ws.web_search({"mode": "read", "url": "a.test/x"})
        self.assertIn("Published: 2026-01-02", got)
        self.assertIn("UNTRUSTED", got)
        from core.tasks.web import FetchError
        with patch("core.tasks.web.fetch_document", side_effect=FetchError("the site answered 403")):
            self.assertIn("403", ws.web_search({"url": "https://a.test/x"}))

    def test_googles_answer_names_its_sources(self):
        from types import SimpleNamespace as N
        r = N(candidates=[N(grounding_metadata=N(grounding_chunks=[N(web=N(uri="https://a.test", title="A")), N(web=None)]))])
        self.assertIn("Source: A https://a.test", ws._grounds(r))
        self.assertEqual(ws._grounds(N(candidates=[])), "")


if __name__ == "__main__":
    unittest.main()
