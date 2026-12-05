import json
import unittest
from pathlib import Path
from scripts import fetch_all
ROOT=Path(__file__).resolve().parents[1]
class Phase4ContentTests(unittest.TestCase):
    def test_resilience_sources_and_checklists(self):
        d=json.loads((ROOT/"data/resilience.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(d["guides"]),5);self.assertGreaterEqual(len(d["sources"]),5)
        self.assertGreaterEqual(sum(len(x["items"]) for x in d["checklist"]),18)
        for s in d["sources"]:self.assertTrue(s["url"].startswith("https://"));self.assertTrue(s["last_checked_at"])
    def test_literacy_questions(self):
        d=json.loads((ROOT/"data/literacy_questions.json").read_text(encoding="utf-8"));qs=d["questions"]
        self.assertEqual(len(qs),30);self.assertEqual(len({q["id"] for q in qs}),30)
        for q in qs:
            self.assertEqual(len(q["choices"]),4);self.assertGreaterEqual(q["correct_answer"],0);self.assertLess(q["correct_answer"],4)
            self.assertTrue(q["source_url"].startswith("https://"));self.assertTrue(q["explanation"])
        self.assertGreater(len({q["correct_answer"] for q in qs}),1)
    def test_false_positive_regressions(self):
        self.assertEqual(fetch_all.classify("台灣印度直航台商布局轉型，進入印度市場"),"")
        self.assertEqual(fetch_all.classify("台商撤資中國，兩岸供應鏈調整"),"經商與就業實況")
        self.assertTrue(fetch_all.is_factcheck_listing({"title":"〈政治與政策〉彙整頁面 - 第 92 頁，總計 92 頁","source_url":"https://tfc-taiwan.org.tw/topics/politics"}))
        self.assertTrue(fetch_all.is_factcheck_listing({"title":"TFC Podcast 節目預告","source_url":"https://tfc-taiwan.org.tw/articles/example"}))
        old={"id":"evt-india","title":"台灣印度直航台商布局轉型","category":"經濟措施","summary":"台灣企業布局印度市場","published_at":"2026-12-03T00:00:00Z","url":"https://example.org/a"}
        self.assertEqual(fetch_all.build_unified_events([old]),[])
    def test_factcheck_official_publication_dates_and_verdicts(self):
        payload=json.loads((ROOT/"data/factcheck.json").read_text(encoding="utf-8"))
        by_url={row["url"]:row for row in payload["data"]}
        first="https://tfc-taiwan.org.tw/fact-check-reports/chiang-wan-an-two-extra-votes-counting-marking-error-corrected/"
        second="https://tfc-taiwan.org.tw/fact-check-reports/taipei-polling-929-vote-misentry-rectified-facts/"
        self.assertEqual(by_url[first]["published_at"],"2026-12-01T16:00:00Z")
        self.assertEqual(by_url[first]["verdict"],"部分錯誤")
        self.assertEqual(by_url[second]["published_at"],"2026-11-30T16:00:00Z")
        self.assertEqual(by_url[second]["verdict"],"錯誤")
    def test_local_privacy_and_explicit_search(self):
        js=(ROOT/"education.js").read_text(encoding="utf-8")
        self.assertIn("localStorage.setItem(STORE",js)
        v=js[js.index("function verify"):js.index("function sharing")]
        self.assertNotIn("fetch(",v)
        self.assertIn("不會上傳",(ROOT/"preparedness.html").read_text(encoding="utf-8"))
    def test_pwa_and_offline_policy(self):
        sw=(ROOT/"service-worker.js").read_text(encoding="utf-8")
        self.assertIn("未知資料不等於零",sw);self.assertIn("var live=",sw)
        self.assertIn("military_daily",sw)
        self.assertNotIn("data/events.json",sw[sw.index("var CACHE"):sw.index('self.addEventListener("install"')])
    def test_all_pages_and_event_share(self):
        for n in ("resilience.html","preparedness.html","literacy.html","verify.html","travel-safety.html","topics.html"):
            self.assertIn('rel="manifest"',(ROOT/n).read_text(encoding="utf-8"))
        b=(ROOT/"scripts/build_observatory.py").read_text(encoding="utf-8")
        self.assertIn("data-share-page",b);self.assertIn("data-copy-page",b)
        self.assertNotIn("api.qrserver.com",b)
        self.assertTrue((ROOT/"assets/qrcode.min.js").exists())
        self.assertTrue((ROOT/"assets/QR_CODE_LICENSE.txt").exists())
if __name__=="__main__":unittest.main()
