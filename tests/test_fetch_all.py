import importlib.util
import json
import pathlib
import re
import shutil
import tempfile
import unittest
import urllib.error
from unittest import mock
import xml.etree.ElementTree as ET


SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "fetch_all.py"
SPEC = importlib.util.spec_from_file_location("fetch_all", SCRIPT)
fetch_all = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fetch_all)


class FetchPipelineTests(unittest.TestCase):
    def test_config_contains_existing_feed_and_search_sources(self):
        self.assertGreaterEqual(len(fetch_all.NEWS_FEEDS), 4)
        self.assertGreaterEqual(len(fetch_all.GOOGLE_NEWS_QUERIES), 13)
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
        body = """<rss><channel><item><title>台灣事實查核中心：中國海關手機檢查網傳說法查核與澄清</title>
        <link>https://tfc-taiwan.org.tw/article/one?utm_source=news</link>
        <pubDate>Wed, 02 Dec 2026 08:00:00 GMT</pubDate>
        <description>台灣事實查核中心說明，赴中旅客中國海關手機檢查傳言部分錯誤，並提供查核證據。</description>
        <source>台灣事實查核中心</source></item></channel></rss>"""
        parsed = fetch_all.parse_feed(body, "Google News", "news")
        rows = fetch_all.fallback_factchecks(parsed, [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verdict"], "部分錯誤")
        self.assertIn("台灣事實查核中心", rows[0]["source"])

    def test_unrelated_health_factchecks_are_excluded(self):
        item = {"title": "網傳葉黃素噴霧可治療白內障", "claim": "健康謠言", "explanation": "醫療查核內容", "source": "台灣事實查核中心", "url": "https://tfc-taiwan.org.tw/health"}
        self.assertFalse(fetch_all.is_relevant_factcheck(item))
        self.assertEqual(fetch_all.merge_factchecks([], [item], True), [])

    def test_promotional_factcheck_posts_are_excluded(self):
        item = {"title": "《新聞真假掰》首場Live Podcast登場 為AI時代寫下事實查核備忘錄",
                "claim": "一般活動介紹", "explanation": "專家共議AI查核",
                "source": "台灣事實查核中心",
                "url": "https://tfc-taiwan.org.tw/live-podcast-ai-deepfake-fact-checking/"}
        self.assertFalse(fetch_all.is_relevant_factcheck(item))
        self.assertEqual(fetch_all.merge_factchecks([], [item], True), [])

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

    def test_event_model_deduplicates_cross_media_and_keeps_distinct_dates(self):
        rows = [
            {"title": "中國海警侵擾金門海域 海巡署表示已派艇應處", "summary": "海巡署公開說明，事件發生於民國115年11月20日。", "url": "https://cga.gov.tw/a", "source": "海巡署", "published_at": "2026-11-21T00:00:00Z", "fetched_at": "2026-12-03T00:00:00Z"},
            {"title": "中國海警侵擾金門海域，海巡署說明派艇應處", "summary": "相關公開資訊。", "url": "https://cna.com.tw/b", "source": "中央社", "published_at": "2026-11-22T00:00:00Z", "fetched_at": "2026-12-03T00:00:00Z"}
        ]
        events = fetch_all.build_unified_events(rows)
        maritime = [x for x in events if x["category"] == "海域安全"]
        self.assertEqual(len(maritime), 1)
        self.assertEqual(len(maritime[0]["sources"]), 2)
        self.assertEqual(maritime[0]["event_date"], "2026-11-20T00:00:00Z")
        self.assertEqual(maritime[0]["published_at"], "2026-11-21T00:00:00Z")
        self.assertEqual(maritime[0]["evidence_level"], "A")
        self.assertEqual(maritime[0]["attribution_status"], "來源有明確記載")

    def test_curated_official_national_security_record_is_included(self):
        row = {
            "title": "臺灣高等法院臺南分院115年度國訴字第1號被告馬○○違反國家安全法等案件新聞稿",
            "summary": "本院於民國115年11月26日宣示判決，案件得上訴。",
            "url": "https://www.judicial.gov.tw/tw/cp-1888-1656598-702cb-1.html",
            "source": "司法院／臺灣高等法院臺南分院",
            "published_at": None,
            "event_date": "2026-11-26T00:00:00Z",
            "official_record": True,
            "record_type": "national_security",
        }
        events = fetch_all.build_unified_events([row])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["category"], "國安案件")
        self.assertEqual(events[0]["judicial_status"], "判決（官方公告載明得上訴；審級依原文）")
        self.assertEqual(events[0]["evidence_level"], "A")

    def test_event_update_on_same_official_url_does_not_duplicate(self):
        previous = {"id":"evt_old","title":"海巡新聞標題","category":"海域安全","event_date":None,"published_at":None,"summary":"menu-none 常用關鍵字搜尋","sources":[{"name":"海巡署","url":"https://cga.gov.tw/a"}],"evidence_level":"A","verification_status":"官方公開資料","attribution_status":"來源有明確記載","judicial_status":"未提供","first_seen_at":fetch_all.stamp(fetch_all.now()),"corrections":[]}
        refreshed = {"id":"evt_new","title":"海巡新聞標題","category":"海域安全","event_date":"2026-11-09T00:00:00Z","published_at":"2026-11-09T00:00:00Z","summary":"海巡署公開說明事件經過及處置方式。","sources":[{"name":"海巡署","url":"https://cga.gov.tw/a"}],"evidence_level":"A","verification_status":"官方公開資料","attribution_status":"來源有明確記載","judicial_status":"未提供","first_seen_at":fetch_all.stamp(fetch_all.now()),"corrections":[]}
        merged = fetch_all.merge_event_records([previous],[refreshed])
        self.assertEqual(len(merged),1)
        self.assertEqual(merged[0]["summary"],refreshed["summary"])

    def test_existing_duplicate_event_rows_are_collapsed(self):
        event = {"id":"evt_same","title":"海域事件","category":"海域安全","event_date":"2026-11-09T00:00:00Z","published_at":"2026-11-09T00:00:00Z","summary":"事件摘要","sources":[{"name":"來源","url":"https://cga.gov.tw/a"}],"evidence_level":"A","verification_status":"官方公開資料","attribution_status":"來源有明確記載","judicial_status":"未提供","first_seen_at":fetch_all.stamp(fetch_all.now()),"last_updated_at":fetch_all.stamp(fetch_all.now()),"corrections":[]}
        self.assertEqual(len(fetch_all.merge_event_records([event,event],[])),1)

    def test_dc_metadata_has_priority_over_generic_meta(self):
        parser=fetch_all.MetaParser()
        parser.feed('<html><head><meta property="og:description" content="網站介紹"><meta name="DC.Description" content="海巡署公開事件說明，包含足夠長的完整正文內容。"><meta name="DC.Date" content="2026-11-09 00:00:00.0"></head></html>')
        self.assertIn("完整正文",parser.description)
        self.assertEqual(parser.published_at,"2026-11-09 00:00:00.0")

    def test_event_schema_rejects_invalid_evidence_and_sources(self):
        valid = {"id":"evt_test","title":"公開事件","category":"國安案件","sources":[{"name":"來源","url":"https://example.org/a"}],"evidence_level":"C","verification_status":"待查證","attribution_status":"未確認","judicial_status":"偵查中"}
        fetch_all.validate_data_rows("events.json", [valid])
        valid["evidence_level"] = "高風險"
        with self.assertRaises(ValueError):
            fetch_all.validate_data_rows("events.json", [valid])

    def test_archive_expired_news_is_grouped_and_url_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory); (root / "data").mkdir()
            fetch_all.ROOT = root
            old_date = (fetch_all.now() - fetch_all.MAX_AGE - fetch_all.dt.timedelta(days=2)).isoformat()
            old = [{"title":"舊報導","url":"https://example.org/story","published_at":old_date}]
            fetch_all.archive_expired_news(old)
            year, month = fetch_all.parse_date(old_date).strftime("%Y/%m").split("/")
            archived = json.loads((root / "data/archive" / year / month / "news.json").read_text())
            self.assertEqual(len(archived["data"]), 1)
            index=json.loads((root / "data/archive/index.json").read_text())
            self.assertEqual(index["months"], [year + "/" + month])
            self.assertEqual(index["news_months"], [year + "/" + month])
            self.assertEqual(index["event_months"], [])

    def test_archive_expired_events_remain_searchable(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory);(root/"data").mkdir();fetch_all.ROOT=root
            date=(fetch_all.now()-fetch_all.dt.timedelta(days=45)).replace(day=1)
            row={"id":"evt_old","title":"舊國安案件","category":"國安案件","event_date":fetch_all.stamp(date),"published_at":fetch_all.stamp(date),"summary":"官方公開事件摘要","sources":[{"name":"司法院","url":"https://judicial.gov.tw/case/old"}],"evidence_level":"A","verification_status":"官方公開資料","attribution_status":"來源有明確記載","judicial_status":"判決確定","first_seen_at":fetch_all.stamp(date),"last_updated_at":fetch_all.stamp(date),"corrections":[]}
            fetch_all.archive_expired_events([row])
            month=date.strftime("%Y/%m");year,mon=month.split("/")
            archived=json.loads((root/"data/archive"/year/mon/"events.json").read_text())
            self.assertEqual(len(archived["data"]),1)
            index=json.loads((root/"data/archive/index.json").read_text())
            self.assertIn(month,index["months"])
            self.assertEqual(index["event_months"],[month])
            self.assertEqual(index["news_months"],[])

    def test_source_failure_categories_and_official_page_parser(self):
        self.assertEqual(fetch_all.source_failure_status(ET.ParseError("bad xml")), "parse_failed")
        self.assertEqual(fetch_all.source_failure_status(urllib.error.HTTPError("https://x", 404, "not found", {}, None)), "service_stopped")
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory); (root / "config").mkdir()
            (root / "config/official_records.json").write_text(json.dumps({"records":[{"source":"司法來源","category":"national_security","url":"https://judicial.gov.tw/case"}]}), encoding="utf-8")
            fetch_all.ROOT = root; fetch_all.SOURCE_HEALTH.clear()
            page = '<html><head><title>115年度國訴字第1號案件判決</title><meta property="og:description" content="法院公開判決摘要。"><meta property="article:published_time" content="2026-11-26T00:00:00Z"></head></html>'
            with mock.patch.object(fetch_all, "fetch_url", return_value=page):
                rows = fetch_all.fetch_official_records()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "115年度國訴字第1號案件判決")
            self.assertEqual(rows[0]["published_at"], "2026-11-26T00:00:00Z")
            self.assertEqual(fetch_all.SOURCE_HEALTH[0]["status"], "success")

    def test_isolated_main_writes_health_without_clearing_prior_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory); (root / "data").mkdir(); (root / "config").mkdir()
            source_root = SCRIPT.parents[1]
            for name in ("news.json", "pla_activity.json", "politicians_visit.json", "cyber_cognitive.json", "party_contact.json", "factcheck.json", "politician_ranking.json"):
                shutil.copy(source_root / "data" / name, root / "data" / name)
            shutil.copy(source_root / "index.html", root / "index.html")
            shutil.copy(source_root / "config/official_records.json", root / "config/official_records.json")
            original_news = json.loads((root / "data/news.json").read_text())
            fetch_all.ROOT = root
            fetch_all.SOURCE_HEALTH.clear()
            fetch_all.SOURCE_HEALTH.append({"source":"test source","url":"https://example.org/feed","checked_at":fetch_all.stamp(fetch_all.now()),"status":"connection_failed","records":0})
            with mock.patch.object(fetch_all, "fetch_all", return_value=([], 0)), \
                 mock.patch.object(fetch_all, "fetch_tfc_factchecks", return_value=([], False)), \
                 mock.patch.object(fetch_all, "fetch_official_records", return_value=[]), \
                 mock.patch.object(fetch_all, "page_meta", return_value=("", "")):
                fetch_all.main()
            output_news=json.loads((root / "data/news.json").read_text())["data"]
            old_urls={row["url"] for row in original_news["data"] if fetch_all.parse_date(row.get("published_at")) and fetch_all.parse_date(row["published_at"]) >= fetch_all.now()-fetch_all.MAX_AGE}
            self.assertTrue(old_urls.issubset({row["url"] for row in output_news}))
            self.assertGreater(len(output_news), 0)
            health = json.loads((root / "data/source_health.json").read_text())
            self.assertEqual(health["summary"]["connection_failed"], 1)
            self.assertEqual(health["data"][0]["status"], "connection_failed")
            self.assertTrue((root / "data/events.json").exists())
            ET.parse(root / "sitemap.xml")


if __name__ == "__main__":
    unittest.main()
