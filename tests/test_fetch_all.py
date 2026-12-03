import importlib.util
import json
import pathlib
import re
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET


SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "fetch_all.py"
SPEC = importlib.util.spec_from_file_location("fetch_all", SCRIPT)
fetch_all = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fetch_all)


class FetchPipelineTests(unittest.TestCase):
    def test_config_contains_existing_feed_and_search_sources(self):
        self.assertGreaterEqual(len(fetch_all.NEWS_FEEDS), 4)
        self.assertGreaterEqual(len(fetch_all.GOOGLE_NEWS_QUERIES), 10)
        self.assertTrue(all(5 <= timeout <= 10 for timeout in fetch_all.SOURCE_TIMEOUTS.values()))

    def test_url_normalization_removes_tracking_parameters(self):
        self.assertEqual(fetch_all.norm_url("https://example.org/story?utm_source=rss&id=3#top"), "https://example.org/story?id=3")

    def test_empty_update_keeps_existing_valid_data_and_corrupt_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "data").mkdir()
            fetch_all.ROOT = root
            original = [{"title": "既有報導", "url": "https://example.org/a"}]
            fetch_all.write_data("sample.json", original, fetch_all.stamp(fetch_all.now()))
            fetch_all.write_data("sample.json", [], fetch_all.stamp(fetch_all.now()))
            self.assertEqual(json.loads((root / "data/sample.json").read_text())["data"], original)
            path = root / "data/sample.json"
            path.write_text("{broken", encoding="utf-8")
            fetch_all.write_data("sample.json", [{"title": "new"}], fetch_all.stamp(fetch_all.now()))
            self.assertEqual(path.read_text(encoding="utf-8"), "{broken")

    def test_factcheck_google_news_fallback_and_verdict(self):
        body = """<rss><channel><item><title>台灣事實查核中心：網傳說法查核與澄清</title>
        <link>https://tfc-taiwan.org.tw/article/one?utm_source=news</link>
        <pubDate>Wed, 02 Dec 2026 08:00:00 GMT</pubDate>
        <description>台灣事實查核中心說明，網傳內容部分錯誤，並提供查核證據。</description>
        <source>台灣事實查核中心</source></item></channel></rss>"""
        parsed = fetch_all.parse_feed(body, "Google News", "news")
        rows = fetch_all.fallback_factchecks(parsed, [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verdict"], "部分錯誤")
        self.assertIn("台灣事實查核中心", rows[0]["source"])

    def test_ranking_supports_fewer_than_ten_people(self):
        row = {"title": "陳玉珍赴中會見宋濤並進行兩岸交流", "summary": "代表團赴北京拜會", "url": "https://example.org/visit", "published_at": fetch_all.stamp(fetch_all.now()), "source": "測試媒體"}
        _pla, visits, _cyber = fetch_all.make_special([row])
        ranking = fetch_all.build_politician_ranking(visits)
        self.assertEqual(len(ranking), 1)
        self.assertEqual(ranking[0]["name"], "陳玉珍")

    def test_prerender_keeps_jsonld_and_sitemap_valid(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "data").mkdir()
            shutil.copy(SCRIPT.parents[1] / "index.html", root / "index.html")
            fetch_all.ROOT = root
            row = {"title": "陳玉珍赴中參訪與交流", "summary": "前往北京公開交流", "url": "https://example.org/visit", "published_at": fetch_all.stamp(fetch_all.now()), "source": "測試媒體"}
            pla, visits, cyber = fetch_all.make_special([row])
            ranking = fetch_all.build_politician_ranking(visits)
            fetch_all.render_site([row], pla, visits, cyber, [], ranking, fetch_all.stamp(fetch_all.now()))
            fetch_all.update_sitemap(fetch_all.stamp(fetch_all.now()))
            html = (root / "index.html").read_text(encoding="utf-8")
            match = re.search(r'<script id="generated-jsonld" type="application/ld\+json">(.*?)</script>', html, re.S)
            self.assertIsNotNone(match)
            graph = json.loads(match.group(1))["@graph"]
            types = [item["@type"] for item in graph]
            self.assertIn("CollectionPage", types)
            self.assertIn("FAQPage", types)
            self.assertEqual(types.count("Dataset"), 2)
            ET.parse(root / "sitemap.xml")


if __name__ == "__main__":
    unittest.main()
