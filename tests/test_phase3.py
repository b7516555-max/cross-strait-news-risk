import importlib.util
import json
import pathlib
import shutil
import tempfile
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
def load_script(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/f'{name}.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
fetch=load_script('fetch_all')
backfill=load_script('backfill_military')
build=load_script('build_observatory')

class Phase3Tests(unittest.TestCase):
    def test_source_domain_is_fixed_and_expected_hosts_match_actual_publishers(self):
        sources=json.loads((ROOT/'config/sources.json').read_text())['sources']
        mjib=next(x for x in sources if x['id']=='google-news-mjib')
        self.assertIn('site:mjib.gov.tw',mjib['query'])
        self.assertNotIn('調查局.gov.tw',mjib['query'])
        self.assertEqual(mjib['expected_domain'],'mjib.gov.tw')
        self.assertIn('site:moda.gov.tw/ACS/press',next(x for x in sources if x['id']=='google-news-nics')['query'])
        feeds=[meta for (key,_),meta in fetch.SOURCE_METADATA.items() if key=='中央社']
        self.assertEqual(len(feeds),2)
        self.assertEqual({meta['source_id'] for meta in feeds},{'cna-mainland-rss','cna-politics-rss'})
        self.assertEqual(next(x for x in sources if x['id']=='cna-mainland-rss')['endpoint_domain'],'feeds.feedburner.com')

    def test_topic_filter_does_not_label_political_comment_or_unrelated_cyber_news(self):
        self.assertEqual(fetch.classify('立委批評蔣萬安政策，與中國交流話題引發討論'),'')
        self.assertEqual(fetch.classify('人工智能公司 Perplexity 披露遭遇自動駭客攻擊'),'')
        self.assertEqual(fetch.classify('蘿莉塔談沈伯洋惹議，評論稱認知作戰已進入台灣人日常生活'),'')
        self.assertEqual(fetch.classify('侯漢廷爆民進黨操弄亡國感介選，相關政治攻防引發討論'),'')
        self.assertEqual(fetch.classify('台灣政府機關遭駭，官方通報已修補資安漏洞'),'網路資安與事實查核')

    def test_factcheck_taxonomy_pages_are_rejected_and_reports_are_separate_events(self):
        listing={'title':'〈政治與政策〉彙整頁面 - 第 92 頁，總計 92 頁 - 台灣事實查核中心','source_url':'https://tfc-taiwan.org.tw/category/politics/page/92','url':'https://news.google.com/rss/articles/example','summary':'台灣事實查核中心'}
        report={'title':'近期社群出現大量「選後送筆電」詐騙文章','source_url':'https://tfc-taiwan.org.tw/articles/fact-check-report','url':'https://news.google.com/rss/articles/report','summary':'事實查核中心查核結果：該說法錯誤。','source':'台灣事實查核中心'}
        meta={'category':'factcheck','expected_domain':'tfc-taiwan.org.tw','source_type':'news_search'}
        self.assertFalse(fetch.query_accepts(listing,meta))
        self.assertTrue(fetch.query_accepts(report,meta))
        events=fetch.build_unified_events([listing,report])
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]['category'],'事實查核')

    def test_party_classification_does_not_use_mac_as_dpp_proxy(self):
        row={'title':'國民黨代表赴北京會見宋濤','summary':'陸委會回應行程。','url':'https://example.org/a','published_at':fetch.stamp(fetch.now()),'source':'測試來源'}
        _pla,visits,_cyber=fetch.make_special([row])
        self.assertEqual(len(visits),1)
        self.assertEqual(visits[0]['party_tags'],['中國國民黨'])

    def test_monthly_military_backfill_keeps_missing_months_missing_and_scopes_separate(self):
        payload=backfill.create_payload()
        self.assertEqual(payload['coverage']['valid_months'],24)
        self.assertEqual(payload['coverage']['complete_months_expected'],59)
        self.assertEqual(payload['coverage']['missing_months'],35)
        self.assertNotIn('daily',payload['data_kind'])
        self.assertIn('official_aggregates',payload)
        self.assertNotIn('ships_sorties',payload['data'][0])

    def test_case_id_merges_same_case_and_keeps_different_case_ids_separate(self):
        a={'id':'a','case_id':'112年度訴字第191號','category':'國安案件','title':'案件新聞稿','summary':'說明','sources':[]}
        b={'id':'b','case_id':'112年度訴字第191號','category':'國安案件','title':'案件一審判決','summary':'後續狀態','sources':[]}
        c={'id':'c','case_id':'113年度訴字第191號','category':'國安案件','title':'案件新聞稿','summary':'另一案','sources':[]}
        self.assertTrue(fetch.same_public_event(a,b));self.assertFalse(fetch.same_public_event(a,c))
        official={'id':'official','title':'臺灣高等法院臺南分院115年度國訴字第1號案件新聞稿','category':'國安案件','summary':'官方一審資料','sources':[]}
        press={'id':'press','title':'115 年度國訴字第 1 號被告國安案件宣判','category':'國安案件','summary':'媒體報導','sources':[]}
        self.assertEqual(fetch.extract_case_id(official['title']),'115年度國訴字第1號')
        self.assertTrue(fetch.same_public_event(official,press))

    def test_official_records_are_normalized_before_special_database_merge(self):
        raw={'id':'official-1','title':'海巡公開事件','summary':'官方公告內容','url':'https://www.cga.gov.tw/a','source':'海巡署','record_type':'maritime','official_record':True,'event_date':'2026-12-01'}
        unified=fetch.build_unified_events([raw])
        self.assertEqual(len(unified),1)
        self.assertEqual(unified[0]['category'],'海域安全')
        self.assertTrue(unified[0]['sources'])
        fetch.validate_data_rows('maritime.json',unified)

    def test_historical_case_register_is_not_cut_to_recent_30_days(self):
        old={'id':'old-case','case_id':'109年度訴字第772號','title':'舊案','category':'國安案件','published_at':'2021-05-11','sources':[],'first_seen_at':'2021-05-11'}
        self.assertEqual(fetch.merge_event_records([old],[],keep_history=True)[0]['id'],'old-case')
        self.assertEqual(fetch.merge_event_records([old],[]),[])

    def test_page_generator_escapes_untrusted_event_text_and_persists_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory);(root/'data').mkdir();build.ROOT=root
            rows=[{'id':'evt_safe','title':'<script>alert(1)</script>','category':'公開事件','summary':'測試內容','sources':[{'name':'原始來源','url':'https://example.org/source'}],'evidence_level':'C','verification_status':'待查證','attribution_status':'未確認','judicial_status':'未提供'}]
            build.event_page(rows[0]);page=(root/'events/evt_safe/index.html').read_text()
            self.assertNotIn('<script>alert(1)</script>',page)
            self.assertIn('&lt;script&gt;',page)
            self.assertIn('https://example.org/source',page)
            self.assertIn('<base href="../../">',page)

    def test_generated_page_assets_resolve_from_project_root(self):
        root_page=build.wrapper('測試','摘要','內容',build.BASE+'economy.html')
        nested_page=build.wrapper('測試','摘要','內容',build.BASE+'reports/daily/2026-12-03.html')
        self.assertIn('<base href="./">',root_page)
        self.assertIn('<base href="../../">',nested_page)
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">',nested_page)
        self.assertIn('<script defer src="assets/qrcode.min.js">',nested_page)
        self.assertNotIn('href="../../manifest.webmanifest"',nested_page)
        self.assertNotIn('<base href="https://',root_page)

    def test_csv_formula_guard_remains_present(self):
        source=(ROOT/'app.js').read_text()
        self.assertIn("^[\\u0000-\\u0020]*[=+\\-@]",source)

if __name__=='__main__':unittest.main()
