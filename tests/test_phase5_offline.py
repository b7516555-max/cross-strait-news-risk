import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_all


def records(name):
    payload = json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))
    if isinstance(payload, dict) and isinstance(payload.get("data"), list):
        return payload["data"]
    return payload if isinstance(payload, list) else []


class Phase5OfflineAcceptanceTests(unittest.TestCase):
    def test_archived_data_is_not_fetched_during_homepage_refresh(self):
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn('getJson("data/archive/index.json")', app)
        self.assertIn("function activateEventSearch()", app)
        self.assertIn("loadEventArchive();", app)
        self.assertIn('loadingStatus.dataset.archiveState = "loading"', app)
        self.assertIn('status.dataset.archiveState = "error"', app)
        self.assertIn("重試載入歷史資料", app)
        self.assertIn("if(eventArchiveLoaded)exportEventsCsv()", app)
        refresh = app[app.index("function refreshAllData("):app.index("if (document.readyState")]
        self.assertNotIn('optional("data/archive/index.json")', refresh)
        self.assertIn("Promise.resolve(null)", refresh)

    def test_pwa_uses_existing_preparedness_store_and_tests_worker_cache_policy(self):
        education = (ROOT / "education.js").read_text(encoding="utf-8")
        pwa = (ROOT / "tests" / "browser" / "pwa.spec.js").read_text(encoding="utf-8")
        worker = (ROOT / "service-worker.js").read_text(encoding="utf-8")
        self.assertIn('var STORE="cross-strait-preparedness-v1"', education)
        self.assertIn("localStorage.getItem('cross-strait-preparedness-v1')", pwa)
        self.assertNotIn("localStorage.getItem('cross-strait-pretrip-checklist-v1')", pwa)
        self.assertNotIn("cache: 'no-store'", pwa)
        self.assertIn('fetch(new Request(e.request,{cache:"no-store"}))', worker)

    def test_party_aggregates_match_source_records(self):
        self.assertEqual(fetch_all.party_counts(records("politicians_visit.json")), records("party_contact.json"))

    def test_daily_military_periods_and_counts_are_consistent(self):
        rows = records("military_daily.json")
        periods = {(row.get("period_start"), row.get("period_end")) for row in rows}
        self.assertEqual(len(periods), len(rows))
        for row in rows:
            self.assertLessEqual(row["period_start"], row["period_end"])
            for field in ("aircraft", "median_line_or_adiz", "ships", "official_vessels"):
                value = row.get(field)
                self.assertTrue(value is None or (isinstance(value, int) and value >= 0))
            if row.get("aircraft") is not None and row.get("median_line_or_adiz") is not None:
                self.assertLessEqual(row["median_line_or_adiz"], row["aircraft"])
            self.assertTrue(row.get("source_url", "").startswith("https://"))

    def test_current_events_keep_unique_ids_and_permanent_pages(self):
        rows = records("events.json")
        ids = [row["id"] for row in rows if row.get("id")]
        self.assertEqual(len(ids), len(set(ids)))
        for event_id in ids:
            self.assertTrue((ROOT / "events" / event_id / "index.html").is_file(), event_id)

    def test_sitemap_covers_all_event_pages_and_service_worker_bumps_cache(self):
        sitemap = ET.parse(ROOT / "sitemap.xml").getroot()
        locs = {node.text for node in sitemap.findall(".//{*}loc")}
        base = "https://b7516555-max.github.io/cross-strait-news-risk/events/"
        for page in (ROOT / "events").glob("*/index.html"):
            self.assertIn(base + page.parent.name + "/", locs)
        worker = (ROOT / "service-worker.js").read_text(encoding="utf-8")
        self.assertIn('var CACHE="tw-resilience-v2.0-swreload"', worker)
        self.assertIn('./app.js?v=20261217-swreload', worker)
        self.assertIn('fetch(new Request(e.request,{cache:"no-store"}))', worker)
        self.assertIn('./style.css?v=20261217-swreload', worker)
        index = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('addEventListener("controllerchange"', index)
        self.assertIn('sessionStorage.getItem("sw-reloaded")', index)
        self.assertIn('reg.update()', index)


if __name__ == "__main__":
    unittest.main()
