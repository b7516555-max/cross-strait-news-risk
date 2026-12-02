#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公開資訊摘要管線：更新新聞、軍事動態、政治人物赴中與資安/認知作戰資料。"""
import datetime as dt
import email.utils
import html
import json
import hashlib
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://b7516555-max.github.io/cross-strait-news-risk/"
PLACEHOLDER = "https://placehold.co/800x450/e8eef2/526575?text=News"
MAX_AGE = dt.timedelta(days=30)
MAX_ITEMS = 200
NEWS_FEEDS = [
    ("中央社", "https://feeds.feedburner.com/rsscna/mainland", "news"),
    ("中央社", "https://feeds.feedburner.com/rsscna/politics", "news"),
    ("公視新聞網", "https://news.pts.org.tw/xml/newsfeed.xml", "news"),
    ("自由時報", "https://news.ltn.com.tw/rss/all.xml", "news"),
    ("中央社影音", "https://www.youtube.com/feeds/videos.xml?channel_id=UC7ymKGCl6EVLh7z6sq7TBZA", "video"),
]
GOOGLE_NEWS_QUERIES = [
    ("兩岸新聞搜尋", '赴中 OR 赴陸 OR 旅遊警示 OR 中國海關 OR 手機檢查 OR 統戰 OR 台商 OR 紅色滲透'),
    ("政治人物赴中搜尋", '(立委 OR 議員 OR 縣市長 OR 黨主席 OR 秘書長 OR 訪問團 OR 政黨) (赴中 OR 赴陸 OR 訪問北京 OR 國台辦 OR 海峽論壇 OR 雙城論壇 OR 兩岸交流)'),
    ("資安與認知作戰搜尋", '認知作戰 OR 網路攻擊 OR 網軍 OR 假訊息 OR 錯假訊息 OR 資安威脅 OR 駭客攻擊 OR 境外勢力操弄 OR 資訊戰 OR AI深偽'),
    ("國防動態搜尋", 'site:mnd.gov.tw 共機 共艦 臺海周邊海空域動態'),
    ("陸委會新聞稿搜尋", 'site:mac.gov.tw/news.aspx 兩岸 新聞稿'),
    ("國家資通安全研究院搜尋", 'site:nics.nat.gov.tw 資安威脅 網路攻擊'),
    ("調查局公開資訊搜尋", 'site:調查局.gov.tw 認知作戰 假訊息 資安'),
    ("國安局公開資訊搜尋", 'site:nsb.gov.tw 資訊戰 境外勢力'),
    ("台灣事實查核中心搜尋", 'site:tfc-taiwan.org.tw 假訊息 查核'),
    ("MyGoPen查核搜尋", 'site:mygopen.com 假訊息 查核'),
]
KEYWORDS = {
 "旅遊與出差風險": ["赴中", "赴陸", "旅遊警示", "盤查", "留置", "海關", "邊境", "手機檢查", "失聯", "台胞證", "安全提醒"],
 "統戰與政策動態": ["統戰", "惠台", "反間諜法", "懲獨", "國台辦", "軍演", "灰色地帶", "交流團", "落地招待", "共機", "共艦", "臺海周邊", "海空域動態"],
 "經商與就業實況": ["台商", "撤資", "中國經濟", "失業率", "外資", "台幹", "供應鏈移轉", "稅務稽查", "欠薪"],
 "外部影響與國安議題": ["紅色滲透", "中共介選", "境外勢力操弄", "境外勢力介入", "境外勢力", "反滲透法", "中資滲透", "中共統戰", "中共干預選舉", "中國介選", "AI深偽", "認知作戰"],
}
POLITICIAN = ["立委", "議員", "縣市長", "縣長", "市長", "黨主席", "秘書長", "訪問團", "政黨", "陳玉珍", "張榮恭", "朱立倫", "傅崐萁", "夏立言", "連勝文", "馬英九", "蔣萬安", "盧秀燕", "侯友宜", "柯文哲", "黃國昌", "黃珊珊", "陳昭姿", "賴清德", "鄭文燦", "陳其邁", "蔡英文"]
VISIT = ["赴中", "赴陸", "赴中國", "訪問北京", "國台辦", "海峽論壇", "雙城論壇", "兩岸交流"]
VISIT_ACTIONS = ["赴中", "赴陸", "赴中國", "訪問北京", "到北京", "前往北京", "赴京", "赴中交流", "赴陸交流", "參訪", "會見", "會晤", "會面", "出席海峽論壇", "參加海峽論壇", "雙城論壇"]
VISIT_TARGETS = ["中國", "北京", "國台辦", "宋濤", "海峽論壇", "雙城論壇", "中方"]
TAIWAN_CONTEXT = ["台灣", "臺灣", "我國", "中華民國", "台海", "臺海", "立法院", "總統府", "陸委會", "國防部", "國安局", "資安院", "中選會", "國人", "台中", "中華電信"]
CHINA_CONTEXT = ["赴中", "赴陸", "赴中國", "中國", "中國大陸", "大陸", "中共", "國台辦", "陸委會", "兩岸", "台海", "臺海", "中國海關", "台胞證"]
CYBER = ["認知作戰", "網路攻擊", "網軍", "假訊息", "錯假訊息", "資安威脅", "駭客攻擊", "境外勢力操弄", "資訊戰", "AI深偽"]
PLA = ["共機", "共艦", "海峽中線", "西南空域", "東部空域", "北部空域", "臺海周邊", "台海周邊", "無人機"]
AD = re.compile(r"(廣告|業配|贊助|立即購買|限時優惠|延伸閱讀|更多影音|點我看)")
AD = re.compile(r"(廣告|業配|贊助|立即購買|限時優惠|延伸閱讀|更多影音|點我看)")

