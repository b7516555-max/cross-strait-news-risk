#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公開資訊摘要管線：更新新聞、軍事動態、政治人物赴中與資安/認知作戰資料。"""
import datetime as dt
import concurrent.futures
import difflib
import email.utils
import html
import hashlib
import json
import os
import re
import tempfile
import urllib.parse
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://b7516555-max.github.io/cross-strait-news-risk/"
PLACEHOLDER = "assets/news-placeholder.svg?v=20261202-2"
MAX_AGE = dt.timedelta(days=30)
MAX_ITEMS = 200
SOURCE_HEALTH = []
SOURCE_CONFIG_PATH = ROOT / "config" / "sources.json"
def read_source_config():
    """讀取版本控制的公開來源清單；檔案缺失時不猜測來源，使用空清單並記錄錯誤。"""
    try:
        config=json.loads(SOURCE_CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(config,dict) or not isinstance(config.get("sources"),list):raise ValueError("sources must be a list")
        feeds=[];queries=[];timeouts={}
        for item in config["sources"]:
            if not isinstance(item,dict) or not item.get("enabled",True):continue
            if item.get("type")=="rss" and item.get("url"):
                feeds.append((item.get("name") or item.get("id") or "公開來源",item["url"],item.get("media_type","news")))
                timeouts[item.get("name") or item.get("id") or "公開來源"]=max(5,min(10,int(item.get("timeout_seconds",8))))
            elif item.get("type")=="google_news" and item.get("query"):
                queries.append((item.get("name") or item.get("id") or "公開搜尋",item["query"]))
                timeouts[item.get("name") or item.get("id") or "公開搜尋"]=max(5,min(10,int(item.get("timeout_seconds",8))))
        return feeds,queries,timeouts
    except Exception as exc:
        print("Source configuration unavailable:",type(exc).__name__,str(exc)[:160])
        return [],[],{}
NEWS_FEEDS, GOOGLE_NEWS_QUERIES, SOURCE_TIMEOUTS = read_source_config()
KEYWORDS = {
 "旅遊與出差風險": ["赴中", "赴陸", "旅遊警示", "盤查", "留置", "海關", "邊境", "手機檢查", "失聯", "台胞證", "安全提醒"],
 "統戰與政策動態": ["統戰", "惠台", "反間諜法", "懲獨", "國台辦", "軍演", "灰色地帶", "交流團", "落地招待", "認知作戰", "共機", "共艦", "臺海周邊", "海空域動態"],
 "經商與就業實況": ["台商", "撤資", "中國經濟", "失業率", "外資", "台幹", "供應鏈移轉", "稅務稽查", "欠薪"],
 "台灣政黨與紅色滲透": ["紅色滲透", "中共介選", "境外勢力", "反滲透法", "國安法", "中資", "統戰部", "政黨", "立委", "訪問團", "赴中交流", "赴陸交流", "海峽論壇", "秘密接觸", "國民黨", "民眾黨", "民進黨", "藍營", "白營", "綠營", "網路攻擊", "網軍", "假訊息", "錯假訊息", "資安威脅", "駭客攻擊", "資訊戰", "AI深偽"],
}
POLITICIAN = ["立委", "議員", "縣市長", "縣長", "市長", "黨主席", "秘書長", "訪問團", "政黨"]
VISIT = ["赴中", "赴陸", "訪問北京", "國台辦", "海峽論壇", "雙城論壇", "兩岸交流"]
CYBER = ["認知作戰", "網路攻擊", "網軍", "假訊息", "錯假訊息", "資安威脅", "駭客攻擊", "境外勢力操弄", "資訊戰", "AI深偽", "藍色天空1010", "深偽", "Deepfake", "AI變造", "介選"]
PLA = ["共機", "共艦", "海峽中線", "西南空域", "東部空域", "北部空域", "臺海周邊", "台海周邊", "無人機"]
AD = re.compile(r"(廣告|業配|贊助|立即購買|限時優惠|延伸閱讀|更多影音|點我看)")
TFC_BASE = "https://tfc-taiwan.org.tw/"
TFC_FEEDS = [TFC_BASE + "feed/", TFC_BASE + "feed/?post_type=post"]
FACTCHECK_TERMS = ("查核", "謠言", "網傳", "網路流傳", "錯誤", "不實", "假訊息", "錯假訊息", "網軍", "介選", "認知作戰", "事實釐清", "藍色天空1010", "deepfake", "深偽", "AI變造")
# 只收入可明確辨識的政治公眾人物；不以記者、評論員或團體名稱推定人物。
# public_role 是固定計分資格，不代表接觸行為具安全或法律評價。
POLITICIAN_DIRECTORY = [
    ("鄭麗文", "中國國民黨", True), ("朱立倫", "中國國民黨", True), ("傅崐萁", "中國國民黨", True),
    ("夏立言", "中國國民黨", True), ("連勝文", "中國國民黨", True), ("馬英九", "中國國民黨", True),
    ("蔣萬安", "中國國民黨", True), ("盧秀燕", "中國國民黨", True), ("侯友宜", "中國國民黨", True),
    ("柯文哲", "台灣民眾黨", True), ("黃國昌", "台灣民眾黨", True), ("黃珊珊", "台灣民眾黨", True),
    ("陳昭姿", "台灣民眾黨", True), ("賴清德", "民主進步黨", True), ("鄭文燦", "民主進步黨", True),
    ("蕭美琴", "民主進步黨", True), ("陳其邁", "民主進步黨", True), ("林佳龍", "民主進步黨", True),
    ("沈伯洋", "民主進步黨", True), ("陳玉珍", "中國國民黨", True), ("鄭天財", "中國國民黨", True),
    ("張啟楷", "台灣民眾黨", True), ("黃敏惠", "中國國民黨", True), ("柯志恩", "中國國民黨", True),
    ("張榮恭", "中國國民黨", True), ("李乾龍", "中國國民黨", True), ("蔡壁如", "台灣民眾黨", True),
]
FAQ_ITEMS = [
    (
        "去中國或大陸旅遊、出差安全嗎？目前的旅遊警示燈號是什麼？",
        "出發前應查核陸委會及外交部最新旅遊警示分級與適用對象，再搭配本站「赴中行前查核清單」及「近 7 日公開風險報導」評估行程。警示與建議可能更新，請以主管機關最新公告為準。",
    ),
    (
        "遇到中國／大陸海關盤查、留置或檢查手機筆電該怎麼辦？",
        "事前先備份重要資料，只攜帶行程必要的裝置與資料，並確認帳號復原方式及螢幕鎖定。現場保持冷靜，記錄詢問單位、時間與可用聯絡資訊；具體權利義務及處理方式，請依官方最新公告與個案情況確認。",
    ),
    (
        "赴中或赴陸期間遇到緊急狀況或親友失聯可以聯絡誰？",
        "出發前應於陸委會「國人赴陸港澳動態登錄系統」完成登錄，將完整行程與住宿資訊告知可信任親友，並備妥外交部及主管機關最新急難救助聯絡管道。遇到狀況時，依官方最新指引聯繫可提供協助的單位。",
    ),
    (
        "這個網站的共機擾台與政黨赴中統計資料從哪裡來？可信嗎？",
        "資料來自公開 RSS 與政府公開發布資訊，例如國防部公開動態及國內主要媒體報導。自動化程式依網址去重並保留近 30 日紀錄；統計只反映本站已收錄的公開報導，不代表事件總量。每筆資料均附原始來源連結，建議開啟原文查證。",
    ),
]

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
def extract_event_date(text):
    """只抽取明載完整年份的日期，不把報導日推定為事件日。"""
    value=str(text or "")
    match=re.search(r"(?:事件發生(?:於)?|發生(?:於)?|案發(?:於)?|事發(?:於)?|於)\s*(?:民國\s*)?(\d{3,4})[年/.-](\d{1,2})[月/.-](\d{1,2})日?",value)
    if not match:return None
    year,month,day=map(int,match.groups())
    if year<1911:year+=1911
    try:return dt.datetime(year,month,day,tzinfo=dt.timezone.utc).isoformat().replace("+00:00","Z")
    except ValueError:return None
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
    return (s[:89].rstrip("，、；： 。") + "…") if len(s) > 90 else s

class MetaParser(HTMLParser):
    def __init__(self): super().__init__(); self.image=""; self.description=""; self.p=False; self.buf=[]; self.ps=[]; self.title=""; self.in_title=False; self.published_at=""
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag.lower()=="meta":
            k=(a.get("property") or a.get("name") or "").lower()
            if k=="og:image": self.image=a.get("content","")
            if k=="dc.description" or (k in ("og:description","description") and not self.description): self.description=a.get("content","")
            if k=="dc.date" or (k in ("article:published_time","datepublished","date") and not self.published_at):self.published_at=a.get("content","")
        if tag.lower()=="title":self.in_title=True
        if tag.lower()=="p": self.p=True; self.buf=[]
    def handle_data(self,d):
        if self.in_title:self.title+=d
        if self.p:self.buf.append(d)
    def handle_endtag(self,t):
        if t.lower()=="title":self.in_title=False
        if t.lower()=="p" and self.p:
            text=" ".join(self.buf).strip()
            if text:self.ps.append(text)
            self.p=False

def source_failure_status(exc):
    if isinstance(exc,(ET.ParseError,ValueError)):return "parse_failed"
    if isinstance(exc,urllib.error.HTTPError) and exc.code in (404,410):return "service_stopped"
    return "connection_failed"
def page_meta(url):
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PublicNewsDigest/1.0)"})
    with urllib.request.urlopen(req,timeout=8) as r:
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
        actual_source=child(n,{"source"}) or source
        rows.append({"title":title,"url":normalized,"published_at":stamp(parse_date(date) or now()),"source":actual_source,"summary":clean_summary(child(n,{"description","summary","content"})),"thumbnail_url":image,"media_type":"video" if video else "news"})
    return rows