def now(): return dt.datetime.now(dt.timezone.utc)
def stamp(v): return v.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
def parse_date(s):
    if not s: return None
    try:
        d = email.utils.parsedate_to_datetime(s)
        if d.tzinfo is None: d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc)
    except Exception:
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
            return d.replace(tzinfo=dt.timezone.utc) if d.tzinfo is None else d.astimezone(dt.timezone.utc)
        except Exception: return None
def local(tag): return tag.split("}")[-1].lower()
def node_text(n): return re.sub(r"\s+", " ", "".join(n.itertext())).strip() if n is not None else ""
def child(n, wanted):
    for c in list(n):
        if local(c.tag) in wanted: return node_text(c)
    return ""
def norm_url(url):
    try:
        p = urllib.parse.urlsplit(url.strip()); q = [(k,v) for k,v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith("utm_") and k.lower() not in ("fbclid","gclid","oc")]
        if p.scheme and p.scheme.lower() not in ("http","https"): return ""
        if not p.netloc: return ""
        return urllib.parse.urlunsplit((p.scheme or "https",p.netloc,p.path,urllib.parse.urlencode(q),""))
    except Exception: return url.strip()
def clean_summary(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or "")); s = AD.sub("", re.sub(r"https?://\S+", "", s)); s = re.sub(r"\s+", " ", s).strip(" |｜-—　")
    # 以 Python Unicode 字元長度控制，保留最多 90 個字元並避免截在標點。
    return (s[:89].rstrip("，、；： 。") + "…") if len(s) > 90 else s

class MetaParser(HTMLParser):
    def __init__(self): super().__init__(); self.image=""; self.description=""; self.p=False; self.buf=[]; self.ps=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag.lower()=="meta":
            k=(a.get("property") or a.get("name") or "").lower()
            if k=="og:image": self.image=a.get("content","")
            if k in ("og:description","description") and not self.description: self.description=a.get("content","")
        if tag.lower()=="p": self.p=True; self.buf=[]
    def handle_data(self,d):
        if self.p:self.buf.append(d)
    def handle_endtag(self,t):
        if t.lower()=="p" and self.p:
            text=" ".join(self.buf).strip()
            if text:self.ps.append(text)
            self.p=False
def page_meta(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PublicNewsDigest/1.0)"})
    with urllib.request.urlopen(req,timeout=5) as r:
        p=MetaParser();p.feed(r.read(350000).decode("utf-8","replace"));return p.image,p.description or (p.ps[0] if p.ps else "")

def parse_feed(body, source, media):
    root=ET.fromstring(body); rows=[]
    for n in root.iter():
        if local(n.tag) not in ("item","entry"):continue
        title=child(n,{"title"}); link=child(n,{"link"})
        if not link:
            for c in n:
                if local(c.tag)=="link":link=c.attrib.get("href","");break
        vid=child(n,{"videoid"})
        if not link and vid:link="https://www.youtube.com/watch?v="+vid
        if not title or not link:continue
        date=child(n,{"pubdate","published","updated","date"}); image=""
        for c in n.iter():
            if local(c.tag) in ("content","thumbnail","enclosure"):
                candidate=c.attrib.get("url") or c.attrib.get("href","")
                if candidate and (local(c.tag)!="content" or c.attrib.get("medium")=="image" or "image" in c.attrib.get("type","")):image=candidate;break
        video=media=="video" or bool(vid) or "youtube.com/watch" in link
        if video and vid and not image:image="https://i.ytimg.com/vi/"+vid+"/hqdefault.jpg"
        normalized=norm_url(link)
        if not normalized:continue
        source_node=next((c for c in list(n) if local(c.tag)=="source"),None)
        actual_source=node_text(source_node) if source_node is not None else source
        publisher_url=norm_url(source_node.attrib.get("url","")) if source_node is not None else ""
        link_kind="aggregator" if urllib.parse.urlsplit(normalized).netloc.lower().endswith("news.google.com") else "direct"
        rows.append({"title":title,"url":normalized,"published_at":stamp(parse_date(date) or now()),"source":actual_source,"publisher_url":publisher_url,"link_kind":link_kind,"summary":clean_summary(child(n,{"description","summary","content"})),"thumbnail_url":image,"media_type":"video" if video else "news"})
    return rows

def fetch_all():
    records = []
    successful = 0
    failures = []
    sources = list(NEWS_FEEDS)
    for label, query in GOOGLE_NEWS_QUERIES:
        url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(query) + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        sources.append((label, url, "news"))
    for source, url, kind in sources:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; PublicNewsDigest/1.0)"})
            with urllib.request.urlopen(request, timeout=12) as response:
                parsed = parse_feed(response.read(), source, kind)
            records.extend(parsed)
            successful += 1
            print("FEED_OK:", source, "items:", len(parsed))
        except Exception as error:
            failures.append(source + ": " + type(error).__name__)
            print("FEED_ERROR:", source, type(error).__name__, str(error)[:160])
    return records, successful, len(sources), failures

def has_any(text, words):
    text = (text or "").casefold()
    return any(word.casefold() in text for word in words)

def is_actual_contact(text):
    """只納入台灣政治人物實際赴中國、在中國參訪或會見的報導。"""
    text = text or ""
    # 來台行程、預計接待中國訪團不算台灣人物赴中接觸。
    if re.search(r"(?:來台|來臺|訪台|訪臺|赴台|赴臺|到台灣|到臺灣)", text) and not re.search(r"(?:赴中|赴陸|赴中國|訪問北京|前往北京|赴京|到北京)", text):
        return False
    if re.search(r"(?:未|沒有|並未|不會|尚未)\s*(?:赴中|赴陸|赴中國|訪問北京|到北京|會見|會晤|參訪)", text):
        return False
    has_outbound = has_any(text, ["赴中", "赴陸", "赴中國", "訪問北京", "前往北京", "赴京", "到北京"])
    has_activity = has_any(text, ["參訪", "會見", "面見", "見", "會宋濤", "會國台辦", "會晤", "會面", "論壇", "交流團", "出席"])
    return has_outbound and has_activity and has_any(text, VISIT_TARGETS)

def classify(text):
    """先辨識兩岸實質情境，再分類；避免把其他國家的旅遊或資安新聞納入。"""
    text = text or ""
    if has_any(text, POLITICIAN) and is_actual_contact(text):
        return "政黨與赴中公開接觸"
    cyber_match = has_any(text, CYBER)
    taiwan_related = has_any(text, TAIWAN_CONTEXT)
    china_related = has_any(text, CHINA_CONTEXT)
    influence_match = has_any(text, KEYWORDS["外部影響與國安議題"])
    if influence_match and (taiwan_related or china_related):
        return "外部影響與國安議題"
    if cyber_match and taiwan_related:
        return "外部影響與國安議題"
    # 「赴中」也可能是台灣地名「赴中彰」等字串的一部分，先排除中文地名誤判。
    if re.search(r"赴中(?:彰|華|醫|山|原|正|投|興|科|區)", text):
        return ""
    if has_any(text, KEYWORDS["旅遊與出差風險"]):
        # 本平台聚焦台灣民眾赴中脈絡；避免把其他國家旅遊、外國政治人物訪中等新聞混入。
        if china_related and taiwan_related:
            return "旅遊與出差風險"
        return ""
    if has_any(text, KEYWORDS["經商與就業實況"]):
        if china_related or has_any(text, ["台商赴中", "在陸台商", "中國經濟", "中國失業率", "大陸台商"]):
            return "經商與就業實況"
        return ""
    if has_any(text, KEYWORDS["統戰與政策動態"]):
        if china_related or has_any(text, ["共機", "共艦", "中共", "國台辦", "兩岸", "統戰"]):
            return "統戰與政策動態"
    return ""

def load_json(name):
    try:return json.loads((ROOT/"data"/name).read_text(encoding="utf-8")).get("data",[])
    except Exception:return []
def party_label(text):
    for name,label in (("國民黨","#國民黨"),("中國國民黨","#國民黨"),("民眾黨","#民眾黨"),("台灣民眾黨","#民眾黨"),("民進黨","#民進黨"),("民主進步黨","#民進黨")):
        if name in text:return label
    return "#無黨籍/其他"
def visit_label(text):
    for key,label in (("海峽論壇","#論壇交流"),("雙城論壇","#論壇交流"),("論壇","#論壇交流"),("會見","#官方會見"),("國台辦","#官方會見"),("參訪","#地方參訪"),("地方","#地方參訪")):
        if key in text:return label
    return "#交流行程"