class TFCListingParser(HTMLParser):
    """解析首頁/查核清單中的標題連結；以內部文章連結和查核語彙降低誤收。"""
    def __init__(self):
        super().__init__(); self.heading_depth=0; self.anchor=None; self.links=[]
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs); tag=tag.lower()
        if tag in ("h1","h2","h3","h4"): self.heading_depth+=1
        if tag=="a" and attrs.get("href"):
            self.anchor={"url":urllib.parse.urljoin(TFC_BASE,attrs["href"]),"text":[],"heading":self.heading_depth>0}
    def handle_data(self,data):
        if self.anchor is not None:self.anchor["text"].append(data)
    def handle_endtag(self,tag):
        tag=tag.lower()
        if tag=="a" and self.anchor is not None:
            text=re.sub(r"\s+"," "," ".join(self.anchor["text"])).strip()
            url=self.anchor["url"]
            path=urllib.parse.urlsplit(url).path.strip("/")
            reserved={"","feed","category","tag","author","about","contact","donate","page"}
            if (urllib.parse.urlsplit(url).hostname or "").endswith("tfc-taiwan.org.tw") and len(path.split("/"))>=1 and path.split("/")[0] not in reserved and len(text)>=8 and (self.anchor["heading"] or any(k.lower() in text.lower() for k in FACTCHECK_TERMS)):
                self.links.append({"title":text,"url":url})
            self.anchor=None
        if tag in ("h1","h2","h3","h4"): self.heading_depth=max(0,self.heading_depth-1)

class TFCArticleParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.meta={}; self.title=""; self.in_title=False; self.in_heading=False; self.in_p=False; self.buf=[]; self.paragraphs=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs); tag=tag.lower()
        if tag=="meta":
            key=(a.get("property") or a.get("name") or "").lower()
            if key in ("og:title","og:description","description","article:published_time","og:image"):
                self.meta.setdefault(key,a.get("content",""))
        if tag=="title":self.in_title=True
        if tag in ("h1","h2"):self.in_heading=True
        if tag=="p":self.in_p=True;self.buf=[]
    def handle_data(self,data):
        if self.in_title:self.title+=data
        if self.in_heading:self.title+=data
        if self.in_p:self.buf.append(data)
    def handle_endtag(self,tag):
        tag=tag.lower()
        if tag=="title":self.in_title=False
        if tag in ("h1","h2"):self.in_heading=False
        if tag=="p" and self.in_p:
            text=re.sub(r"\s+"," "," ".join(self.buf)).strip()
            if text:self.paragraphs.append(text)
            self.in_p=False

def fetch_url(url, timeout=8):
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PublicNewsDigest/1.0)"})
    with urllib.request.urlopen(req,timeout=timeout) as response:
        return response.read(1_500_000).decode("utf-8","replace")

def fetch_official_records():
    """定期重新讀取明確列入來源設定的司法／海巡公開頁面。"""
    path=ROOT/"config"/"official_records.json"
    try:config=json.loads(path.read_text(encoding="utf-8"));records=config.get("records",[])
    except Exception as exc:
        SOURCE_HEALTH.append({"source":"官方案件來源設定","url":"","checked_at":stamp(now()),"status":"parse_failed","error":type(exc).__name__});return []
    output=[]
    for item in records:
        if not item.get("enabled",True):continue
        url=norm_url(item.get("url",""));name=item.get("source","官方來源")
        try:
            body=fetch_url(url,timeout=8);parser=MetaParser();parser.feed(body)
            title=html.unescape(parser.title).strip()
            if not title:raise ValueError("官方頁面沒有標題")
            # 官方案件頁面的前段可能先出現導覽或摘要標題；保留完整內文供事件分類，
            # 並優先用正文摘要，避免只把標題當成案件說明。
            page_text=" ".join(parser.ps)
            # 海巡署部分頁面以 Dublin Core meta 提供正文，未使用一般 <p> 段落。
            description=clean_summary(parser.description)
            summary=description if len(parser.description)>150 else clean_summary(page_text or parser.description)
            if not summary:summary=clean_summary("官方公開頁面已更新，請開啟原始資料查閱完整內容與程序狀態。")
            publication=parse_date(parser.published_at)
            if not publication:
                date_match=re.search(r"(?:更新|發布|刊登)日期?\s*[:：]?\s*(\d{4})[/.年-](\d{1,2})[/.月-](\d{1,2})",page_text)
                if date_match:
                    try:publication=dt.datetime(*map(int,date_match.groups()),tzinfo=dt.timezone.utc)
                    except ValueError:publication=None
            output.append({"title":title,"summary":summary,"url":url,"source":name,"published_at":stamp(publication) if publication else None,"event_date":extract_event_date(page_text),"fetched_at":stamp(now()),"thumbnail_url":parser.image or PLACEHOLDER,"official_record":True,"record_type":item.get("category")})
            SOURCE_HEALTH.append({"source":name,"url":url,"checked_at":stamp(now()),"status":"success","records":1})
        except Exception as exc:
            SOURCE_HEALTH.append({"source":name,"url":url,"checked_at":stamp(now()),"status":source_failure_status(exc),"error":type(exc).__name__})
            print("Official record unavailable; existing records remain:",name,type(exc).__name__)
    return output

def extract_claim(text,title):
    plain=re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",text or ""))).strip()
    patterns=(r"(?:網傳說法|網傳|網路流傳|社群流傳|謠言|傳言|網路謠傳)[：:，, ]*([^。！？\n]{8,120})",r"(?:聲稱|宣稱)[：:，, ]*([^。！？\n]{8,100})")
    for pattern in patterns:
        match=re.search(pattern,plain)
        if match:return match.group(1).strip("「」『』\"' ")[:120]
    return ""

def verdict_from_text(text,title=""):
    text=text or ""
    # 先依判定標籤上下文擷取，避免「查核中心」被誤認為「查核中」。
    match=re.search(r"(?:查核結果|查核判定|判定|結果)[：:為是\s]{0,4}(部分錯誤|事實釐清|證據不足|查核中|錯誤|正確|部分屬實|真實)",text)
    if match:return match.group(1)
    for verdict in ("部分錯誤","事實釐清","證據不足","查核中","錯誤","正確"):
        if re.search(r"(?<!中心)"+re.escape(verdict)+r"(?:。|，|；|\s|$)",text):return verdict
    if re.search(r"澄清|闢謠",title):return "事實釐清"
    if re.search(r"查核|假訊息|錯假訊息|謠言|深偽|deepfake|ai變造|藍色天空1010",title+" "+text,re.I):return "查核報導"
    return "查核中"

def make_factcheck(item, article_html=""):
    parser=TFCArticleParser()
    if article_html:parser.feed(article_html)
    combined=" ".join([item.get("title",""),item.get("summary",""),parser.meta.get("og:description",""),*parser.paragraphs])
    title=(parser.meta.get("og:title") or parser.title or item.get("title") or "").strip()
    title=re.sub(r"\s*[|｜-]\s*台灣事實查核中心.*$","",title).strip()
    explanation=parser.meta.get("og:description") or parser.meta.get("description") or " ".join(parser.paragraphs[:5]) or item.get("summary","")
    explanation=html.unescape(re.sub(r"<[^>]+>"," ",explanation)); explanation=re.sub(r"\s+"," ",explanation).strip()
    explanation=AD.sub("",explanation)
    explanation=explanation[:160].rstrip("，、；： 。")
    if not explanation:explanation="請開啟原始查核報告閱讀完整查核依據與結論。"
    explanation += "。來源：台灣事實查核中心"
    published=parser.meta.get("article:published_time") or item.get("published_at") or stamp(now())
    try:published=stamp(parse_date(published) or now())
    except Exception:published=stamp(now())
    return {"title":title,"verdict":verdict_from_text(combined,title),"claim":extract_claim(combined,title),"explanation":explanation,"source":"台灣事實查核中心","published_at":published,"url":norm_url(item.get("url", "")),"thumbnail_url":parser.meta.get("og:image") or item.get("thumbnail_url") or PLACEHOLDER}