def infer_event_id(row):
    """以事件發生日與標題主要當事人合併多家媒體的同一事件。"""
    title = row.get("title", "")
    text = title + " " + row.get("summary", "")
    known_people = ["陳玉珍", "張榮恭", "朱立倫", "傅崐萁", "夏立言", "連勝文", "馬英九", "蔣萬安", "盧秀燕", "侯友宜", "柯文哲", "黃國昌", "黃珊珊", "陳昭姿", "賴清德", "鄭文燦", "陳其邁", "蔡英文"]
    person = next((name for name in known_people if name in title), "")
    published = parse_date(row.get("published_at")) or now()
    date_match = re.search(r"(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日", text)
    if date_match:
        year = int(date_match.group(1) or published.year)
        month, day = int(date_match.group(2)), int(date_match.group(3))
        if not date_match.group(1) and month > published.month + 1:
            year -= 1
        event_date = "%04d-%02d-%02d" % (year, month, day)
    else:
        event_date = published.strftime("%Y-%m-%d")
    if person:
        identity = event_date + "|" + person
    else:
        normalized_title = re.sub(r"[\W_]+", "", title.casefold())
        identity = event_date + "|" + normalized_title[:120]
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]

def make_special(records):
    pla = []
    politicians = []
    cyber = []
    party_words = {
        "中國國民黨": ["中國國民黨", "國民黨", "陳玉珍", "張榮恭", "朱立倫", "傅崐萁", "夏立言", "連勝文", "馬英九", "蔣萬安", "盧秀燕", "侯友宜"],
        "台灣民眾黨": ["台灣民眾黨", "民眾黨", "柯文哲", "黃國昌", "黃珊珊", "陳昭姿"],
        "民主進步黨": ["民主進步黨", "民進黨", "賴清德", "鄭文燦", "陳其邁", "蔡英文"],
    }
    for row in records:
        text = row.get("title", "") + " " + row.get("summary", "")
        title = row.get("title", "")
        if any(keyword in text for keyword in PLA):
            indicators = {"aircraft": None, "median_line_or_adiz": None, "ships": None}
            match = re.search(r"共機\s*(\d+)\s*架次", text)
            indicators["aircraft"] = int(match.group(1)) if match else None
            match = re.search(r"(?:逾越|越過|進入|逾中線).*?(\d+)\s*(?:架次|架)", text)
            indicators["median_line_or_adiz"] = int(match.group(1)) if match else None
            match = re.search(r"共艦\s*(\d+)\s*(?:艘|艘次)", text)
            indicators["ships"] = int(match.group(1)) if match else None
            row["indicators"] = indicators
            row["activity_areas"] = [keyword for keyword in PLA if keyword in text]
            response = [item for item in ("任務機", "艦及岸置飛彈系統嚴密監控與應處", "廣播驅離", "防空飛彈追監", "嚴密監控與應處") if item in text]
            row["response_summary"] = "、".join(response) or "原始報導未提供明確應處文字"
            row["classification_note"] = "數字與活動標籤由公開標題／摘要擷取；請以原始公告為準。"
            pla.append(row)

        if has_any(text, POLITICIAN) and is_actual_contact(text):
            # 以標題中的實際赴中行程主體判定政黨；批評或回應方不因出現在同一標題而被計入。
            action = r"(?:赴中|赴陸|赴中國|訪問北京|前往北京|赴京|到北京|參訪|會見|會晤|會面|出席)"
            tags = []
            actor_groups = {
                "中國國民黨": ["陳玉珍", "張榮恭", "朱立倫", "傅崐萁", "夏立言", "連勝文", "馬英九", "蔣萬安", "盧秀燕", "侯友宜"],
                "台灣民眾黨": ["柯文哲", "黃國昌", "黃珊珊", "陳昭姿"],
                "民主進步黨": ["賴清德", "鄭文燦", "陳其邁", "蔡英文"],
            }
            for party, people in actor_groups.items():
                if any(re.search(re.escape(person) + r".{0,18}" + action, title) or re.search(action + r".{0,18}" + re.escape(person), title) for person in people):
                    tags.append(party)
            for party, aliases in (("中國國民黨", ["國民黨", "中國國民黨", "藍營"]), ("台灣民眾黨", ["民眾黨", "台灣民眾黨", "白營"]), ("民主進步黨", ["民進黨", "民主進步黨", "綠營"])):
                if any(re.search(re.escape(alias) + r".{0,14}" + action, title) for alias in aliases):
                    if party not in tags:
                        tags.append(party)
            if not tags:
                tags = ["無黨籍／地方團體／未能判定"]
            row["party_tags"] = tags
            row["party_tag"] = "#" + tags[0]
            row["itinerary_tag"] = visit_label(text)
            row["event_id"] = infer_event_id(row)
            row["classification_note"] = "公開報導的自動辨識結果；政黨標籤依標題線索，不代表立場或法律認定。"
            politicians.append(row)

        # 資安／錯假訊息專區只收台灣脈絡或具體外部影響脈絡，排除無關國際資安新聞。
        source = row.get("source", "")
        trusted_factcheck = any(name in source for name in ("台灣事實查核中心", "MyGoPen", "資安院", "國安局", "調查局"))
        taiwan_scope = has_any(text, TAIWAN_CONTEXT) or trusted_factcheck
        foreign_influence_scope = has_any(text, ["中共介選", "境外勢力操弄", "境外勢力介入", "中共統戰", "紅色滲透"])
        if has_any(text, CYBER) and (taiwan_scope or foreign_influence_scope):
            row["risk_type"] = "網路資安攻擊" if has_any(text, ["駭客", "網路攻擊", "DDoS", "資安威脅", "入侵"]) else "認知作戰與錯假訊息"
            row["classification_note"] = "自動依標題／摘要關鍵字分類；未具體標示來源歸因時，不代表已確認行為者。"
            cyber.append(row)
    unique_visits = {}
    for row in politicians:
        key = row.get("event_id") or row.get("url")
        prior = unique_visits.get(key)
        if prior is None or (prior.get("link_kind") == "aggregator" and row.get("link_kind") != "aggregator"):
            unique_visits[key] = row
    politicians = sorted(unique_visits.values(), key=lambda row: parse_date(row.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc), reverse=True)
    for row in politicians:
        row["report_count"] = sum(1 for candidate in records if candidate.get("event_id") == row.get("event_id"))
    return pla[:MAX_ITEMS], politicians[:MAX_ITEMS], cyber[:MAX_ITEMS]

def party_counts(visits):
    labels = ["中國國民黨", "台灣民眾黨", "民主進步黨", "無黨籍／地方團體／未能判定"]
    result = []
    for party in labels:
        grouped = {}
        matching = [row for row in visits if party in row.get("party_tags", [])]
        for row in matching:
            event_id = row.get("event_id") or row.get("url")
            previous = grouped.get(event_id)
            # 若同一事件同時有媒體原文與 Google News 聚合連結，優先保留媒體原文。
            if previous is None or (previous.get("link_kind") == "aggregator" and row.get("link_kind") != "aggregator"):
                grouped[event_id] = row
        unique_events = list(grouped.values())
        unique_events.sort(key=lambda row: parse_date(row.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc), reverse=True)
        events = [{"event_id": row.get("event_id"), "date": row.get("published_at"), "title": row.get("title"), "summary": row.get("summary"), "itinerary_tag": row.get("itinerary_tag"), "source": row.get("source"), "url": row.get("url"), "link_kind": row.get("link_kind"), "report_count": sum(1 for item in matching if item.get("event_id") == row.get("event_id"))} for row in unique_events]
        result.append({"party": party, "count": len(unique_events), "events": events, "latest_events": events[:5]})
    return result
def merge_records(old, new, successful):
    # 來源全部失敗時保留舊資料；若舊資料為空，另外在 Actions 摘要明示資料為空，絕不宣稱正常。
    if successful == 0 or not new:
        new = []
    by = {norm_url(row.get("url", "")): row for row in old if row.get("url")}
    fetched = stamp(now())
    for row in new:
        previous = by.get(row["url"])
        row["fetched_at"] = previous.get("fetched_at", fetched) if previous else fetched
        if previous:
            row["summary"] = row.get("summary") or previous.get("summary", "")
            row["thumbnail_url"] = row.get("thumbnail_url") or previous.get("thumbnail_url", "")
            row["publisher_url"] = row.get("publisher_url") or previous.get("publisher_url", "")
        by[row["url"]] = row
    cutoff = now() - MAX_AGE
    rows = []
    enrichment_attempts = 0
    for row in by.values():
        published = parse_date(row.get("published_at")) or parse_date(row.get("fetched_at"))
        if not published or published < cutoff:
            continue
        # 對舊資料也重新分類，讓規則修正能在下一輪自動清理誤標。
        row["category"] = classify(row.get("title", "") + " " + row.get("summary", ""))
        if not row["category"]:
            continue
        row["thumbnail_url"] = row.get("thumbnail_url") or PLACEHOLDER
        last_enriched = parse_date(row.get("last_enriched_at"))
        if (not row.get("summary") or row["thumbnail_url"] == PLACEHOLDER) and (not last_enriched or now() - last_enriched > dt.timedelta(hours=24)) and enrichment_attempts < 12:
            enrichment_attempts += 1
            try:
                image, description = page_meta(row["url"])
                if row["thumbnail_url"] == PLACEHOLDER and image:
                    row["thumbnail_url"] = image
                if not row.get("summary"):
                    row["summary"] = clean_summary(description)
            except Exception:
                pass
            row["last_enriched_at"] = stamp(now())
        rows.append(row)
    rows.sort(key=lambda row: parse_date(row.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc), reverse=True)
    return rows[:MAX_ITEMS]