def fallback_factchecks(combined,cyber):
    """直連查核來源無資料時，從已收錄新聞中整理查核／澄清報導，不臆測判定。"""
    terms=("查核","假訊息","錯假訊息","謠言","深偽","deepfake","藍色天空1010","澄清","闢謠")
    known_sources=("台灣事實查核中心","tfc-taiwan.org.tw","mygopen","mygopen.com")
    by_url={}
    for row in list(combined or [])+list(cyber or []):
        url=norm_url(row.get("url",""))
        if not url:continue
        text=" ".join(str(row.get(key) or "") for key in ("title","summary"))
        source=str(row.get("source") or "來源未提供")
        host=(urllib.parse.urlsplit(url).hostname or "").lower()
        if not (any(token in source.lower() for token in known_sources) or any(token in host for token in ("tfc-taiwan.org.tw","mygopen.com")) or any(term.lower() in text.lower() for term in terms)):
            continue
        title=str(row.get("title") or "公開查核與澄清報導")
        summary=clean_summary(row.get("summary") or title)
        explanation=(summary or title).rstrip("，、；： 。")[:180]
        explanation += "。來源："+source
        published=row.get("published_at") or row.get("fetched_at") or stamp(now())
        by_url[url]={"title":title,"verdict":verdict_from_text(text,title),"claim":extract_claim(text,title) or (summary[:120] if summary else "請查看原始報導確認網傳說法與查核脈絡。"),"explanation":explanation,"source":source,"published_at":published,"fetched_at":row.get("fetched_at") or stamp(now()),"url":url,"thumbnail_url":row.get("thumbnail_url") or PLACEHOLDER}
    rows=sorted(by_url.values(),key=lambda row:parse_date(row.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return merge_factchecks([],rows,True)

def fetch_tfc_factchecks(fetcher=None):
    """RSS 優先；Feed 不可用時解析官網列表頁。失敗回傳 successful=False 供舊資料保護。"""
    get=fetcher or fetch_url
    feed_rows=[]
    for feed_url in TFC_FEEDS:
        try:
            body=get(feed_url)
            feed_rows=parse_feed(body,"台灣事實查核中心","news")
            feed_rows=[row for row in feed_rows if "tfc-taiwan.org.tw" in urllib.parse.urlsplit(row.get("url","" )).hostname.lower()]
            SOURCE_HEALTH.append({"source":"台灣事實查核中心 RSS","url":feed_url,"checked_at":stamp(now()),"status":"success" if feed_rows else "no_new_items","records":len(feed_rows)})
            if feed_rows:break
        except Exception as exc:
            SOURCE_HEALTH.append({"source":"台灣事實查核中心 RSS","url":feed_url,"checked_at":stamp(now()),"status":source_failure_status(exc),"error":type(exc).__name__})
            print("TFC feed unavailable; trying next source:",type(exc).__name__)
    if feed_rows:
        def article_from_feed(row):
            try:return make_factcheck(row,get(row["url"]))
            except Exception:return make_factcheck(row)
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4,max(1,len(feed_rows[:12])))) as pool:
            results=list(pool.map(article_from_feed,feed_rows[:12]))
        return merge_factchecks([],results,True),True
    try:
        listing=get(TFC_BASE)
        parser=TFCListingParser();parser.feed(listing)
        candidates=[];seen=set()
        for link in parser.links:
            url=norm_url(link["url"])
            if url and url not in seen:
                seen.add(url);candidates.append({"title":link["title"],"url":url,"source":"台灣事實查核中心","published_at":stamp(now()),"summary":"","thumbnail_url":""})
        def article_from_list(item):
            try:return make_factcheck(item,get(item["url"]))
            except Exception:return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4,max(1,len(candidates[:12])))) as pool:
            results=[item for item in pool.map(article_from_list,candidates[:12]) if item]
        SOURCE_HEALTH.append({"source":"台灣事實查核中心官網列表","url":TFC_BASE,"checked_at":stamp(now()),"status":"success" if results else "no_new_items","records":len(results)})
        if results:return merge_factchecks([],results,True),True
    except Exception as exc:
        SOURCE_HEALTH.append({"source":"台灣事實查核中心官網列表","url":TFC_BASE,"checked_at":stamp(now()),"status":source_failure_status(exc),"error":type(exc).__name__})
        print("TFC list unavailable; preserving existing records:",type(exc).__name__,str(exc)[:160])
    return [],False