def write_actions_summary(successful, total, failures, fetched_count, retained_count, party_rows):
    """把抓取健康度寫入 Actions Summary，讓排程正常與資料有更新分開可查。"""
    lines = [
        "## 公開資訊抓取狀態",
        "",
        "- 執行時間（UTC）：" + stamp(now()),
        "- RSS 成功來源：" + str(successful) + " / " + str(total),
        "- 本輪讀取項目：" + str(fetched_count),
        "- 保留新聞資料：" + str(retained_count),
        "- 可辨識政黨公開接觸事件：" + str(sum(item.get("count", 0) for item in party_rows)),
    ]
    if successful == 0:
        lines.extend(["", "> **警示：所有來源都無法連線。已保留可用的舊資料；若目前沒有舊資料，請先檢查來源連線與抓取日誌。**"])
    elif retained_count == 0:
        lines.extend(["", "> **警示：來源有回應，但資料庫仍為 0 則。請檢視搜尋條件、日期解析與分類規則。**"])
    if failures:
        lines.extend(["", "### 失敗來源"])
        lines.extend(["- " + item for item in failures])
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write("\n".join(lines) + "\n")
    print("FEED_HEALTH:", successful, "/", total, "fetched:", fetched_count, "retained:", retained_count)

def write_data(name, rows, updated):
    path = ROOT / "data" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"status": "success", "updated_at": updated, "data": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def esc(s):return html.escape(str(s or ""),quote=True)
def card(x):
    d=parse_date(x.get("published_at")) or now(); d=d.astimezone(dt.timezone(dt.timedelta(hours=8)))
    when=d.strftime("%Y/%m/%d %H:%M"); video=x.get("media_type")=="video"
    extra=""
    if x.get("party_tag"):extra+=f'<span class="tag">{esc(x["party_tag"])}</span>'
    if x.get("itinerary_tag"):extra+=f'<span class="tag">{esc(x["itinerary_tag"])}</span>'
    if x.get("risk_type"):extra+=f'<span class="tag">{esc(x["risk_type"])}</span>'
    image=x.get("thumbnail_url") or PLACEHOLDER;link=x.get("url","")
    video_id=re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})",link) if video else None
    preview=f'<button class="video-preview" type="button" data-video="{video_id.group(1)}" aria-label="播放影音預覽">▶</button>' if video_id else ""
    return f'<article class="card" data-category="{esc(x.get("category"))}" data-search="{esc(x.get("title","")+" "+x.get("source", ""))}"><div class="badges"><span class="media-tag">{"影音" if video else "新聞"}</span><span class="tag">{esc(x.get("category"))}</span>{extra}</div><div class="imagebox"><img src="{esc(image)}" alt="" loading="lazy">{preview}</div><div class="body"><h3 class="title"><a href="{esc(link)}" target="_blank" rel="noopener noreferrer">{esc(x.get("title"))}</a></h3><p class="summary">{esc(x.get("summary"))}</p><div class="foot"><span>{esc(x.get("source"))}</span><time datetime="{esc(x.get("published_at"))}">{when}</time></div><a class="read" href="{esc(link)}" target="_blank" rel="noopener noreferrer">閱讀原始報導 ↗</a></div></article>'
def section_markup(title,rows,section_id):
    limit=30 if section_id=="news-list" else 15
    return f'<section class="panel" id="{section_id}"><h2>{title}</h2><div class="grid">'+("\n".join(card(x) for x in rows[:limit]) or '<p class="empty">目前沒有可列出的公開報導。</p>')+'</div></section>'