def fetch_all():
    records=[]; successful=0; SOURCE_HEALTH.clear()
    sources=list(NEWS_FEEDS)
    for label,q in GOOGLE_NEWS_QUERIES:
        url="https://news.google.com/rss/search?q="+urllib.parse.quote(q)+"&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        sources.append((label,url,"news"))
    def fetch_source(spec):
        source,url,kind=spec
        # 每來源最多重試 3 次；短暫 429/5xx 或網路抖動不影響其他來源。
        last_error=None
        for attempt in range(3):
            try:
                req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PublicNewsDigest/1.0)"})
                with urllib.request.urlopen(req,timeout=SOURCE_TIMEOUTS.get(source,8)) as response:
                    body=response.read()
                    rows=parse_feed(body,source,kind)
                    return source,url,rows,True,None
            except ET.ParseError as exc:
                return source,url,[],False,"parse_failed"
            except urllib.error.HTTPError as exc:
                if exc.code in (404,410): return source,url,[],False,"service_stopped"
                last_error=exc
            except Exception as exc:
                last_error=exc
                if attempt<2:
                    import time
                    time.sleep(0.5*(2**attempt))
        print("Source unavailable; preserving existing records:",source,type(last_error).__name__,str(last_error)[:160])
        return source,url,[],False,type(last_error).__name__
    workers=min(8,max(1,len(sources)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for _source,url,rows,ok,error in pool.map(fetch_source,sources):
            records.extend(rows)
            successful+=int(ok)
            status=("success" if rows else "no_new_items") if ok else (error if error in ("parse_failed","service_stopped") else "connection_failed")
            SOURCE_HEALTH.append({"source":_source,"url":url,"checked_at":stamp(now()),"status":status,"records":len(rows),**({"error":error} if error else {})})
    return records,successful

def classify(text):
    scores=[(sum(w.lower() in text.lower() for w in words),cat) for cat,words in KEYWORDS.items()]
    scores.sort(reverse=True);return scores[0][1] if scores and scores[0][0]>0 else ""
def load_json(name):
    try:
        payload=json.loads((ROOT/"data"/name).read_text(encoding="utf-8"))
        if not isinstance(payload,dict) or not isinstance(payload.get("data"),list):
            raise ValueError("Expected JSON object with a data array")
        if any(not isinstance(row,dict) for row in payload["data"]):
            raise ValueError("Expected every data entry to be an object")
        return payload["data"]
    except Exception:return []

def merge_special_records(old,new):
    """次分類資料採 URL 合併；本次無符合項目或部分來源失敗時保留 30 日舊資料。"""
    by={norm_url(row.get("url","")):row for row in (old or []) if norm_url(row.get("url",""))}
    for row in new or []:
        url=norm_url(row.get("url",""))
        if url:
            previous=by.get(url,{})
            by[url]={**previous,**row,"url":url}
    cutoff=now()-MAX_AGE
    rows=[row for row in by.values() if (parse_date(row.get("published_at")) or parse_date(row.get("fetched_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc))>=cutoff]
    rows.sort(key=lambda row:parse_date(row.get("published_at")) or parse_date(row.get("fetched_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return rows[:MAX_ITEMS]

def atomic_json(path,payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp_path=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=str(path.parent))
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as handle:
            json.dump(payload,handle,ensure_ascii=False,indent=2);handle.write("\n");handle.flush();os.fsync(handle.fileno())
        os.replace(temp_path,path)
    finally:
        if os.path.exists(temp_path):os.unlink(temp_path)

def archive_expired_news(rows):
    """將超過首頁保留期的已收錄新聞按月封存；保留原始來源資料。"""
    cutoff=now()-MAX_AGE
    grouped={}
    for row in rows or []:
        published=parse_date(row.get("published_at"))
        if not published or published>=cutoff:continue
        grouped.setdefault(published.strftime("%Y/%m"),[]).append(row)
    for month,items in grouped.items():
        year,mon=month.split("/");path=ROOT/"data"/"archive"/year/mon/"news.json"
        try:existing=json.loads(path.read_text(encoding="utf-8")).get("data",[])
        except Exception:existing=[]
        by={norm_url(item.get("url","")):item for item in existing if norm_url(item.get("url",""))}
        for item in items:
            url=norm_url(item.get("url",""))
            if url:by[url]=item
        archived=sorted(by.values(),key=lambda item:parse_date(item.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
        atomic_json(path,{"status":"success","month":month,"data":archived})
    archive_root=ROOT/"data"/"archive"
    # 年／月目錄名稱固定為數字，避免平台路徑差異。
    months=sorted({f"{p.parent.parent.name}/{p.parent.name}" for p in archive_root.glob("[0-9][0-9][0-9][0-9]/[0-9][0-9]/*.json") if p.name in ("news.json","events.json")})
    atomic_json(archive_root/"index.json",{"status":"success","updated_at":stamp(now()),"months":months})

def archive_expired_events(rows):
    """將統一事件超過首頁保留期的部分封存，供歷史搜尋使用。"""
    cutoff=now()-MAX_AGE;grouped={}
    for row in rows or []:
        if not isinstance(row,dict) or "menu-none" in str(row.get("summary","")) or "常用關鍵字搜尋" in str(row.get("summary","")):continue
        published=parse_date(row.get("event_date")) or parse_date(row.get("published_at"))
        if not published or published>=cutoff:continue
        grouped.setdefault(published.strftime("%Y/%m"),[]).append(row)
    for month,items in grouped.items():
        year,mon=month.split("/");path=ROOT/"data"/"archive"/year/mon/"events.json"
        try:existing=json.loads(path.read_text(encoding="utf-8")).get("data",[])
        except Exception:existing=[]
        merged=[]
        for item in existing+items:
            prior=next((x for x in merged if same_public_event(x,item)),None)
            if prior:
                prior.update(item)
            else:merged.append(dict(item))
        merged.sort(key=lambda item:parse_date(item.get("event_date") or item.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
        atomic_json(path,{"status":"success","month":month,"data":merged})
    archive_root=ROOT/"data"/"archive"
    months=sorted({f"{p.parent.parent.name}/{p.parent.name}" for p in archive_root.glob("[0-9][0-9][0-9][0-9]/[0-9][0-9]/*.json") if p.name in ("news.json","events.json")})
    atomic_json(archive_root/"index.json",{"status":"success","updated_at":stamp(now()),"months":months})
def party_label(text):
    for name,label in (("國民黨","#國民黨"),("中國國民黨","#國民黨"),("民眾黨","#民眾黨"),("台灣民眾黨","#民眾黨"),("民進黨","#民進黨"),("民主進步黨","#民進黨")):
        if name in text:return label
    return "#無黨籍/其他"
def visit_label(text):
    for key,label in (("海峽論壇","#論壇交流"),("雙城論壇","#論壇交流"),("論壇","#論壇交流"),("會見","#官方會見"),("會面","#官方會見"),("會晤","#官方會見"),("拜會","#官方會見"),("接見","#官方會見"),("國台辦","#官方會見"),("參訪","#地方參訪"),("地方","#地方參訪")):
        if key in text:return label
    return "#交流行程"
def visit_contact_types(text):
    """只依報導明載內容加標籤；標籤不是滲透或忠誠度結論。"""
    labels=["一般公開交流"]
    if any(term in text for term in ("政黨交流","政黨訪問","黨主席","立委團","議員團","政治人物","政黨代表")):
        labels.append("政治性交流")
    if any(term in text for term in ("國台辦","中共中央統戰部","統戰部","海峽兩岸關係協會")):
        labels.append("涉及公開確認統戰職能組織")
    if any(term in text for term in ("陸委會提醒","陸委會警示","國安局指出","主管機關表示疑慮","主管機關示警")):
        labels.append("主管機關公開指出疑慮")
    if any(term in text for term in ("起訴","偵辦","偵查","羈押","交保","判決","不起訴","無罪")):
        labels.append("涉及司法程序；不代表有罪")
    return labels
def make_special(records):
    pla=[]; politicians=[]; cyber=[]
    party_words={
        "中國國民黨":["國民黨","藍營","朱立倫","傅崐萁","夏立言","連勝文","馬英九","蔣萬安","盧秀燕","侯友宜","張榮恭","李乾龍","陳玉珍","鄭天財","黃敏惠","柯志恩"],
        "台灣民眾黨":["民眾黨","白營","柯文哲","黃國昌","黃珊珊","陳昭姿","張啟楷","蔡壁如"],
        "民主進步黨":["民進黨","綠營","賴清德","鄭文燦","蕭美琴","陳其邁","林佳龍","沈伯洋","海基會","陸委會"],
    }
    travel_context=tuple(VISIT+["北京","廈門","上海","雙城","會見","會面","會晤","拜會","接見"])
    substantive=["赴中參訪","赴陸參訪","參訪","交流團","交流","論壇","正式會見","會見","會面","會晤","拜會","接見","赴中交流","赴陸交流","訪問北京","海峽論壇","雙城論壇","北京","廈門","上海"]
    for x in records:
        text=x.get("title","")+" "+x.get("summary",""); cat=x.get("category","")
        if any(k in text for k in PLA):
            nums={"aircraft":None,"median_line_or_adiz":None,"ships":None}
            m=re.search(r"共機\s*(\d+)\s*架次",text); nums["aircraft"]=int(m.group(1)) if m else None
            m=re.search(r"(?:逾越|越過|進入|逾中線).*?(\d+)\s*(?:架次|架)",text); nums["median_line_or_adiz"]=int(m.group(1)) if m else None
            m=re.search(r"共艦\s*(\d+)\s*(?:艘|艘次)",text); nums["ships"]=int(m.group(1)) if m else None
            tags=[k for k in PLA if k in text]
            response=[s for s in ("任務機","艦及岸置飛彈系統嚴密監控與應處","廣播驅離","防空飛彈追監","嚴密監控與應處") if s in text]
            x["indicators"]=nums;x["activity_areas"]=tags;x["response_summary"]="、".join(response) or "原始報導未提供明確應處文字"
            pla.append(x)
        named_people=[(name,party,public_role) for name,party,public_role in POLITICIAN_DIRECTORY if name in text]
        has_person_or_role=bool(named_people) or any(w in text for w in POLITICIAN)
        has_contact_context=any(w in text for w in travel_context)
        if has_person_or_role and has_contact_context:
            tags=[party for party,words in party_words.items() if any(w in text for w in words)]
            for _name,party,_public_role in named_people:
                if party not in tags:tags.append(party)
            # 民進黨相關新聞僅在內容描述實際交流、論壇、參訪或正式會見時納入。
            if "民主進步黨" in tags and not any(w in text for w in substantive): tags.remove("民主進步黨")
            if not tags and any(w in text for w in ("無黨籍","里長","村里長","宗教交流","宮廟","同鄉會","縣市議員")):
                tags=["無黨籍／地方團體／未能判定"]
            if tags:
                x["party_tags"]=tags;x["party_tag"]="#"+tags[0];x["itinerary_tag"]=visit_label(text);x["contact_types"]=visit_contact_types(text);politicians.append(x)
        if any(w in text for w in CYBER):
            cyber_type="網路資安攻擊" if any(w in text for w in ("駭客","網路攻擊","DDoS","資安威脅","入侵")) else "認知作戰與錯假訊息"
            x["risk_type"]=cyber_type;cyber.append(x)
    return pla[:MAX_ITEMS],politicians[:MAX_ITEMS],cyber[:MAX_ITEMS]

def party_counts(visits):
    labels=["中國國民黨","台灣民眾黨","民主進步黨","無黨籍／地方團體／未能判定"]
    result=[]
    for party in labels:
        matching=[x for x in visits if party in x.get("party_tags",[])]
        matching.sort(key=lambda x:parse_date(x.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
        deduped=[];seen_urls=set()
        for item in matching:
            url=norm_url(item.get("url",""))
            if url and url in seen_urls:continue
            if any(title_similarity(item.get("title"),prior.get("title"))>=0.76 for prior in deduped):continue
            if url:seen_urls.add(url)
            deduped.append(item)
        matching=deduped
        events=[{"date":x.get("published_at"),"title":x.get("title"),"summary":x.get("summary"),"itinerary_tag":x.get("itinerary_tag"),"contact_types":x.get("contact_types") or visit_contact_types(x.get("title","")+" "+x.get("summary","")),"source":x.get("source"),"url":x.get("url")} for x in matching[:5]]
        result.append({"party":party,"count":len(matching),"events":events})
    return sorted(result,key=lambda item:(-item["count"],item["party"]))

def merge_records(old,new,successful):
    # 所有來源全失敗而且無新資料時，直接使用舊資料，阻止空資料覆蓋。
    if successful==0 or not new: new=[]
    by={norm_url(x.get("url","")):x for x in old if x.get("url")}
    fetched=stamp(now())
    for x in new:
        cat=classify(x.get("title","")+" "+x.get("summary", ""))
        if not cat:continue
        x["category"]=cat;x["fetched_at"]=fetched
        prev=by.get(x["url"])
        if prev:
            x["summary"]=x.get("summary") or prev.get("summary","");x["thumbnail_url"]=x.get("thumbnail_url") or prev.get("thumbnail_url","");x["fetched_at"]=prev.get("fetched_at",fetched)
        by[x["url"]]=x
    cutoff=now()-MAX_AGE; rows=[]; enrichment=[]
    for x in by.values():
        if "placehold.co" in str(x.get("thumbnail_url", "")) or "assets/news-placeholder.svg" in str(x.get("thumbnail_url", "")):
            x["thumbnail_url"]=PLACEHOLDER
        d=parse_date(x.get("published_at")) or parse_date(x.get("fetched_at"))
        if d and d>=cutoff:
            x["thumbnail_url"]=x.get("thumbnail_url") or PLACEHOLDER
            last_enriched=parse_date(x.get("last_enriched_at"))
            if (not x.get("summary") or x["thumbnail_url"]==PLACEHOLDER) and (not last_enriched or now()-last_enriched>dt.timedelta(hours=24)) and len(enrichment)<12:
                enrichment.append(x)
            if x.get("category"):rows.append(x)
    def enrich(item):
        try:return item,page_meta(item["url"]),None
        except Exception as exc:return item,("", ""),exc
    if enrichment:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4,len(enrichment))) as pool:
            for item,(image,description),_error in pool.map(enrich,enrichment):
                if item["thumbnail_url"]==PLACEHOLDER and image:item["thumbnail_url"]=image
                if not item.get("summary"):item["summary"]=clean_summary(description)
                item["last_enriched_at"]=stamp(now())
    rows.sort(key=lambda x:parse_date(x.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return rows[:MAX_ITEMS]

def write_data(name,rows,updated):
    p=ROOT/"data"/name
    if not isinstance(rows,list):raise ValueError("Expected a list for "+name)
    valid=[row for row in (rows or []) if isinstance(row,dict)]
    if rows and len(valid)!=len(rows):raise ValueError("Invalid row schema for "+name)
    validate_data_rows(name,valid)
    if p.exists():
        try:
            previous_payload=json.loads(p.read_text(encoding="utf-8"))
            previous=previous_payload.get("data") if isinstance(previous_payload,dict) else None
            if not isinstance(previous,list) or any(not isinstance(row,dict) for row in previous):
                raise ValueError("Existing file has an invalid data schema")
            if not valid and previous:
                print("Empty update rejected; retaining prior records:",name,len(previous))
                return
        except Exception as exc:
            # 損壞或未知格式的舊檔不應被一次抓取結果覆蓋。
            print("Existing data file is invalid; retaining it:",name,type(exc).__name__)
            return
    atomic_json(p,{"status":"success","updated_at":updated,"data":valid})

def validate_data_rows(name, rows):
    """依資料集欄位驗證；空陣列由 write_data 的舊資料保護處理。"""
    required={
        "news.json":("title","url","published_at","category"),
        "pla_activity.json":("title","url","published_at","indicators"),
        "politicians_visit.json":("title","url","published_at","party_tags"),
        "cyber_cognitive.json":("title","url","published_at","risk_type"),
        "factcheck.json":("title","url","published_at","verdict","source"),
        "politician_ranking.json":("name","party","contact_count","risk_index"),
        "national_security.json":("id","title","category","sources","evidence_level","verification_status","judicial_status"),
        "maritime.json":("id","title","category","sources","evidence_level","verification_status","attribution_status"),
        "events.json":("id","title","category","sources","evidence_level","verification_status","attribution_status"),
    }.get(name)
    if not required:return
    for index,row in enumerate(rows):
        missing=[key for key in required if key not in row]
        if missing:raise ValueError(f"{name}[{index}] missing fields: {', '.join(missing)}")
        if "sources" in required and not isinstance(row.get("sources"),list):raise ValueError(f"{name}[{index}].sources must be an array")
        if name in ("events.json","national_security.json","maritime.json"):
            if row.get("category") not in ("軍事動態","國安案件","海域安全","資安事件","經濟措施","兩岸交流","事實查核"):raise ValueError(f"{name}[{index}].category is invalid")
            if row.get("evidence_level") not in ("A","B","C","D"):raise ValueError(f"{name}[{index}].evidence_level is invalid")
            for source in row["sources"]:
                if not isinstance(source,dict) or not source.get("name") or not norm_url(source.get("url","")):raise ValueError(f"{name}[{index}] has an invalid source")

def build_unified_events(rows):
    """將已收錄公開報導轉為事件資料；按標題相似度合併來源，不推定未證實歸因。"""
    national_terms=("共諜","國安法","反滲透法","國家安全法","間諜","涉犯國安","國安案件")
    case_terms=("偵辦","偵查","調查","起訴","判決","求刑","交保","羈押","搜索","審理","定讞","不起訴","無罪")
    maritime_terms=("海警","海巡","海底電纜","海纜","海域侵擾","海上民兵","金門海域","馬祖海域","漁船越界")
    groups=[]
    for row in rows:
        title=str(row.get("title") or "");summary=str(row.get("summary") or "");text=title+" "+summary
        category=""
        if row.get("record_type")=="national_security" or (any(term in text for term in national_terms) and any(term in text for term in case_terms)):category="國安案件"
        elif any(term in text for term in maritime_terms):category="海域安全"
        else:
            category=next((key for key,terms in (("軍事動態",PLA),("資安事件",CYBER),("事實查核",FACTCHECK_TERMS),("兩岸交流",VISIT),("經濟措施",("制裁","經濟措施","貿易限制","惠台政策"))) if any(t.lower() in text.lower() for t in terms)),"")
        if not category:continue
        url=norm_url(row.get("url") or "")
        if not url:continue
        host=(urllib.parse.urlsplit(url).hostname or "").lower()
        official=any(domain in host for domain in ("judicial.gov.tw","mjib.gov.tw","cga.gov.tw","mnd.gov.tw","nsb.gov.tw","moj.gov.tw","prosecutors.gov.tw"))
        evidence="A" if official else ("B" if row.get("independent_sources",0)>=2 else "C")
        verification="官方公開資料" if official else "單一公開來源，待交叉查證"
        attribution="未確認" if category=="海域安全" and not official else ("來源有明確記載" if official else "未確認")
        judicial="未提供";low=text.lower()
        if category=="國安案件":
            if row.get("official_record") and "國訴" in text and "宣示判決" in text:judicial="判決（官方公告載明得上訴；審級依原文）"
            elif "不起訴" in text:judicial="不起訴"
            elif "無罪" in text:judicial="無罪"
            elif "判決確定" in text or "定讞" in text:judicial="判決確定"
            elif "最高法院" in text and "撤銷" in text:judicial="最高法院撤銷發回更審"
            elif "最高法院" in text and "判決" in text:judicial="第三審判決"
            elif ("高等法院" in text or "高等法院" in text) and "判決" in text:judicial="第二審判決"
            elif ("地方法院" in text or "地院" in text) and "判決" in text:judicial="第一審判決"
            elif "二審" in text or "高等法院" in text:judicial="第二審程序"
            elif "判決" in text:judicial="審判程序（裁判層級未明）"
            elif "起訴" in text or "求刑" in text:judicial="已起訴（仍待法院審理／裁判）"
            elif "交保" in text or "羈押" in text:judicial="偵查或審判程序中（交保／羈押非有罪判決）"
            elif "偵辦" in text or "偵查" in text or "搜索" in text:judicial="偵查中"
        date=row.get("event_date") or extract_event_date(text)
        if date and not parse_date(date):date=None
        date_key=(parse_date(date) or parse_date(row.get("published_at")) or now()).strftime("%Y-%m-%d")
        event={"id":"evt_"+hashlib.sha256((category+"|"+title_key(title)+"|"+date_key).encode("utf-8")).hexdigest()[:16],"title":title,"category":category,"subcategory":row.get("risk_type") or row.get("itinerary_tag") or "","event_date":date,"published_at":row.get("published_at"),"summary":clean_summary(summary) or title,"sources":[{"name":row.get("source") or "來源未提供","url":url,"published_at":row.get("published_at")}],"evidence_level":evidence,"verification_status":verification,"attribution_status":attribution,"judicial_status":judicial,"related_event_ids":[],"first_seen_at":row.get("fetched_at") or stamp(now()),"last_updated_at":stamp(now()),"corrections":[]}
        prior=next((e for e in groups if same_public_event(e,event)),None)
        if prior:
            if url not in [s["url"] for s in prior["sources"]]:prior["sources"].append(event["sources"][0])
            if evidence=="A":prior["evidence_level"]="A";prior["verification_status"]="官方公開資料"
            if event["judicial_status"]!="未提供":prior["judicial_status"]=event["judicial_status"]
            prior["last_updated_at"]=stamp(now())
        else:groups.append(event)
    groups.sort(key=lambda e:parse_date(e.get("event_date") or e.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return groups[:MAX_ITEMS]

def same_public_event(left,right):
    if left.get("id") and left.get("id")==right.get("id"):return True
    left_urls={norm_url(x.get("url","")) for x in left.get("sources",[]) if isinstance(x,dict)}
    right_urls={norm_url(x.get("url","")) for x in right.get("sources",[]) if isinstance(x,dict)}
    if left_urls.intersection(right_urls):return True
    case_pattern=r"\d{3,4}\s*年度\s*[\w\u3400-\u9fff]*\s*字\s*第?\s*\d+\s*號"
    a=re.search(case_pattern,left.get("title","")+" "+left.get("summary",""));b=re.search(case_pattern,right.get("title","")+" "+right.get("summary",""))
    if a or b:return bool(a and b and re.sub(r"\s+","",a.group())==re.sub(r"\s+","",b.group()))
    if left.get("category")!=right.get("category") or title_similarity(left.get("title"),right.get("title"))<0.84:return False
    a_date=parse_date(left.get("published_at"));b_date=parse_date(right.get("published_at"))
    return bool(a_date and b_date and abs((a_date-b_date).total_seconds())<=5*86400)

def merge_event_records(old,new):
    """依事件識別及標題相似度跨媒體合併，保留首次收錄與更正紀錄。"""
    merged=[]
    for item in old or []:
        if not isinstance(item,dict) or "menu-none" in str(item.get("summary","")) or "常用關鍵字搜尋" in str(item.get("summary","")):continue
        prior=next((x for x in merged if same_public_event(x,item)),None)
        if not prior:
            merged.append(dict(item));continue
        prior_sources=prior.get("sources",[]);urls={norm_url(x.get("url","")) for x in prior_sources if isinstance(x,dict)}
        for source in item.get("sources",[]):
            url=norm_url(source.get("url","")) if isinstance(source,dict) else ""
            if url and url not in urls:prior_sources.append(source);urls.add(url)
        old_time=parse_date(prior.get("last_updated_at"));item_time=parse_date(item.get("last_updated_at"))
        if item_time and (not old_time or item_time>old_time):
            prior.update({k:v for k,v in item.items() if k not in ("sources","first_seen_at","corrections")})
        prior["sources"]=prior_sources
        prior["first_seen_at"]=min(filter(None,[prior.get("first_seen_at"),item.get("first_seen_at")]),key=lambda x:parse_date(x) or dt.datetime.max.replace(tzinfo=dt.timezone.utc),default=None)
    for item in new or []:
        prior=next((x for x in merged if same_public_event(x,item)),None)
        if not prior:
            merged.append(item);continue
        prior_sources=prior.get("sources",[]);urls={x.get("url") for x in prior_sources}
        for source in item.get("sources",[]):
            if source.get("url") not in urls:prior_sources.append(source);urls.add(source.get("url"))
        prior.update({k:v for k,v in item.items() if k not in ("sources","first_seen_at","corrections") and v not in (None,"")})
        prior["sources"]=prior_sources;prior.setdefault("first_seen_at",item.get("first_seen_at"));prior.setdefault("corrections",[])
    cutoff=now()-MAX_AGE
    merged=[x for x in merged if (parse_date(x.get("published_at")) or parse_date(x.get("first_seen_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc))>=cutoff]
    merged.sort(key=lambda x:parse_date(x.get("event_date") or x.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return merged[:MAX_ITEMS]
def esc(s):return html.escape(str(s or ""),quote=True)
def title_key(value):
    value=html.unescape(str(value or "")).lower()
    value=re.sub(r"https?://\S+", "", value)
    value=re.sub(r"中央社|公視新聞網|自由時報|聯合報|中時新聞網|新頭殼|風傳媒|報導者|鏡新聞|華視新聞", "", value)
    return re.sub(r"[\s\W_]+", "", value,flags=re.UNICODE)
def title_similarity(a,b):
    left=title_key(a);right=title_key(b)
    if not left or not right:return 0.0
    if left in right or right in left:return min(len(left),len(right))/max(len(left),len(right))
    if min(len(left),len(right))<4:return 0.0
    return difflib.SequenceMatcher(None,left,right).ratio()
def summary_redundant(summary,title,source=""):
    summary=str(summary or "").strip();key=title_key(summary);headline=title_key(title);combined=title_key(str(title or "")+str(source or ""))
    if not key:return True
    if key==headline or key==combined or headline in key or key in headline:return True
    return title_similarity(summary,title)>=0.74 or title_similarity(summary,str(title or "")+str(source or ""))>=0.68
def unique_public_items(rows):
    unique=[];urls=set()
    for row in rows:
        url=norm_url(row.get("url",""))
        if url and url in urls:continue
        if any(title_similarity(row.get("title"),old.get("title"))>=0.68 for old in unique):continue
        if url:urls.add(url)
        unique.append(row)
    return unique
def recent_public_items(rows,days=7):
    cutoff=now()-dt.timedelta(days=days)
    recent=[row for row in rows if (parse_date(row.get("published_at")) or parse_date(row.get("fetched_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc))>=cutoff]
    recent.sort(key=lambda row:parse_date(row.get("published_at")) or parse_date(row.get("fetched_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return unique_public_items(recent)
def merge_factchecks(old,new,successful):
    """保留近 30 日資料；Feed/HTML 同時失敗或回傳空集合時絕不清空既有查核紀錄。"""
    by={norm_url(x.get("url","")):x for x in old if norm_url(x.get("url",""))}
    if successful and new:
        for item in new:
            url=norm_url(item.get("url",""))
            if not url:continue
            item["url"]=url
            previous=by.get(url,{})
            for key in ("claim","explanation","thumbnail_url"):
                if not item.get(key) and previous.get(key):item[key]=previous[key]
            by[url]=item
    cutoff=now()-MAX_AGE;rows=[]
    for item in by.values():
        date=parse_date(item.get("published_at")) or parse_date(item.get("fetched_at"))
        if date and date>=cutoff:
            item.setdefault("thumbnail_url",PLACEHOLDER);rows.append(item)
    rows.sort(key=lambda x:parse_date(x.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    unique=[]
    for item in rows:
        if any(title_similarity(item.get("title"),prior.get("title"))>=0.82 for prior in unique):continue
        unique.append(item)
    return unique[:MAX_ITEMS]
def build_politician_ranking(visits):
    """每人每篇相似事件只計一次；關注指數公式為次數(每則10分，上限50)+官方會見20+公職/政黨高層30。"""
    cutoff=now()-MAX_AGE
    recent=[]
    for row in visits:
        date=parse_date(row.get("published_at")) or parse_date(row.get("fetched_at"))
        if date and date>=cutoff:recent.append(row)
    recent.sort(key=lambda row:parse_date(row.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    # URL 去重先按全域來源做；標題相似度則按人物分組執行，避免同一篇同時提及多位人物時漏計。
    by_url={}
    for row in recent:
        url=norm_url(row.get("url",""))
        if url and url not in by_url:by_url[url]=row
    recent=list(by_url.values())
    output=[]
    official_terms=("國台辦","官方會見","正式會見","會見","接見")
    for name,party,public_role in POLITICIAN_DIRECTORY:
        matched=[]
        for row in recent:
            text=(row.get("title","")+" "+row.get("summary", ""))
            if name in text and not any(title_similarity(row.get("title"),prior.get("title"))>=0.82 for prior in matched):matched.append(row)
        if not matched:continue
        official=any(any(term in (row.get("title","")+" "+row.get("summary","")) for term in official_terms) for row in matched)
        count_points=min(50,len(matched)*10);meeting_points=20 if official else 0;role_points=30 if public_role else 0
        score=min(100,count_points+meeting_points+role_points)
        level="高" if score>=70 else ("中" if score>=40 else "低")
        contacts=[]
        for row in matched[:3]:
            contacts.append({"title":row.get("title",""),"date":row.get("published_at",""),"itinerary_tag":row.get("itinerary_tag",visit_label(row.get("title","")+" "+row.get("summary",""))),"source":row.get("source",""),"url":row.get("url","")})
        output.append({"name":name,"party":party,"photo_url":"","contact_count":len(matched),"recent_contacts":contacts,"risk_index":score,"risk_level":level,"index_basis":[f"接觸次數：{len(matched)} 則 × 10 分（上限 50，得 {count_points} 分）",f"國台辦／官方層級會見：{'是，+20 分' if official else '否，+0 分'}",f"具公職或政黨高層身分：{'是，+30 分' if public_role else '否，+0 分'}"]})
    output.sort(key=lambda item:(-item["contact_count"],-item["risk_index"],item["name"]))
    for index,item in enumerate(output[:10],1):item["rank"]=index
    return output[:10]
def replace_marker(source,name,value):
    pattern=r"<!-- "+re.escape(name)+r"_START -->.*?<!-- "+re.escape(name)+r"_END -->"
    replacement="<!-- "+name+"_START -->"+value+"<!-- "+name+"_END -->"
    result,count=re.subn(pattern,lambda _m:replacement,source,count=1,flags=re.S)
    if count!=1:raise ValueError("Missing or duplicate HTML marker: "+name)
    return result
def card(x):
    d=parse_date(x.get("published_at")) or now(); d=d.astimezone(dt.timezone(dt.timedelta(hours=8)))
    when=d.strftime("%Y/%m/%d %H:%M"); video=x.get("media_type")=="video"
    extra=""
    if x.get("party_tag"):extra+=f'<span class="tag party-tag">{esc(x["party_tag"])}</span>'
    if x.get("itinerary_tag"):extra+=f'<span class="tag itinerary-tag">{esc(x["itinerary_tag"])}</span>'
    if x.get("risk_type"):extra+=f'<span class="tag risk-tag">{esc(x["risk_type"])}</span>'
    image=x.get("thumbnail_url") or PLACEHOLDER;link=x.get("url","")
    video_id=re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})",link) if video else None
    preview=f'<button class="video-preview" type="button" data-video="{video_id.group(1)}" aria-label="播放影音預覽">▶</button>' if video_id else ""
    summary="" if summary_redundant(x.get("summary"),x.get("title"),x.get("source")) else f'<p class="summary">{esc(x.get("summary"))}</p>'
    return f'<article class="card" data-category="{esc(x.get("category"))}" data-search="{esc(x.get("title","")+" "+x.get("source", ""))}"><div class="badges"><span class="media-tag">{"影音" if video else "新聞"}</span><span class="tag category-tag">{esc(x.get("category"))}</span>{extra}</div><div class="imagebox"><img src="{esc(image)}" alt="" loading="lazy" onerror="this.onerror=null;this.src=\'{PLACEHOLDER}\';">{preview}</div><div class="body"><h3 class="title"><a href="{esc(link)}" target="_blank" rel="noopener noreferrer">{esc(x.get("title"))}</a></h3>{summary}<div class="foot"><span>{esc(x.get("source"))}</span><time datetime="{esc(x.get("published_at"))}">{when}</time></div><a class="read" href="{esc(link)}" target="_blank" rel="noopener noreferrer">閱讀原始報導 ↗</a></div></article>'
def verdict_class(verdict):
    if verdict in ("錯誤","不實"):return "verdict-red"
    if verdict in ("部分錯誤","證據不足","查核中"):return "verdict-amber"
    return "verdict-teal"
def factcheck_card_markup(item):
    date=parse_date(item.get("published_at")) or now();when=date.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")
    image=item.get("thumbnail_url") or PLACEHOLDER
    explanation=re.sub(r"。?來源：[^。]+$", "", item.get("explanation") or "")
    return f'<article class="factcheck-card"><div class="factcheck-card-head"><span class="verdict {verdict_class(item.get("verdict","查核中"))}">{esc(item.get("verdict") or "查核中")}</span><time datetime="{esc(item.get("published_at"))}">{when}</time></div><h3>{esc(item.get("title"))}</h3><div class="factcheck-content"><h4>網傳說法</h4><p>{esc(item.get("claim") or "原文未能擷取獨立的網傳說法摘要，請查看原始報導。")}</p><h4>查核／報導說明</h4><p>{esc(explanation or "請至原始報導閱讀說明。")}</p></div><div class="factcheck-footer"><span>{esc(item.get("source") or "公開媒體")}</span><a class="read" href="{esc(item.get("url"))}" target="_blank" rel="noopener noreferrer">查看原始報導 ↗</a></div></article>'
def party_emblem_markup(party,large=False):
    color={"中國國民黨":"#2456a6","台灣民眾黨":"#1b91bd","民主進步黨":"#25834c","無黨籍／地方團體／未能判定":"#687784"}.get(party,"#687784")
    shape={"中國國民黨":"<circle cx='12' cy='12' r='8' fill='none' stroke='white' stroke-width='2'/><circle cx='12' cy='12' r='2.5' fill='white'/>","台灣民眾黨":"<path d='M12 4 20 19H4z' fill='none' stroke='white' stroke-width='2' stroke-linejoin='round'/><circle cx='12' cy='14' r='2' fill='white'/>","民主進步黨":"<path d='M6 18c0-8 4-12 12-12-1 8-5 12-12 12Z' fill='none' stroke='white' stroke-width='2'/><path d='M6 18 15 9' stroke='white' stroke-width='2'/>","無黨籍／地方團體／未能判定":"<path d='M12 3 21 12 12 21 3 12z' fill='none' stroke='white' stroke-width='2'/><circle cx='12' cy='12' r='2' fill='white'/>"}
    size=42 if large else 22
    return f'<svg class="party-emblem" width="{size}" height="{size}" viewBox="0 0 24 24" role="img" aria-label="{esc(party)}識別圖案"><circle cx="12" cy="12" r="11" fill="{color}"/>{shape.get(party,"<circle cx=\'12\' cy=\'12\' r=\'7\' fill=\'none\' stroke=\'white\' stroke-width=\'2\'/>")}</svg>'
def politician_card_markup(item):
    contacts=[]
    for contact in item.get("recent_contacts",[])[:3]:
        date=parse_date(contact.get("date")) or now();day=date.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d")
        contacts.append(f'<li><time datetime="{esc(contact.get("date"))}">{day}</time><span>{esc(contact.get("itinerary_tag"))}</span><a href="{esc(contact.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(contact.get("title"))} · {esc(contact.get("source"))} ↗</a></li>')
    photo=item.get("photo_url") or ""
    avatar=f'<img class="politician-photo" src="{esc(photo)}" alt="{esc(item.get("name"))}" loading="lazy" onerror="this.remove();this.parentNode.classList.add(\'avatar-fallback\');">' if photo else f'<span class="politician-avatar-fallback" aria-label="{esc(item.get("name"))} 頭像">{esc((item.get("name") or "？")[:1])}</span>'
    score=max(0,min(100,int(item.get("risk_index",0))))
    basis="".join(f'<li>{esc(line)}</li>' for line in item.get("index_basis",[]))
    return f'<article class="ranking-card" data-party="{esc(item.get("party"))}"><div class="ranking-identity"><span class="rank-number">#{int(item.get("rank",0)):02d}</span><div class="politician-avatar">{avatar}</div><div class="ranking-person"><h3>{esc(item.get("name"))}</h3><span class="party-name">{party_emblem_markup(item.get("party"))}{esc(item.get("party"))}</span></div></div><div class="ranking-metrics"><div class="contact-number"><strong>{int(item.get("contact_count",0))}</strong><span>近 30 日接觸報導</span></div><div class="index-meter"><div class="index-meter-head"><strong>公開接觸關注指數</strong><span class="risk-level risk-{esc(item.get("risk_level","低"))}">{esc(item.get("risk_level","低"))} · {score}/100</span></div><div class="index-track" role="meter" aria-label="公開接觸關注指數" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{score}"><span style="width:{score}%"></span></div><details><summary>查看計分明細</summary><ul class="index-basis">{basis}</ul></details></div></div><div class="ranking-recent"><h4>近期公開接觸</h4><ul>{''.join(contacts) if contacts else '<li>近 30 日無事件。</li>'}</ul></div></article>'
def section_markup(title,rows,section_id):
    limit=30 if section_id=="news-list" else 15
    more='<div class="more-wrap"><button id="load-more" class="small-button" type="button" hidden></button></div>' if section_id=="news-list" else ""
    return f'<section class="panel" id="{section_id}"><h2>{title}</h2><div class="grid">'+("\n".join(card(x) for x in rows[:limit]) or '<p class="empty">目前沒有可列出的公開報導。</p>')+'</div>'+more+'</section>'
def weekly_markup(items):
    counts={}
    for item in items:counts[item.get("category","未分類")]=counts.get(item.get("category","未分類"),0)+1
    category_text="、".join(category+" "+str(count)+" 則" for category,count in counts.items())
    summary=f'近 7 日收錄 {len(items)} 則去重報導'+("；"+category_text if category_text else "")+'。僅代表本平台已收錄公開資訊。'
    cards=[]
    for item in items[:5]:
        meta=" · ".join((item.get("category") or "未分類",item.get("source") or "來源未提供",(parse_date(item.get("published_at")) or now()).astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d")))
        brief="" if summary_redundant(item.get("summary"),item.get("title"),item.get("source")) else f'<p>{esc(item.get("summary"))}</p>'
        cards.append(f'<article class="digest-item"><h3><a href="{esc(item.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(item.get("title"))}</a></h3>{brief}<p>{esc(meta)}</p></article>')
    return summary,"".join(cards) or '<p class="empty">本週尚無符合日期範圍的報導；請參照最新彙整與官方來源。</p>'
def timeline_markup(items):
    rows=[]
    for item in items[:8]:
        date=parse_date(item.get("published_at")) or now()
        brief="" if summary_redundant(item.get("summary"),item.get("title"),item.get("source")) else f'<p>{esc(item.get("summary"))}</p>'
        meta=esc((item.get("category") or "未分類")+" · "+(item.get("source") or "來源未提供"))
        rows.append(f'<article class="timeline-item"><time class="timeline-date" datetime="{esc(item.get("published_at"))}">{date.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")}</time><div><h3><a href="{esc(item.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(item.get("title"))}</a></h3>{brief}<p>{meta}</p></div></article>')
    return "".join(rows) or '<p class="empty">近期公開報導尚未更新；這不代表沒有相關事件。</p>'
def pla_trend_markup(rows):
    tz=dt.timezone(dt.timedelta(hours=8));today=now().astimezone(tz).date();by_day={}
    for row in rows:
        date=parse_date(row.get("published_at"))
        if date:
            key=date.astimezone(tz).date().isoformat()
            if key not in by_day:by_day[key]=row
    days=[(today-dt.timedelta(days=i)).isoformat() for i in range(6,-1,-1)]
    values=[]
    for day in days:
        row=by_day.get(day,{})
        values.extend([v for v in (row.get("indicators",{}).get("aircraft"),row.get("indicators",{}).get("ships")) if isinstance(v,(int,float))])
    max_value=max(values+[1]);svg=['<svg class="trend-chart" viewBox="0 0 700 210" role="img" aria-label="近七日公開報導所列共機架次與共艦艘次趨勢"><text x="12" y="18">每日最新公開數值；來源未提供者不繪製長條</text>']
    for i,day in enumerate(days):
        row=by_day.get(day,{});metrics=row.get("indicators",{});x=38+i*94
        for value,offset,klass in ((metrics.get("aircraft"),0,"trend-bars"),(metrics.get("ships"),30,"trend-ships")):
            if isinstance(value,(int,float)):
                height=max(2,value/max_value*118);y=166-height
                svg.append(f'<rect x="{x+offset}" y="{y:.1f}" width="26" height="{height:.1f}" rx="4" class="{klass}"/><text x="{x+offset+13}" y="{y-5:.1f}" text-anchor="middle">{value}</text>')
        svg.append(f'<text x="{x+24}" y="190" text-anchor="middle">{day[5:]}</text>')
    svg.append('</svg><div class="trend-legend"><span>共機架次</span><span class="ships">共艦艘次</span></div>')
    recent=recent_public_items(rows,7)
    reports=[]
    for row in recent[:7]:
        date=parse_date(row.get("published_at")) or now();amount=row.get("indicators",{}).get("aircraft")
        label=(str(amount)+" 架次") if amount is not None else "架次未提供"
        reports.append(f'<p><time datetime="{esc(row.get("published_at"))}">{date.astimezone(tz).strftime("%Y/%m/%d")}</time>｜{label}｜{esc(row.get("title"))} <a href="{esc(row.get("url"))}" target="_blank" rel="noopener noreferrer">原始公告</a></p>')
    return "".join(svg)+("".join(reports) if reports else '<p class="muted">目前沒有近 7 日可列出的報導；尚無資料不代表沒有相關活動。</p>')
def render_site(news,pla,visits,cyber,factchecks,ranking,updated):
    p=ROOT/"index.html";s=p.read_text(encoding="utf-8")
    sections=section_markup("最新彙整",news,"news-list")+section_markup("共機擾台動態專區",pla,"pla-news")+section_markup("台灣政治人物赴中訊息專區",visits,"visit-news")+section_markup("網路攻擊與認知作戰專區",cyber,"cyber-news")
    s=re.sub(r"<!-- GENERATED_SECTIONS_START -->.*?<!-- GENERATED_SECTIONS_END -->", "<!-- GENERATED_SECTIONS_START -->\n"+sections+"\n<!-- GENERATED_SECTIONS_END -->",s,flags=re.S)
    factcheck_html="".join(factcheck_card_markup(item) for item in factchecks[:12]) or '<p class="empty">目前沒有可顯示的查核報告；資料來源暫停時，系統會保留最近成功收錄內容。</p>'
    s=replace_marker(s,"FACTCHECK",factcheck_html)
    ranking_html="".join(politician_card_markup(item) for item in ranking) or '<p class="empty">近 30 日尚無符合條件的公開接觸報導。</p>'
    s=replace_marker(s,"POLITICIAN_RANKING",ranking_html)
    faq_markup="".join(f'<details><summary>{esc(question)}</summary><p>{esc(answer)}</p></details>' for question,answer in FAQ_ITEMS)
    s=re.sub(r"<!-- GENERATED_FAQ_START -->.*?<!-- GENERATED_FAQ_END -->", "<!-- GENERATED_FAQ_START -->"+faq_markup+"<!-- GENERATED_FAQ_END -->",s,count=1,flags=re.S)
    latest=pla[0] if pla else {}; nums=latest.get("indicators",{})
    dashboard=(f'<div class="stat-grid"><div class="stat"><small>最新統計日期</small><strong>{esc((latest.get("published_at","未提供") or "未提供")[:10])}</strong></div><div class="stat"><small>偵獲共機架次</small><strong>{esc(nums.get("aircraft") if nums.get("aircraft") is not None else "未提供")}</strong></div><div class="stat"><small>逾越中線／進防空識別區</small><strong>{esc(nums.get("median_line_or_adiz") if nums.get("median_line_or_adiz") is not None else "未提供")}</strong></div><div class="stat"><small>共艦艘次</small><strong>{esc(nums.get("ships") if nums.get("ships") is not None else "未提供")}</strong></div></div><p>此看板僅轉錄公開報導文字中的數字；「未提供」表示來源沒有可確認的數字，不代表零架次。</p><p>主要活動空域：{esc("、".join(latest.get("activity_areas",[])) or "來源未明確列出")}。國軍應對：{esc(latest.get("response_summary", "來源未提供"))}</p>')
    s=replace_marker(s,"PLA_STATS",dashboard)
    hero_news_count=len(recent_public_items(news,7))
    hero_pla_count=(str(nums.get("aircraft")) if nums.get("aircraft") is not None else "—")+" / "+(str(nums.get("ships")) if nums.get("ships") is not None else "—")
    s=replace_marker(s,"HERO_REPORTS",str(hero_news_count))
    s=replace_marker(s,"HERO_PLA",esc(hero_pla_count))
    parties=party_counts(visits)
    hero_party_count=sum(item.get("count",0) for item in parties)
    s=replace_marker(s,"HERO_PARTY",str(hero_party_count))
    s=replace_marker(s,"PLA_TREND",pla_trend_markup(pla))
    max_count=max([x["count"] for x in parties]+[1])
    colors={"中國國民黨":"var(--blue)","台灣民眾黨":"var(--teal)","民主進步黨":"var(--green)","無黨籍／地方團體／未能判定":"var(--gray)"}
    bars=[]
    for entry in parties:
        width=max(3,round(100*entry["count"]/max_count)) if entry["count"] else 0
        bars.append(f'<button type="button" class="bar-row" data-party="{esc(entry["party"])}" aria-pressed="false" style="--party-color:{colors[entry["party"]]}"><span class="bar-name">{esc(entry["party"])}</span><span class="bar-track"><span class="bar-fill" style="width:{width}%"></span></span><span class="bar-count">{entry["count"]} 則</span></button>')
    s=replace_marker(s,"PARTY_CHART","".join(bars) or '<p class="muted">目前沒有可計算的公開接觸報導。</p>')
    event_items=[]
    for entry in parties:
        for event in entry["events"]:
            when=parse_date(event.get("date")) or now();when=when.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")
            brief="" if summary_redundant(event.get("summary"),event.get("title"),event.get("source")) else f'<p>{esc(event.get("summary"))}</p>'
            event_items.append((event.get("date", ""),f'<article class="event-item" data-party="{esc(entry["party"])}"><div class="event-meta">{when} · {esc(event.get("source"))} · {esc(event.get("itinerary_tag"))}</div><h4>{esc(event.get("title"))}</h4>{brief}<a href="{esc(event.get("url"))}" target="_blank" rel="noopener noreferrer">查看原始報導 ↗</a></article>'))
    event_items.sort(key=lambda pair:pair[0],reverse=True)
    s=replace_marker(s,"PARTY_EVENTS","".join(item[1] for item in event_items) or '<p class="empty">目前尚無可列出的公開接觸報導。</p>')
    weekly=recent_public_items(news,7);weekly_text,weekly_cards=weekly_markup(weekly)
    s=replace_marker(s,"WEEKLY_SUMMARY",esc(weekly_text));s=replace_marker(s,"WEEKLY_HIGHLIGHTS",weekly_cards)
    s=replace_marker(s,"TIMELINE",timeline_markup(weekly))
    s=replace_marker(s,"FRESHNESS","資料更新時間："+esc((parse_date(updated) or now()).astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")))
    schema={"@context":"https://schema.org","@graph":[
        {"@type":"CollectionPage","url":BASE,"name":"紅色滲透資訊網｜台灣國家安全與社會韌性觀測平台","description":"整理赴中旅遊警示、中國海關與手機檢查風險、兩岸公開資訊及原始來源。","dateModified":updated,"mainEntity":{"@type":"ItemList","itemListElement":[{"@type":"ListItem","position":i+1,"name":x["title"],"url":x["url"]} for i,x in enumerate(news[:30]+pla[:15]+visits[:15]+cyber[:15])]}},
        {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":question,"acceptedAnswer":{"@type":"Answer","text":answer}} for question,answer in FAQ_ITEMS]},
        {"@type":"Dataset","name":"台海周邊共機與共艦公開動態彙整","description":"彙整公開來源所載台海周邊共機、共艦動態與統計欄位；數據只代表已收錄報導。","url":BASE+"#pla-title","dateModified":updated,"distribution":{"@type":"DataDownload","contentUrl":BASE+"data/pla_activity.json","encodingFormat":"application/json"},"isAccessibleForFree":True},
        {"@type":"Dataset","name":"台灣各政黨與中國公開接觸報導統計","description":"依公開報導整理政黨與中國公開接觸事件；同一報導涉及多黨時可能分別計數。","url":BASE+"#party-title","dateModified":updated,"distribution":{"@type":"DataDownload","contentUrl":BASE+"data/party_contact.json","encodingFormat":"application/json"},"isAccessibleForFree":True},
    ]}
    ld='<script id="generated-jsonld" type="application/ld+json">'+json.dumps(schema,ensure_ascii=False,separators=(",",":"))+'</script>'
    if "<!-- GENERATED_JSONLD -->" in s:s=s.replace("<!-- GENERATED_JSONLD -->",ld)
    else:s=re.sub(r'<script id="generated-jsonld" type="application/ld\+json">.*?</script>',ld,s,count=1,flags=re.S)
    p.write_text(s,encoding="utf-8")
def update_sitemap(updated):
    extra=BASE+"transparency.html"
    (ROOT/"sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'+BASE+'</loc><lastmod>'+updated+'</lastmod><changefreq>hourly</changefreq><priority>1.0</priority></url><url><loc>'+extra+'</loc><lastmod>'+updated+'</lastmod><changefreq>weekly</changefreq><priority>0.5</priority></url></urlset>\n',encoding="utf-8")

def main():
    new,successful=fetch_all();updated=stamp(now())
    names=("news.json","pla_activity.json","politicians_visit.json","cyber_cognitive.json")
    previous_news=load_json(names[0])
    archive_expired_news(previous_news)
    combined=merge_records(previous_news,new,successful)
    pla_new,visits_new,cyber_new=make_special(combined)
    pla=merge_special_records(load_json(names[1]),pla_new)
    visits=merge_special_records(load_json(names[2]),visits_new)
    cyber=merge_special_records(load_json(names[3]),cyber_new)
    factcheck_new,factcheck_success=fetch_tfc_factchecks()
    if not factcheck_success or not factcheck_new:
        backup=fallback_factchecks(combined,cyber)
        if backup:
            factcheck_new=backup
            factcheck_success=True
    factchecks=merge_factchecks(load_json("factcheck.json"),factcheck_new,factcheck_success)
    ranking=build_politician_ranking(visits)
    write_data(names[0],combined,updated);write_data(names[1],pla,updated);write_data(names[2],visits,updated);write_data(names[3],cyber,updated);write_data("party_contact.json",party_counts(visits),updated)
    write_data("factcheck.json",factchecks,updated);write_data("politician_ranking.json",ranking,updated)
    official=fetch_official_records()
    previous_events=load_json("events.json");fresh_events=build_unified_events(combined+official)
    archive_expired_events(previous_events+fresh_events)
    unified=merge_event_records(previous_events,fresh_events)
    national=merge_event_records(load_json("national_security.json"),[row for row in unified if row["category"]=="國安案件"])
    maritime=merge_event_records(load_json("maritime.json"),[row for row in unified if row["category"]=="海域安全"])
    write_data("events.json",unified,updated);write_data("national_security.json",national,updated);write_data("maritime.json",maritime,updated)
    counts={status:sum(1 for row in SOURCE_HEALTH if row.get("status")==status) for status in ("success","no_new_items","connection_failed","parse_failed","service_stopped")}
    source_status={"status":"success" if counts["success"] else ("not_yet_fetched" if not SOURCE_HEALTH else "partial_failure"),"updated_at":updated,"summary":{"checked":len(SOURCE_HEALTH),**counts,"error":counts["connection_failed"]+counts["parse_failed"]+counts["service_stopped"]},"data":SOURCE_HEALTH}
    atomic_json(ROOT/"data"/"source_health.json",source_status)
    render_site(combined,pla,visits,cyber,factchecks,ranking,updated);update_sitemap(updated)
    print("Feeds OK:",successful,"news:",len(combined),"PLA:",len(pla),"visits:",len(visits),"cyber:",len(cyber),"factcheck:",len(factchecks),"ranking:",len(ranking),"national security:",len(national),"maritime:",len(maritime),"events:",len(unified))
if __name__=="__main__":main()