def recent_public_items(news, days=7):
    cutoff=now()-dt.timedelta(days=days)
    rows=[]
    for item in news:
        published=parse_date(item.get("published_at")) or parse_date(item.get("fetched_at"))
        if published and cutoff <= published <= now():
            rows.append(item)
    rows.sort(key=lambda x:parse_date(x.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return rows

def render_weekly_summary(news):
    recent=recent_public_items(news)
    categories={}
    for item in recent:
        category=item.get("category") or "其他公開報導"
        categories[category]=categories.get(category,0)+1
    top=sorted(categories.items(),key=lambda x:(-x[1],x[0]))[:3]
    breakdown="、".join(f"{esc(name)} {count} 則" for name,count in top)
    summary=f'近 7 日共收錄 <strong>{len(recent)}</strong> 則公開報導。'
    if breakdown: summary+=f'較多分類：{breakdown}。'
    summary+='<span class="digest-caveat">收錄數只反映本站已取得的公開報導，不代表事件總量。</span>'
    cards=[]
    for item in recent[:5]:
        cards.append(
            f'<article class="digest-item"><span class="tag">{esc(item.get("category") or "公開報導")}</span>'
            f'<a href="{esc(item.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(item.get("title"))}</a>'
            f'<small>{esc(item.get("source") or "來源未提供")} · {esc((item.get("published_at") or "")[:10])}</small></article>'
        )
    return summary, "".join(cards) or '<p class="empty">近 7 日目前沒有可列出的報導；這不代表沒有相關事件。</p>'

def render_timeline(news):
    keywords=("赴中","赴陸","盤查","留置","海關","統戰","軍演","共機","共艦","海峽論壇","國台辦","紅色滲透","認知作戰","網路攻擊","假訊息","台商","撤資","國安法","政策")
    rows=[x for x in recent_public_items(news) if any(k in (x.get("title","")+" "+x.get("summary","")) for k in keywords)]
    items=[]
    for item in rows[:8]:
        when=(item.get("published_at") or "")[:10]
        items.append(
            f'<article class="timeline-item"><div class="event-meta">{esc(when)} · {esc(item.get("source") or "來源未提供")} · {esc(item.get("category") or "公開報導")}</div>'
            f'<h3>{esc(item.get("title"))}</h3><p>{esc(item.get("summary") or "來源未提供摘要。")}</p>'
            f'<a href="{esc(item.get("url"))}" target="_blank" rel="noopener noreferrer">查看原始來源 ↗</a></article>'
        )
    return "".join(items) or '<p class="empty">近 7 日沒有符合脈絡關鍵字的報導；請至最新彙整瀏覽其他資料。</p>'

def render_site(news,pla,visits,cyber,updated):
    p=ROOT/"index.html";s=p.read_text(encoding="utf-8")
    weekly_summary,weekly_cards=render_weekly_summary(news)
    s=re.sub(r"<!-- WEEKLY_SUMMARY_START -->.*?<!-- WEEKLY_SUMMARY_END -->", "<!-- WEEKLY_SUMMARY_START -->"+weekly_summary+"<!-- WEEKLY_SUMMARY_END -->", s, flags=re.S)
    s=re.sub(r"<!-- WEEKLY_HIGHLIGHTS_START -->.*?<!-- WEEKLY_HIGHLIGHTS_END -->", "<!-- WEEKLY_HIGHLIGHTS_START -->"+weekly_cards+"<!-- WEEKLY_HIGHLIGHTS_END -->", s, flags=re.S)
    timeline_html=render_timeline(news)
    s=re.sub(r"<!-- TIMELINE_START -->.*?<!-- TIMELINE_END -->", "<!-- TIMELINE_START -->"+timeline_html+"<!-- TIMELINE_END -->", s, flags=re.S)
    sections=section_markup("最新彙整",news,"news-list")+section_markup("共機擾台動態專區",pla,"pla-news")+section_markup("台灣政治人物赴中訊息專區",visits,"visit-news")+section_markup("網路攻擊與認知作戰專區",cyber,"cyber-news")
    s=re.sub(r"<!-- GENERATED_SECTIONS_START -->.*?<!-- GENERATED_SECTIONS_END -->", "<!-- GENERATED_SECTIONS_START -->\n"+sections+"\n<!-- GENERATED_SECTIONS_END -->",s,flags=re.S)
    latest=pla[0] if pla else {}; nums=latest.get("indicators",{})
    dashboard=(f'<div class="stat-grid"><div class="stat"><small>最新統計日期</small><strong>{esc((latest.get("published_at","") or "未提供")[:10])}</strong></div><div class="stat"><small>偵獲共機架次</small><strong>{esc(nums.get("aircraft") if nums.get("aircraft") is not None else "未提供")}</strong></div><div class="stat"><small>逾越中線／進防空識別區</small><strong>{esc(nums.get("median_line_or_adiz") if nums.get("median_line_or_adiz") is not None else "未提供")}</strong></div><div class="stat"><small>共艦艘次</small><strong>{esc(nums.get("ships") if nums.get("ships") is not None else "未提供")}</strong></div></div><p>此看板僅轉錄公開報導文字中的數字；「未提供」表示來源沒有可確認的數字，不代表零架次。</p><p>主要活動空域：{esc("、".join(latest.get("activity_areas",[])) or "來源未明確列出")}。國軍應對：{esc(latest.get("response_summary", "來源未提供"))}</p>')
    s=re.sub(r"<!-- PLA_STATS_START -->.*?<!-- PLA_STATS_END -->", "<!-- PLA_STATS_START -->"+dashboard+"<!-- PLA_STATS_END -->",s,flags=re.S)
    trend=[]
    for row in pla[:7]:
        day=(row.get("published_at","") or "")[:10]
        amount=row.get("indicators",{}).get("aircraft")
        label=(str(amount)+" 架次") if amount is not None else "架次未提供"
        trend.append(f'<p><time datetime="{esc(row.get("published_at"))}">{esc(day)}</time>｜{label}｜{esc(row.get("title"))} <a href="{esc(row.get("url"))}" target="_blank" rel="noopener noreferrer">原始公告</a></p>')
    trend_html='<p>近期活動以公開報導為準。</p>'+''.join(trend) if trend else '<p>目前沒有近 7 日可列出的公告。尚無資料不代表沒有相關活動。</p>'
    s=re.sub(r'<div id="pla-detail">.*?</div>', '<div id="pla-detail">'+trend_html+'</div>',s,count=1,flags=re.S)
    parties=party_counts(visits)
    max_count=max([x["count"] for x in parties]+[1])
    colors={"中國國民黨":"var(--blue)","台灣民眾黨":"var(--teal)","民主進步黨":"var(--green)","無黨籍／地方團體／其他":"var(--gray)","無黨籍／地方團體／未能判定":"var(--gray)"}
    bars=[]
    for entry in parties:
        width=max(3,round(100*entry["count"]/max_count)) if entry["count"] else 0
        bars.append(f'<button type="button" class="bar-row" data-party="{esc(entry["party"])}" aria-pressed="false" style="--party-color:{colors[entry["party"]]}"><span class="bar-name">{esc(entry["party"])}</span><span class="bar-track"><span class="bar-fill" style="width:{width}%"></span></span><span class="bar-count">{entry["count"]} 則</span></button>')
    s=re.sub(r'<div id="party-chart"[^>]*>.*?</div>', '<div id="party-chart" class="bar-chart" aria-label="各政黨公開接觸報導統計">'+''.join(bars)+'</div>',s,count=1,flags=re.S)
    event_items=[]
    for entry in parties:
        for event in entry["events"]:
            when=parse_date(event.get("date")) or now(); when=when.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")
            event_items.append((event.get("date", ""),f'<article class="event-item" data-party="{esc(entry["party"])}"><div class="event-meta">{when} · {esc(event.get("source"))} · {esc(event.get("itinerary_tag"))}</div><h4>{esc(event.get("title"))}</h4><p>{esc(event.get("summary"))}</p><a href="{esc(event.get("url"))}" target="_blank" rel="noopener noreferrer">查看原始報導 ↗</a></article>'))
    event_items.sort(key=lambda pair:pair[0],reverse=True)
    events_html=''.join(x[1] for x in event_items) or '<p class="empty">目前尚無可列出的公開接觸報導。</p>'
    s=re.sub(r'<!-- PARTY_EVENTS_START -->.*?<!-- PARTY_EVENTS_END -->','<!-- PARTY_EVENTS_START -->'+events_html+'<!-- PARTY_EVENTS_END -->',s,flags=re.S)
    schema={"@context":"https://schema.org","@graph":[{"@type":"CollectionPage","url":BASE,"name":"赴中風險與兩岸資訊彙整平台","description":"彙整赴中旅遊警示、中國海關盤查、手機檢查、兩岸統戰、台商風險、紅色滲透與公開安全資訊。","dateModified":updated,"mainEntity":{"@type":"ItemList","itemListElement":[{"@type":"ListItem","position":i+1,"name":x["title"],"url":x["url"]} for i,x in enumerate(news[:30]+pla[:15]+visits[:15]+cyber[:15])]},},{"@type":"FAQPage","mainEntity":[{"@type":"Question","name":"赴中旅遊警示燈號代表什麼？","acceptedAnswer":{"@type":"Answer","text":"請查看外交部與陸委會最新公告的燈號定義及旅遊建議，並於出發前重新確認。"}},{"@type":"Question","name":"遇到邊境或海關盤查該怎麼辦？","acceptedAnswer":{"@type":"Answer","text":"保持冷靜、確認詢問機關並留存必要聯絡資訊；具體權利義務與協助方式請以官方公告為準。"}},{"@type":"Question","name":"赴中期間遇到緊急狀況可以聯絡誰？","acceptedAnswer":{"@type":"Answer","text":"出發前請至陸委會「國人赴陸港澳動態登錄系統」及外交部官方網站確認最新登錄與急難聯絡管道。"}}]}]}
    ld='<script id="generated-jsonld" type="application/ld+json">'+json.dumps(schema,ensure_ascii=False,separators=(",",":"))+'</script>'
    if "<!-- GENERATED_JSONLD -->" in s:s=s.replace("<!-- GENERATED_JSONLD -->",ld)
    else:s=re.sub(r'<script id="generated-jsonld" type="application/ld\+json">.*?</script>',ld,s,count=1,flags=re.S)
    p.write_text(s,encoding="utf-8")
def update_sitemap(updated):
    (ROOT/"sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'+BASE+'</loc><lastmod>'+updated+'</lastmod><changefreq>hourly</changefreq><priority>1.0</priority></url></urlset>\n',encoding="utf-8")

def main():
    new, successful, total, failures = fetch_all()
    updated = stamp(now())
    names = ("news.json", "pla_activity.json", "politicians_visit.json", "cyber_cognitive.json")
    combined = merge_records(load_json(names[0]), new, successful)
    pla, visits, cyber = make_special(combined)
    party_rows = party_counts(visits)
    write_data(names[0], combined, updated)
    write_data(names[1], pla, updated)
    write_data(names[2], visits, updated)
    write_data(names[3], cyber, updated)
    write_data("party_contact.json", party_rows, updated)
    render_site(combined, pla, visits, cyber, updated)
    update_sitemap(updated)
    write_actions_summary(successful, total, failures, len(new), len(combined), party_rows)
    print("NEWS_COUNTS:", "news:", len(combined), "PLA:", len(pla), "visits:", len(visits), "cyber:", len(cyber))

if __name__ == "__main__":
    main()
