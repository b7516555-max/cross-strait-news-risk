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
import sys
import tempfile
import urllib.parse
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path: sys.path.insert(0, str(ROOT / "scripts"))
BASE = "https://b7516555-max.github.io/cross-strait-news-risk/"
PLACEHOLDER = "assets/news-placeholder.svg?v=20261202-2"
MAX_AGE = dt.timedelta(days=30)
MAX_ITEMS = 200
SOURCE_HEALTH = []
SOURCE_CONFIG_PATH = ROOT / "config" / "sources.json"
SOURCE_METADATA = {}
SOURCE_METADATA_BY_NAME = {}
SOURCE_LAST_SUCCESS = {}
def read_source_config():
    """讀取版本控制的公開來源清單；檔案缺失時不猜測來源，使用空清單並記錄錯誤。"""
    try:
        config=json.loads(SOURCE_CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(config,dict) or not isinstance(config.get("sources"),list):raise ValueError("sources must be a list")
        feeds=[];queries=[];timeouts={};SOURCE_METADATA.clear();SOURCE_METADATA_BY_NAME.clear()
        for item in config["sources"]:
            if not isinstance(item,dict) or not item.get("enabled",True):continue
            key=item.get("name") or item.get("id") or "公開來源"
            metadata={"source_id":item.get("id",key),"source_type":item.get("source_type",item.get("type","unknown")),"is_primary_source":bool(item.get("is_primary_source",False)),"expected_domain":item.get("expected_domain", ""),"coverage_notes":item.get("coverage_notes", ""),"rejection_reason":item.get("rejection_reason", "未符合來源專屬事件分類條件"),"category":item.get("category", "news")}
            SOURCE_METADATA_BY_NAME[key]=metadata
            if item.get("type")=="rss" and item.get("url"):
                feeds.append((key,item["url"],item.get("media_type","news")))
                SOURCE_METADATA[(key,item["url"])]=metadata
                timeouts[key]=max(5,min(10,int(item.get("timeout_seconds",8))))
            elif item.get("type")=="google_news" and item.get("query"):
                queries.append((key,item["query"]))
                SOURCE_METADATA[(key,item["query"])]=metadata
                timeouts[key]=max(5,min(10,int(item.get("timeout_seconds",8))))
        return feeds,queries,timeouts
    except Exception as exc:
        print("Source configuration unavailable:",type(exc).__name__,str(exc)[:160])
        return [],[],{}
NEWS_FEEDS, GOOGLE_NEWS_QUERIES, SOURCE_TIMEOUTS = read_source_config()
KEYWORDS = {
 "旅遊與出差風險": ["赴中", "赴陸", "旅遊警示", "盤查", "留置", "海關", "邊境", "手機檢查", "失聯", "台胞證", "安全提醒"],
 "統戰與政策動態": ["統戰", "惠台", "反間諜法", "懲獨", "國台辦", "軍演", "灰色地帶", "交流團", "落地招待", "認知作戰", "共機", "共艦", "臺海周邊", "海空域動態"],
 "經商與就業實況": ["台商", "撤資", "中國經濟", "失業率", "外資", "台幹", "供應鏈移轉", "稅務稽查", "欠薪"],
 "台灣政黨與紅色滲透": ["紅色滲透", "中共介選", "境外勢力操弄", "反滲透法案件", "涉犯國安法", "中資違法", "統戰部介選", "秘密接觸"],
 "兩岸公開交流": ["赴中交流", "赴陸交流", "海峽論壇", "雙城論壇", "兩岸交流", "公開參訪"],
 "網路資安與事實查核": ["網路攻擊", "駭客攻擊", "資安漏洞", "個資外洩", "深偽", "Deepfake", "查核結果", "事實查核", "闢謠"],
}
POLITICIAN = ["立委", "議員", "縣市長", "縣長", "市長", "黨主席", "秘書長", "訪問團", "政黨"]
VISIT = ["赴中", "赴陸", "訪問北京", "國台辦", "海峽論壇", "雙城論壇", "兩岸交流"]
CYBER = ["認知作戰", "網路攻擊", "網軍", "假訊息", "錯假訊息", "資安威脅", "駭客攻擊", "境外勢力操弄", "資訊戰", "AI深偽", "藍色天空1010", "深偽", "Deepfake", "AI變造", "介選"]
PLA = ["共機", "共艦", "海峽中線", "西南空域", "東部空域", "北部空域", "臺海周邊", "台海周邊", "無人機"]
PLA_EXCLUDE = ("國防預算", "預算刪凍", "採購", "軍購", "預算案", "政策評論", "國防創新")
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
        "出發前應查核陸委會及外交部最新旅遊警示分級與適用對象，再搭配本站「赴中行前查核清單」及「近 7 日公開風險報導」評估行程。警示與建議可能更新，請以主管機關最新公告為準。資料來源：大陸委員會 https://www.mac.gov.tw/ 與外交部領事事務局 https://www.boca.gov.tw/ 。",
    ),
    (
        "遇到中國／大陸海關盤查、留置或檢查手機筆電該怎麼辦？",
        "事前先備份重要資料，只攜帶行程必要的裝置與資料，並確認帳號復原方式及螢幕鎖定。現場保持冷靜，記錄詢問單位、時間與可用聯絡資訊；具體權利義務及處理方式，請依官方最新公告與個案情況確認。資料來源：大陸委員會赴中風險提醒 https://www.mac.gov.tw/cp.aspx?n=16F6C9D66219D903 。",
    ),
    (
        "赴中或赴陸期間遇到緊急狀況或親友失聯可以聯絡誰？",
        "出發前應於陸委會「國人赴陸港澳動態登錄系統」完成登錄，將完整行程與住宿資訊告知可信任親友，並備妥外交部及主管機關最新急難救助聯絡管道。遇到狀況時，依官方最新指引聯繫可提供協助的單位。資料來源：陸委會國人赴陸港澳動態登錄系統 https://hmtravel.mac.gov.tw/MHCP_WEB_C/ 。",
    ),
    (
        "這個網站的共機擾台與政黨赴中統計資料從哪裡來？可信嗎？",
        "資料來自公開 RSS 與政府公開發布資訊，例如國防部公開動態及國內主要媒體報導。自動化程式依網址去重並保留近 30 日紀錄；統計只反映本站已收錄的公開報導，不代表事件總量。每筆資料均附原始來源連結，建議開啟原文查證。資料來源：國防部 https://www.mnd.gov.tw/ 與各原始報導媒體。",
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
    def __init__(self): super().__init__(); self.image=""; self.description=""; self.p=False; self.buf=[]; self.ps=[]; self.title=""; self.in_title=False; self.published_at=""; self.imgs=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag.lower()=="meta":
            k=(a.get("property") or a.get("name") or "").lower()
            if k=="og:image" or (k=="twitter:image" and not self.image): self.image=a.get("content","")
            if k=="dc.description" or (k in ("og:description","description") and not self.description): self.description=a.get("content","")
            if k=="dc.date" or (k in ("article:published_time","datepublished","date") and not self.published_at):self.published_at=a.get("content","")
        if tag.lower()=="img":
            src=a.get("src") or a.get("data-src") or ""
            if src:
                try:tiny=int(a.get("width") or 999)<=2 or int(a.get("height") or 999)<=2
                except ValueError:tiny=False
                if not tiny:self.imgs.append(src)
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

class PlainTextParser(HTMLParser):
    """讀取官方 HTML 純文字；忽略 script/style，絕不執行來源內容。"""
    def __init__(self):
        super().__init__();self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag.lower() in ("script","style","noscript"):self.skip+=1
    def handle_endtag(self,tag):
        if tag.lower() in ("script","style","noscript") and self.skip:self.skip-=1
    def handle_data(self,data):
        if not self.skip and data.strip():self.parts.append(data.strip())

def source_failure_status(exc):
    if isinstance(exc,(ET.ParseError,ValueError)):return "parse_failed"
    if isinstance(exc,urllib.error.HTTPError) and exc.code in (404,410):return "service_stopped"
    return "connection_failed"
GENERIC_IMAGE_RE=re.compile(r"(?:default|logo|pic_fb|fb[_-]?share|share[_-]?img|og[_-]?default|placeholder|no[_-]?image|blank|spacer|icon|favicon|aaa\.png|line-ad|[_/-]ad[_/-]|banner)",re.I)
def is_generic_image(url):
    path=urllib.parse.urlparse(url or "").path
    return "/plaact/img/" in path or bool(GENERIC_IMAGE_RE.search(path.rsplit("/",1)[-1]))

def resolve_google_news(url):
    # Google News RSS 連結是轉址頁、沒有 og:image，先解碼回原文網址。
    if "news.google.com" not in url or "/articles/" not in url:return url
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
    page=urllib.request.urlopen(req,timeout=8).read().decode("utf-8","replace")
    sg=re.search(r'data-n-a-sg="([^"]+)"',page);ts=re.search(r'data-n-a-ts="([^"]+)"',page)
    if not sg or not ts:return url
    aid=url.split("/articles/")[1].split("?")[0]
    inner=["garturlreq",[["X","X",["X","X"],None,None,1,1,"US:en",None,1,None,None,None,None,None,0,1],"X","X",1,[1,1,1],1,1,None,0,0,None,0],aid,int(ts.group(1)),sg.group(1)]
    payload=[[["Fbv4je",json.dumps(inner),None,"generic"]]]
    data=urllib.parse.urlencode({"f.req":json.dumps(payload)}).encode()
    req2=urllib.request.Request("https://news.google.com/_/DotsSplashUi/data/batchexecute",data=data,headers={"User-Agent":"Mozilla/5.0","Content-Type":"application/x-www-form-urlencoded;charset=UTF-8"})
    resp=urllib.request.urlopen(req2,timeout=8).read().decode("utf-8","replace")
    m=re.search(r'garturlres\\",\\"(https?://[^"\\]+)',resp)
    return m.group(1) if m else url

def page_meta(url):
    url=resolve_google_news(url)
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PublicNewsDigest/1.0)"})
    with urllib.request.urlopen(req,timeout=8) as r:
        final=r.geturl();p=MetaParser();p.feed(r.read(600000).decode("utf-8","replace"))
        image=urllib.parse.urljoin(final,p.image) if p.image else ""
        if not image or is_generic_image(image):
            for candidate in p.imgs:
                absolute=urllib.parse.urljoin(final,candidate)
                if not is_generic_image(absolute) and not re.search(r"(?:1x1|pixel|tracking|beacon)",absolute,re.I) and re.search(r"\.(?:jpe?g|png|webp)(?:\?|$)",absolute,re.I):
                    image=absolute;break
            else:
                image=""
        return image,p.description or (p.ps[0] if p.ps else "")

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
        if not image:  # content:encoded / description 內嵌 <img>
            for c in n.iter():
                if local(c.tag) in ("encoded","description","summary","content"):
                    for src in re.findall(r'<img[^>]+(?:src|data-src)=["\']([^"\']+)["\']',node_text(c) or "",re.I):
                        src=html.unescape(src)
                        if src.startswith("http") and not is_generic_image(src) and not re.search(r"(?:1x1|pixel|tracking|beacon)",src,re.I):image=src;break
                    if image:break
        video=media=="video" or bool(vid) or "youtube.com/watch" in link
        if video and vid and not image:image="https://i.ytimg.com/vi/"+vid+"/hqdefault.jpg"
        normalized=norm_url(link)
        if not normalized:continue
        source_node=next((c for c in n if local(c.tag)=="source"),None)
        actual_source=node_text(source_node) if source_node is not None else source
        publisher_url=norm_url(source_node.attrib.get("url","")) if source_node is not None else ""
        rows.append({"title":title,"url":normalized,"published_at":stamp(parse_date(date) or now()),"source":actual_source,"source_url":publisher_url,"summary":clean_summary(child(n,{"description","summary","content"})),"thumbnail_url":image,"media_type":"video" if video else "news"})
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

def fetch_mnd_daily():
    """從空軍官方每日動態清單擷取最近公告；任一連線或解析失敗均保留舊紀錄。"""
    listing="https://air.mnd.gov.tw/TW/News/News_List.aspx?CID=213"
    checked=stamp(now());records=[];error=""
    try:
        body=fetch_url(listing,timeout=8)
        links=re.findall(r'''href=["']([^"']*News_Detail\.aspx\?[^"']*\bID=\d+[^"']*)["']''',body,re.I)
        urls=[]
        for link in links:
            absolute=urllib.parse.urljoin(listing,html.unescape(link))
            if absolute not in urls:urls.append(absolute)
        for url in urls[:15]:
            try:
                page=fetch_url(url,timeout=8);parser=MetaParser();parser.feed(page)
                text_parser=PlainTextParser();text_parser.feed(page)
                title=re.sub(r"\s+"," ",html.unescape(parser.title)).strip()
                text=re.sub(r"\s+"," "," ".join(text_parser.parts)).strip()
                # 只取公告內文段：全文含導覽列「採購契約」等詞，會觸發排除規則誤擋官方日報。
                seg=re.search(r"(一、日期：.*?)(?:更新日期|回列表)",text)
                if seg:text=seg.group(1).strip()
                row={"title":title,"summary":text,"url":url,"source":"中華民國空軍","published_at":parser.published_at or None}
                observation=parse_military_observation(row)
                if observation:records.append(observation)
            except Exception as exc:
                error=type(exc).__name__
        status="success" if records else "parse_failed"  # 有清單卻解析不出日報是解析失敗，不可標無新項目掩蓋停更
        SOURCE_HEALTH.append({"source_id":"mnd-air-daily","source":"國防部／空軍每日空域動態","url":listing,"source_type":"official_html","is_primary_source":True,"last_checked_at":checked,"last_success_at":checked if records else SOURCE_LAST_SUCCESS.get("mnd-air-daily",""),"records_fetched":len(urls[:15]),"records_accepted":len(records),"records_rejected":max(0,len(urls[:15])-len(records)),"rejection_reason":"頁面未包含明確期間及活動數字" if urls and not records else "","coverage_notes":"僅收錄明載06時觀測期間及共機／共艦／公務船活動數字的官方日報。","status":status,**({"error":error} if error else {})})
    except Exception as exc:
        error=type(exc).__name__
        status=source_failure_status(exc)
        SOURCE_HEALTH.append({"source_id":"mnd-air-daily","source":"國防部／空軍每日空域動態","url":listing,"source_type":"official_html","is_primary_source":True,"last_checked_at":checked,"last_success_at":SOURCE_LAST_SUCCESS.get("mnd-air-daily",""),"records_fetched":0,"records_accepted":0,"records_rejected":0,"rejection_reason":"官方清單連線或解析失敗；保留既有每日統計","coverage_notes":"僅收錄明載06時觀測期間及活動數字的官方日報。","status":status,"error":error})
    return merge_military_daily([],records)

def fetch_official_records():
    """定期重新讀取明確列入來源設定的司法／海巡公開頁面。"""
    path=ROOT/"config"/"official_records.json"
    try:config=json.loads(path.read_text(encoding="utf-8"));records=config.get("records",[])
    except Exception as exc:
            checked=stamp(now());SOURCE_HEALTH.append({"source_id":"official-record-config","source":"官方案件來源設定","url":"","source_type":"configuration","is_primary_source":True,"last_checked_at":checked,"last_success_at":"","records_fetched":0,"records_accepted":0,"records_rejected":0,"rejection_reason":"案件來源設定無法解析","coverage_notes":"設定解析失敗；既有資料保留。","status":"parse_failed","error":type(exc).__name__});return []
    records=[item for item in records if item.get("enabled",True)]
    def fetch_one(item):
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
            summary=item.get("summary_override") or (description if len(parser.description)>150 else clean_summary(page_text or parser.description))
            if not summary:summary=clean_summary("官方公開頁面已更新，請開啟原始資料查閱完整內容與程序狀態。")
            publication=parse_date(parser.published_at)
            if not publication:
                date_match=re.search(r"(?:更新|發布|刊登)日期?\s*[:：]?\s*(\d{4})[/.年-](\d{1,2})[/.月-](\d{1,2})",page_text)
                if date_match:
                    try:publication=dt.datetime(*map(int,date_match.groups()),tzinfo=dt.timezone.utc)
                    except ValueError:publication=None
            row={"id":item.get("id"),"title":title,"summary":summary,"url":url,"source":name,"source_url":url,"published_at":stamp(publication) if publication else None,"event_date":stamp(parse_date(item.get("event_date"))) if parse_date(item.get("event_date")) else extract_event_date(page_text),"fetched_at":stamp(now()),"thumbnail_url":parser.image or PLACEHOLDER,"official_record":True,"record_type":item.get("category"),"case_id":item.get("case_id"),"judicial_status":item.get("judicial_status"),"judicial_history":item.get("judicial_history",[]),"evidence_level":item.get("evidence_level","A"),"verification_status":item.get("verification_status","官方頁面可讀；案件涵蓋度有限"),"attribution_status":item.get("attribution_status","依原始機關公告記載")}
            checked=stamp(now());host=(urllib.parse.urlsplit(url).hostname or "").lower()
            health={"source_id":item.get("id",name),"source":name,"url":url,"source_type":"official_record","is_primary_source":True,"expected_domain":host,"last_checked_at":checked,"last_success_at":checked,"records_fetched":1,"records_accepted":1,"records_rejected":0,"rejection_reason":"","coverage_notes":"人工確認並列入設定的官方公開頁；僅代表此頁可讀，不代表該類案件完整。","status":"success","records":1}
            return row,health,None
        except Exception as exc:
            health={"source_id":item.get("id",name),"source":name,"url":url,"source_type":"official_record","is_primary_source":True,"expected_domain":(urllib.parse.urlsplit(url).hostname or ""),"last_checked_at":stamp(now()),"last_success_at":SOURCE_LAST_SUCCESS.get(item.get("id",name),""),"records_fetched":0,"records_accepted":0,"records_rejected":0,"rejection_reason":"來源連線或解析失敗；沿用既有資料","coverage_notes":"單一官方頁面健康不代表案件類型涵蓋完整。","status":source_failure_status(exc),"error":type(exc).__name__}
            return None,health,exc
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4,max(1,len(records)))) as pool:
        results=list(pool.map(fetch_one,records))
    output=[]
    for row,health,error in results:
        SOURCE_HEALTH.append(health)
        if row:output.append(row)
        if error:print("Official record unavailable; existing records remain:",health["source"],type(error).__name__)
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
    # 無明確判定文字時不給標籤，避免一般新聞被誤標為查核結論。
    return ""

FACTCHECK_VERDICTS=("錯誤","不實","部分錯誤","事實釐清","證據不足","正確","部分屬實","真實")
def sanitize_factcheck(item):
    """清除無依據的判定標籤與和標題重複的 claim/explanation，避免首頁重複呈現。"""
    item=dict(item or {})
    if item.get("verdict") not in FACTCHECK_VERDICTS:item["verdict"]=""
    title=item.get("title") or "";source=item.get("source") or ""
    claim=str(item.get("claim") or "").strip()
    item["claim"]="" if summary_redundant(claim,title,source) else claim
    explanation=re.sub(r"。?來源：[^。]+$","",str(item.get("explanation") or "")).strip()
    item["explanation"]="" if summary_redundant(explanation,title,source) else explanation
    return item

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
    return sanitize_factcheck({"title":title,"verdict":verdict_from_text(combined,title),"claim":extract_claim(combined,title),"explanation":explanation,"source":"台灣事實查核中心","published_at":published,"url":norm_url(item.get("url", "")),"thumbnail_url":parser.meta.get("og:image") or item.get("thumbnail_url") or PLACEHOLDER})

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
        by_url[url]=sanitize_factcheck({"title":title,"verdict":verdict_from_text(text,title),"claim":extract_claim(text,title),"explanation":explanation,"source":source,"published_at":published,"fetched_at":row.get("fetched_at") or stamp(now()),"url":url,"thumbnail_url":row.get("thumbnail_url") or PLACEHOLDER})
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
            checked=stamp(now());status="success" if feed_rows else "no_new_items";SOURCE_HEALTH.append({"source_id":"tfc-rss","source":"台灣事實查核中心 RSS","url":feed_url,"source_type":"official_factcheck_feed","is_primary_source":True,"expected_domain":"tfc-taiwan.org.tw","last_checked_at":checked,"last_success_at":checked,"records_fetched":len(feed_rows),"records_accepted":len(feed_rows),"records_rejected":0,"rejection_reason":"","coverage_notes":"官網RSS可讀性不代表全站報告完整；必要時使用官網列表降級。","status":status,"records":len(feed_rows)})
            if feed_rows:break
        except Exception as exc:
            SOURCE_HEALTH.append({"source_id":"tfc-rss","source":"台灣事實查核中心 RSS","url":feed_url,"source_type":"official_factcheck_feed","is_primary_source":True,"expected_domain":"tfc-taiwan.org.tw","last_checked_at":stamp(now()),"last_success_at":SOURCE_LAST_SUCCESS.get("tfc-rss",""),"records_fetched":0,"records_accepted":0,"records_rejected":0,"rejection_reason":"RSS來源失敗，嘗試官網列表與保留舊資料","coverage_notes":"官網RSS可讀性不代表全站報告完整。","status":source_failure_status(exc),"error":type(exc).__name__})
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
        checked=stamp(now());SOURCE_HEALTH.append({"source_id":"tfc-list","source":"台灣事實查核中心官網列表","url":TFC_BASE,"source_type":"official_html_listing","is_primary_source":True,"expected_domain":"tfc-taiwan.org.tw","last_checked_at":checked,"last_success_at":checked,"records_fetched":len(candidates),"records_accepted":len(results),"records_rejected":max(0,len(candidates)-len(results),),"rejection_reason":"列表連結無法解析為查核報告時排除","coverage_notes":"只解析官網可見清單，不代表歷史完整。","status":"success" if results else "no_new_items","records":len(results)})
        if results:return merge_factchecks([],results,True),True
    except Exception as exc:
        SOURCE_HEALTH.append({"source_id":"tfc-list","source":"台灣事實查核中心官網列表","url":TFC_BASE,"source_type":"official_html_listing","is_primary_source":True,"expected_domain":"tfc-taiwan.org.tw","last_checked_at":stamp(now()),"last_success_at":SOURCE_LAST_SUCCESS.get("tfc-list",""),"records_fetched":0,"records_accepted":0,"records_rejected":0,"rejection_reason":"官網列表失敗；保留既有查核資料","coverage_notes":"官網列表可讀性不代表歷史完整。","status":source_failure_status(exc),"error":type(exc).__name__})
        print("TFC list unavailable; preserving existing records:",type(exc).__name__,str(exc)[:160])
    return [],False

def query_accepts(row, metadata):
    """Google News 僅是候選來源；依查詢類別及發布網域再作第二層驗證。"""
    text=(row.get("title","")+" "+row.get("summary","")).lower()
    category=metadata.get("category","news")
    host=(urllib.parse.urlsplit(row.get("source_url","")).hostname or "").lower()
    expected=(metadata.get("expected_domain") or "").lower()
    # Google News 搜尋才依 <source url> 驗證發布者；一般 RSS 項目常沒有 source 節點，
    # 其連線網域由來源端點稽核，不可因此把整個 RSS feed 誤判為無資料。
    if expected and metadata.get("source_type")=="news_search" and (not host or not (host==expected or host.endswith("."+expected))):
        return False
    if category=="politicians":
        return any(name in text for name,_,_ in POLITICIAN_DIRECTORY) and any(term.lower() in text for term in VISIT+ ["北京","廈門","上海","赴中","赴陸"])
    if category=="military":
        return any(term.lower() in text for term in PLA) and bool(re.search(r"\d+\s*(?:架次|架|艘次|艘)",text) or any(x in text for x in ("國防部","偵獲","中線")))
    if category=="national-security":
        laws=any(x in text for x in ("國家安全法","國安法","反滲透法","國家機密","共諜"))
        process=any(x in text for x in ("偵查","偵辦","起訴","判決","定讞","不起訴","無罪","搜索","羈押"))
        return laws and process and (not expected or not host or host==expected or host.endswith("."+expected))
    if category=="maritime":
        topic=any(x in text for x in ("海警","海巡","海底電纜","海纜","金門海域","馬祖海域","海上民兵","東沙海域"))
        event=any(x in text for x in ("侵擾","損壞","中斷","調查","應處","執法","攔查","監控","說明"))
        return topic and event
    if category=="factcheck":
        if is_factcheck_listing(row):return False
        indicators=("查核結果","查證結果","事實查核","查核中心","事實釐清","逐一查證","查核報告","查證後")
        specific=any(x in text for x in indicators)
        official_factcheck=host.endswith(("tfc-taiwan.org.tw","mygopen.com")) and len(str(row.get("summary") or ""))>100
        return specific or official_factcheck
    if category=="cyber":
        if (host.endswith("tfc-taiwan.org.tw") or host.endswith("mygopen.com")) and not is_factcheck_listing(row):return True
        topic=any(x in text for x in ("網路攻擊","駭客攻擊","遭駭","資安漏洞","個資外洩","資料外洩","勒索軟體","釣魚郵件","ddos攻擊"))
        incident=any(x in text for x in ("遭駭","遭入侵","遭受網路攻擊","遭受駭客攻擊","個資外洩","資料外洩","漏洞遭利用","遭植入惡意程式","遭勒索","通報資安事件"))
        target=any(x in text for x in ("政府機關","公務機關","機關網站","關鍵基礎設施","企業系統","公司系統","資料庫","網站遭","伺服器","電信系統","民眾個資","用戶資料","使用者資料"))
        scope=any(x in text for x in ("台灣","臺灣","我國","台灣政府","我國政府","國內機關","國內企業","主管機關"))
        return topic and incident and target and scope
    if category=="policy":
        return any(x in text for x in ("兩岸","台海","中國對台","國台辦","陸委會","經濟協議"))
    if category=="news":
        return bool(classify(text))
    return bool(classify(text))

def is_factcheck_listing(row):
    title=str(row.get("title") or "")
    url=str(row.get("source_url") or row.get("url") or "")
    path=urllib.parse.urlsplit(url).path.lower()
    promo=("podcast","節目預告","活動報名","徵才","招募","募款","課程招生")
    return ("彙整頁面" in title or re.search(r"第\s*\d+\s*頁.*(?:總計|共\s*\d+\s*頁)",title) is not None or
            any(x in title.lower() for x in promo) or re.search(r"/(?:category|tag|author|page)/",path) is not None or
            (("tfc-taiwan.org.tw" in url.lower()) and re.search(r"/topics/(?:politics|society|health|technology)/?$",path) is not None))

def fetch_all():
    records=[]; successful=0
    # 來源健康分成上次成功時間與本次結果；一次無新資料不抹除歷史成功紀錄。
    try:
        previous=json.loads((ROOT/"data"/"source_health.json").read_text(encoding="utf-8"))
        SOURCE_LAST_SUCCESS.update({r.get("source_id",r.get("url")):r.get("last_success_at") for r in previous.get("data",[]) if r.get("last_success_at")})
    except Exception:pass
    SOURCE_HEALTH.clear()
    sources=[(label,url,kind,SOURCE_METADATA.get((label,url),{})) for label,url,kind in NEWS_FEEDS]
    for label,q in GOOGLE_NEWS_QUERIES:
        url="https://news.google.com/rss/search?q="+urllib.parse.quote(q)+"&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        sources.append((label,url,"news",SOURCE_METADATA.get((label,q),{})))
    def fetch_source(spec):
        source,url,kind,meta=spec
        # 每來源最多重試 3 次；短暫 429/5xx 或網路抖動不影響其他來源。
        last_error=None
        for attempt in range(3):
            try:
                req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PublicNewsDigest/1.0)"})
                with urllib.request.urlopen(req,timeout=SOURCE_TIMEOUTS.get(source,8)) as response:
                    body=response.read()
                    rows=parse_feed(body,source,kind)
                    accepted=[row for row in rows if query_accepts(row,meta)]
                    for row in accepted:
                        row.update({"source_id":meta.get("source_id",source),"source_type":meta.get("source_type","rss"),"is_primary_source":meta.get("is_primary_source",False),"source_category":meta.get("category","news")})
                    return source,url,accepted,len(rows),True,None,meta
            except ET.ParseError as exc:
                return source,url,[],0,False,"parse_failed",{}
            except urllib.error.HTTPError as exc:
                if exc.code in (404,410): return source,url,[],0,False,"service_stopped",{}
                last_error=exc
            except Exception as exc:
                last_error=exc
                if attempt<2:
                    import time
                    time.sleep(0.5*(2**attempt))
        print("Source unavailable; preserving existing records:",source,type(last_error).__name__,str(last_error)[:160])
        return source,url,[],0,False,type(last_error).__name__,{}
    workers=min(8,max(1,len(sources)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for _source,url,rows,fetched,ok,error,meta in pool.map(fetch_source,sources):
            records.extend(rows)
            successful+=int(ok)
            status=("success" if rows else "no_new_items") if ok else (error if error in ("parse_failed","service_stopped") else "connection_failed")
            checked=stamp(now());source_id=meta.get("source_id",_source)
            last_success=checked if ok else SOURCE_LAST_SUCCESS.get(source_id,"")
            SOURCE_HEALTH.append({"source_id":source_id,"source":_source,"url":url,"source_type":meta.get("source_type","rss"),"is_primary_source":bool(meta.get("is_primary_source",False)),"expected_domain":meta.get("expected_domain", ""),"last_checked_at":checked,"last_success_at":last_success,"records_fetched":fetched,"records_accepted":len(rows),"records_rejected":max(0,fetched-len(rows)),"rejection_reason":meta.get("rejection_reason","") if fetched>len(rows) else "","coverage_notes":meta.get("coverage_notes",""),"status":status,"records":len(rows),**({"error":error} if error else {})})
    return records,successful

def classify(text):
    """以具體事件語境分類，避免單一政治或查核詞將人物／一般新聞貼上國安標籤。"""
    value=str(text or "").lower()
    has=lambda terms:any(term.lower() in value for term in terms)
    red_claim=has(("紅色滲透","中共介選","境外勢力操弄","反滲透法案件","涉犯國安法","中資違法","統戰部介選","秘密接觸"))
    evidence=has(("官方指出","檢方起訴","檢察官起訴","法院判決","司法判決","調查局偵辦","國安局指出","主管機關表示","具體證據","新聞稿說明","公開判決"))
    if red_claim and evidence:return "台灣政黨與紅色滲透"
    if any(name.lower() in value for name,_,_ in POLITICIAN_DIRECTORY) and has(("赴中","赴陸","赴北京","赴上海","赴廈門","赴中參訪","赴中交流","赴陸參訪","赴陸交流","會見宋濤","出席海峽論壇","出席雙城論壇")):return "兩岸公開交流"
    cyber_topic=has(("網路攻擊","駭客攻擊","遭駭","資安漏洞","個資外洩","勒索軟體","釣魚郵件","ddos攻擊"))
    cyber_event=has(("遭駭","遭入侵","遭受網路攻擊","遭受駭客攻擊","個資外洩","資料外洩","漏洞遭利用","遭植入惡意程式","遭勒索","通報資安事件"))
    cyber_target=has(("政府機關","公務機關","機關網站","關鍵基礎設施","企業系統","公司系統","資料庫","網站遭","伺服器","電信系統","民眾個資","用戶資料","使用者資料"))
    taiwan_scope=has(("台灣","臺灣","我國","台灣政府","我國政府","國內機關","國內企業","主管機關"))
    if cyber_topic and cyber_event and cyber_target and taiwan_scope:return "網路資安與事實查核"
    factcheck_topic=has(("事實查核中心","mygopen","查核報告","查核結果","事實查核","查證結果","謠言查證","闢謠報告"))
    factcheck_evidence=has(("查核結果","查證結果","查核報告","查證後","查核中心指出","查核中心表示","事實查核中心"))
    if factcheck_topic and factcheck_evidence:return "網路資安與事實查核"
    travel=has(("赴中","赴陸","中國海關","海關盤查","旅遊警示","安全提醒","手機檢查","留置","失聯","台胞證")) and has(("提醒","警示","風險","盤查","留置","檢查","提醒","遭遇","安全","出差","旅行","旅遊"))
    if travel:return "旅遊與出差風險"
    business_topic=has(("台商","撤資","台幹","供應鏈移轉","中國經濟","稅務稽查","欠薪"))
    china_context=has(("中國","中共","大陸","兩岸","赴中","赴陸","中國市場","中國供應鏈","ecfa"))
    if business_topic and china_context:return "經商與就業實況"
    if has(("共機","共艦","國防部","軍演","臺海周邊","台海周邊","西南空域","海峽中線")):return "統戰與政策動態"
    if has(("國台辦","惠台","反間諜法","懲獨","統戰","兩岸政策","交流團","灰色地帶")):return "統戰與政策動態"
    return ""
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
    update_archive_index()

def update_archive_index():
    """分開列出新聞與事件封存月份，前端只請求實際存在的檔案。"""
    archive_root=ROOT/"data"/"archive"
    news_months=sorted({f"{p.parent.parent.name}/{p.parent.name}" for p in archive_root.glob("[0-9][0-9][0-9][0-9]/[0-9][0-9]/news.json")})
    event_months=sorted({f"{p.parent.parent.name}/{p.parent.name}" for p in archive_root.glob("[0-9][0-9][0-9][0-9]/[0-9][0-9]/events.json")})
    months=sorted(set(news_months+event_months))
    atomic_json(archive_root/"index.json",{"status":"success","updated_at":stamp(now()),"months":months,"news_months":news_months,"event_months":event_months})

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
    update_archive_index()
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
def normalize_digits(value):
    """Convert full-width digits and reliable Chinese integers; unsupported forms return None."""
    value=str(value or "").translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    if value.isdigit():return int(value)
    digits={"零":0,"〇":0,"一":1,"二":2,"兩":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9}
    if not value or any(ch not in digits and ch not in "十百千" for ch in value):return None
    total=0;section=0;number=0
    for ch in value:
        if ch in digits:number=digits[ch]
        elif ch=="十":section+=(number or 1)*10;number=0
        elif ch=="百":section+=(number or 1)*100;number=0
        elif ch=="千":section+=(number or 1)*1000;number=0
    return total+section+number

def _military_number(patterns,text):
    for pattern in patterns:
        match=re.search(pattern,text)
        if match:
            value=normalize_digits(match.group(1))
            if value is not None:return value,match.group(0)
    return None,""

def parse_military_indicators(text):
    """Extract aircraft, crossing, naval and official-vessel counts from daily public reports."""
    text=html.unescape(str(text or "")).translate(str.maketrans("０１２３４５６７８９，：；（）", "0123456789,:;()"))
    digits=r"([一二兩三四五六七八九十百千〇零\d]+)"
    # 數值必須與「共機」實體配對，避免把他國軍機或國軍採購數量當作觀測值。
    aircraft,e_air=_military_number((
        r"共機\s*"+digits+r"\s*架次", digits+r"\s*架次\s*共機",
        r"偵獲[^。；]{0,24}?共機\s*"+digits+r"\s*架次",
    ),text)
    # 「6架次共機越中線」是越線數，不能反推當日共機總架次。
    if e_air and re.search(r"\d+架次\s*共機[^。；，,]{0,12}(?:越中線|逾越|越過|侵擾)",text):
        aircraft,e_air=None,""
    crossing_words=r"(?:逾越|越過|越中線|逾中線|進入[^。；，,]{0,18}?(?:空域|防空識別區))"
    median,e_median=_military_number((
        r"(?:其中|計有|有)?\s*"+digits+r"\s*架次(?:\s*共機)?[^。；，,;()]{0,42}?"+crossing_words,
        crossing_words+r"[^。；，,;()]{0,30}?(?:計|共)?\s*"+digits+r"\s*架次",
    ),text)
    ships,e_ships=_military_number((r"共艦\s*"+digits+r"\s*(?:艘次|艘)",digits+r"\s*(?:艘次|艘)\s*共艦"),text)
    vessels,e_vessels=_military_number((digits+r"\s*艘\s*(?:公務船|公務艦|海警船)",r"(?:公務船|公務艦|海警船)\s*"+digits+r"\s*艘"),text)
    if aircraft is None and "未偵獲共機" in text:  # 官方明載未偵獲＝0架次，非未知
        aircraft,e_air=0,"未偵獲共機"
        if median is None:median,e_median=0,"未偵獲共機"
    evidence={key:value for key,value in (("aircraft",e_air),("median_line_or_adiz",e_median),("ships",e_ships),("official_vessels",e_vessels)) if value}
    return {"aircraft":aircraft,"median_line_or_adiz":median,"ships":ships,"official_vessels":vessels},evidence

def military_period(row):
    """Use the report's stated observation period; infer yesterday-to-today 06:00 only if explicit."""
    text=str(row.get("summary") or "")+" "+str(row.get("title") or "")
    # Accept ROC years (2-3 digits, optionally prefixed with 民國) and
    # four-digit Gregorian years; never truncate a Gregorian year to ROC.
    found=[]
    for match in re.finditer(r"(?<!\d)(?:民國\s*)?(\d{4}|\d{2,3})[年./-](\d{1,2})[月./-](\d{1,2})日?",text):
        yy,mm,dd=match.groups();year=int(yy)
        if year<1000:year+=1911
        try:found.append((dt.date(year,int(mm),int(dd)),match.start(),match.end()))
        except ValueError:pass
    parsed=[day for day,_,_ in found]
    start_day=end_day=None
    # Prefer the explicit "X至Y" observation window over any dated title
    # that precedes it, and only accept a forward, short window.
    for (first,_,first_end),(second,second_start,_) in zip(found,found[1:]):
        between=text[first_end:second_start]
        if re.search(r"至|到|~|～",between) and dt.timedelta(0)<second-first<=dt.timedelta(days=2):
            start_day,end_day=first,second;break
    if start_day is None and len(parsed)>=2:
        for first,second in zip(parsed,parsed[1:]):
            if dt.timedelta(0)<second-first<=dt.timedelta(days=2):
                start_day,end_day=first,second;break
    if start_day is None and len(parsed)==1:
        # 國防部「某日臺海周邊動態」標題指該日 06:00 起的觀測日。
        start_day=parsed[0];end_day=start_day+dt.timedelta(days=1)
    elif start_day is None and re.search(r"(?:昨天|昨日上午|自昨天)\s*(?:上午)?6時.{0,100}(?:今天|今早|至今天)\s*(?:上午)?6時",text):
        published=parse_date(row.get("published_at"))
        if not published:return None,None
        end_day=published.astimezone(dt.timezone(dt.timedelta(hours=8))).date();start_day=end_day-dt.timedelta(days=1)
    elif start_day is None:
        return None,None
    if not start_day<end_day:return None,None
    tz=dt.timezone(dt.timedelta(hours=8))
    return (dt.datetime.combine(start_day,dt.time(6),tzinfo=tz).astimezone(dt.timezone.utc),dt.datetime.combine(end_day,dt.time(6),tzinfo=tz).astimezone(dt.timezone.utc))

def is_pla_activity_report(row):
    text=str(row.get("title") or "")+" "+str(row.get("summary") or "")
    if not any(term in text for term in ("共機","共艦","臺海周邊海、空域動態","台海周邊海、空域動態")):return False
    if any(term in text for term in PLA_EXCLUDE):return False
    numbers,_=parse_military_indicators(text)
    has_count=any(numbers[key] is not None for key in ("aircraft","ships","official_vessels"))
    context=any(term in text for term in ("偵獲","周邊活動","海、空域動態","海空域動態","嚴密監控"))
    return has_count and context and military_period(row)[1] is not None

def is_pla_board_report(row):
    """共機看板只收國防部海空域動態公告與明確共機/共艦擾台報導。

    單純提到無人機、共艦或國防部（俄烏戰爭、MQ-9B、教召、預算等）不入看板。
    """
    row=row or {}
    title=str(row.get("title") or "");summary=str(row.get("summary") or "");text=title+" "+summary
    sources=row.get("sources") if isinstance(row.get("sources"),list) else []
    source_text=" ".join([str(row.get("source") or "")]+[str(x.get("name") or "")+" "+str(x.get("url") or "") for x in sources if isinstance(x,dict)])
    host=(urllib.parse.urlsplit(str(row.get("url") or row.get("source_url") or "")).hostname or "").lower()
    official=("mnd.gov.tw" in host or "mnd.gov.tw" in source_text or "國防部" in source_text or "空軍" in source_text)
    if official and re.search(r"海、?空域動態|臺海周邊.*動態|台海周邊.*動態",title):return True
    return is_pla_activity_report(row)

def parse_military_observation(row):
    if not is_pla_activity_report(row):return None
    text=str(row.get("title") or "")+" "+str(row.get("summary") or "")
    start,end=military_period(row);indicators,evidence=parse_military_indicators(text)
    host=(urllib.parse.urlsplit(str(row.get("url") or row.get("source_url") or "")).hostname or "").lower()
    source_type="official" if host.endswith("mnd.gov.tw") else "media_citing_official"
    areas=[]
    for term,label in (("海峽中線","海峽中線"),("中線","中線"),("北部","北部空域"),("中部","中部空域"),("西南","西南空域"),("東部","東部空域"),("無人機","無人機")):
        if term in text and label not in areas:areas.append(label)
    response="、".join(term for term in ("任務機","岸置飛彈系統","廣播驅離","防空飛彈追監","嚴密監控與應處") if term in text)
    url=norm_url(row.get("url") or row.get("source_url") or "")
    return {"id":"mil_"+end.strftime("%Y%m%d%H%M"),"observation_date":end.astimezone(dt.timezone(dt.timedelta(hours=8))).date().isoformat(),"period_start":stamp(start),"period_end":stamp(end),
        "aircraft":indicators["aircraft"],"ships":indicators["ships"],"official_vessels":indicators["official_vessels"],"median_line_or_adiz":indicators["median_line_or_adiz"],
        "activity_areas":areas,"response_summary":response or "原始來源未提供明確應處文字","source_name":row.get("source") or "公開來源","source_url":url,
        "source_type":source_type,"verification_status":"官方原始公告" if source_type=="official" else "媒體引述官方數據；待直接公告交叉核對","published_at":row.get("published_at"),"updated_at":stamp(now()),
        "field_sources":{key:{"source_url":url,"evidence":value} for key,value in evidence.items()},"corrections":[]}

def merge_military_daily(old_rows,new_rows):
    """Merge by exact observation window; never sum duplicate outlets or overwrite known values with null."""
    merged={}
    for row in list(old_rows or [])+list(new_rows or []):
        if not isinstance(row,dict) or not row.get("period_start") or not row.get("period_end"):continue
        key=(row["period_start"],row["period_end"]);current=merged.get(key)
        if current is None:merged[key]=dict(row);continue
        official=row.get("source_type")=="official";previous_official=current.get("source_type")=="official"
        if official and not previous_official:
            replacement=dict(current);replacement.update({k:v for k,v in row.items() if v is not None and v!=""})
            if current.get("source_url")!=row.get("source_url"):
                replacement.setdefault("corrections",[]).append({"at":stamp(now()),"reason":"同一統計期間新增官方原始公告，更新來源優先序","previous_source_url":current.get("source_url"),"source_url":row.get("source_url")})
            merged[key]=replacement;continue
        target=merged[key]
        if official and previous_official and row.get("source_url")==target.get("source_url"):
            for field in ("aircraft","ships","official_vessels","median_line_or_adiz"):
                new_value=row.get(field)
                if new_value is None:continue
                old_value=target.get(field)
                if old_value is not None and old_value!=new_value:
                    target.setdefault("corrections",[]).append({"at":stamp(now()),"field":field,"previous_value":old_value,"new_value":new_value,"source_url":row.get("source_url"),"note":"同一官方原始公告更新統計值，以最新公告內容更正"})
                target[field]=new_value
                if field in row.get("field_sources",{}):target.setdefault("field_sources",{})[field]=row["field_sources"][field]
            for field in ("activity_areas","response_summary","verification_status","published_at","updated_at"):
                if row.get(field) not in (None,"",[]):target[field]=row[field]
            continue
        for field in ("aircraft","ships","official_vessels","median_line_or_adiz"):
            if target.get(field) is None and row.get(field) is not None:
                target[field]=row[field];target.setdefault("field_sources",{})[field]=row.get("field_sources",{}).get(field,{"source_url":row.get("source_url"),"evidence":"備援來源"})
            elif target.get(field) is not None and row.get(field) is not None and target[field]!=row[field]:
                target.setdefault("corrections",[]).append({"at":stamp(now()),"field":field,"previous_value":target[field],"new_value":row[field],"previous_source_url":target.get("source_url"),"source_url":row.get("source_url"),"note":"來源數字不一致，保留優先來源數值並記錄差異"})
    return sorted(merged.values(),key=lambda row:row["period_end"],reverse=True)

def make_special(records):
    pla=[]; politicians=[]; cyber=[]
    party_words={
        "中國國民黨":["中國國民黨","國民黨","朱立倫","傅崐萁","夏立言","連勝文","馬英九","蔣萬安","盧秀燕","侯友宜","張榮恭","李乾龍","陳玉珍","鄭天財","黃敏惠","柯志恩"],
        "台灣民眾黨":["台灣民眾黨","民眾黨","柯文哲","黃國昌","黃珊珊","陳昭姿","張啟楷","蔡壁如"],
        "民主進步黨":["民主進步黨","民進黨","賴清德","鄭文燦","蕭美琴","陳其邁","林佳龍","沈伯洋"],
    }
    travel_context=("赴北京","赴上海","赴廈門","赴中參訪","赴陸參訪","赴中交流","赴陸交流","訪問北京","會見宋濤","與宋濤會見","出席海峽論壇","出席雙城論壇","赴中訪問","赴陸訪問","抵達北京")
    substantive=list(travel_context)
    for x in records:
        text=x.get("title","")+" "+x.get("summary",""); cat=x.get("category","")
        if is_pla_activity_report(x):
            parsed=parse_military_observation(x)
            if parsed:
                x["indicators"]={key:parsed.get(key) for key in ("aircraft","median_line_or_adiz","ships","official_vessels")}
                x["activity_areas"]=parsed["activity_areas"]
                x["response_summary"]=parsed["response_summary"]
                x["military_observation_id"]=parsed["id"]
                x["field_sources"]=parsed["field_sources"]
                pla.append(x)
        named_people=[(name,party,public_role) for name,party,public_role in POLITICIAN_DIRECTORY if name in text]
        has_person_or_role=bool(named_people) or any(w in text for w in POLITICIAN) or any(w in text for w in ("國民黨代表","民進黨代表","民眾黨代表","中國國民黨","台灣民眾黨","民主進步黨"))
        # 僅明確赴中行程／會見／參會句型入選；「是否赴中」等評論不計。
        has_contact_context=any(w in text for w in travel_context)
        if has_person_or_role and has_contact_context:
            title_text=x.get("title","")
            tags=[party for party,words in party_words.items() if any(w in title_text for w in words)]
            for name,party,_public_role in named_people:
                if name not in title_text: continue
                if party not in tags:tags.append(party)
            # 民進黨相關新聞僅在內容描述實際交流、論壇、參訪或正式會見時納入。
            if "民主進步黨" in tags and not any(w in title_text for w in substantive): tags.remove("民主進步黨")
            if not tags and any(w in text for w in ("無黨籍","里長","村里長","宗教交流","宮廟","同鄉會","縣市議員")):
                tags=["無黨籍／地方團體／未能判定"]
            if tags:
                x["party_tags"]=tags;x["party_tag"]="#"+tags[0];x["itinerary_tag"]=visit_label(text);x["contact_types"]=visit_contact_types(text);politicians.append(x)
        is_factcheck_source=any(token in (str(x.get("source") or "")+" "+str(x.get("source_url") or x.get("url") or "")).lower() for token in ("tfc-taiwan.org.tw","mygopen.com","台灣事實查核中心","mygopen"))
        if classify(text)=="網路資安與事實查核" and not is_factcheck_listing(x) and not is_factcheck_source:
            cyber_type="網路資安攻擊" if any(w in text for w in ("遭駭","遭攻擊","個資外洩","勒索軟體","漏洞遭利用")) else "待查證資安報導"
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
            if (not x.get("summary") or x["thumbnail_url"]==PLACEHOLDER) and (not last_enriched or now()-last_enriched>dt.timedelta(hours=24)) and len(enrichment)<200:
                enrichment.append(x)
            category=classify(x.get("title","")+" "+x.get("summary",""))
            if category:
                x["category"]=category;x["classification_status"]="依事件與公開來源規則分類"
            else:
                # 對既有30日資料撤除錯誤主題標籤，但保留原報導，避免資料來源修正造成歷史消失。
                x["category"]="待分類公開報導";x["classification_status"]="未通過現行專題收錄條件；不作政治或國安歸因"
            rows.append(x)
    enrichment.sort(key=lambda x:parse_date(x.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    enrichment=enrichment[:40]
    def enrich(item):
        try:return item,page_meta(item["url"]),None
        except Exception as exc:return item,("", ""),exc
    if enrichment:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8,len(enrichment))) as pool:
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
        "military_daily.json":("id","observation_date","period_start","period_end","aircraft","ships","official_vessels","median_line_or_adiz","activity_areas","source_name","source_url","source_type","verification_status","field_sources","corrections"),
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
        if name=="military_daily.json":
            for field in ("aircraft","ships","official_vessels","median_line_or_adiz"):
                value=row.get(field)
                if value is not None and (not isinstance(value,int) or value<0):raise ValueError(f"{name}[{index}].{field} must be null or a non-negative integer")
            if not row.get("period_start") or not row.get("period_end") or not str(row.get("source_url") or "").startswith("https://"):
                raise ValueError(f"{name}[{index}] requires a time window and HTTPS source URL")
        if name in ("events.json","national_security.json","maritime.json"):
            if row.get("category") not in ("軍事動態","國安案件","海域安全","資安事件","經濟措施","兩岸交流","事實查核","法律與國際地位","國際台海情勢","公開交流活動","資訊操弄公開報導"):raise ValueError(f"{name}[{index}].category is invalid")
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
        if is_factcheck_listing(row):continue
        if row.get("category")=="軍事動態" and not is_pla_board_report(row):continue
        category=""
        source_host=(urllib.parse.urlsplit(row.get("source_url") or row.get("url") or "").hostname or "").lower()
        factcheck_host=source_host.endswith(("tfc-taiwan.org.tw","mygopen.com"))
        factcheck_signals=any(term in text.lower() for term in ("事實查核","查核中心","查核報告","查核結果","查證結果","闢謠報告"))
        factcheck_listing=is_factcheck_listing(row)
        if row.get("record_type")=="national_security" or (any(term in text for term in national_terms) and any(term in text for term in case_terms)):category="國安案件"
        elif any(term in text for term in maritime_terms):category="海域安全"
        elif row.get("record_type")=="maritime":category="海域安全"
        elif factcheck_host and factcheck_signals and not factcheck_listing:category="事實查核"
        else:
            strict_category=classify(text)
            if strict_category=="網路資安與事實查核":
                category="事實查核" if factcheck_signals and not factcheck_listing else ("資安事件" if not factcheck_listing else "")
            else:category={"兩岸公開交流":"兩岸交流","經商與就業實況":"經濟措施"}.get(strict_category,"")
            if not category and is_pla_board_report(row):category="軍事動態"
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
        case_id=row.get("case_id") or extract_case_id(text)
        stable_id=row.get("id") or ("case_"+hashlib.sha256((category+"|"+case_id).encode("utf-8")).hexdigest()[:16] if case_id else "evt_"+hashlib.sha256((category+"|"+title_key(title)+"|"+date_key).encode("utf-8")).hexdigest()[:16])
        judicial_status=row.get("judicial_status") or judicial
        event={"id":stable_id,"case_id":case_id,"title":title,"category":category,"subcategory":row.get("risk_type") or row.get("itinerary_tag") or "","event_date":date,"published_at":row.get("published_at"),"summary":clean_summary(summary) or title,"sources":[{"name":row.get("source") or "來源未提供","url":url,"published_at":row.get("published_at")}],"evidence_level":row.get("evidence_level") or evidence,"verification_status":row.get("verification_status") or verification,"attribution_status":row.get("attribution_status") or attribution,"judicial_status":judicial_status,"judicial_history":row.get("judicial_history",[]),"related_event_ids":[],"first_seen_at":row.get("fetched_at") or stamp(now()),"last_updated_at":stamp(now()),"corrections":[]}
        prior=next((e for e in groups if same_public_event(e,event)),None)
        if prior:
            if url not in [s["url"] for s in prior["sources"]]:prior["sources"].append(event["sources"][0])
            if evidence=="A":prior["evidence_level"]="A";prior["verification_status"]="官方公開資料"
            if event["judicial_status"]!="未提供":prior["judicial_status"]=event["judicial_status"]
            prior["last_updated_at"]=stamp(now())
        else:groups.append(event)
    groups.sort(key=lambda e:parse_date(e.get("event_date") or e.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return groups[:MAX_ITEMS]

def extract_case_id(text):
    match=re.search(r"(\d{3,4}\s*年度\s*[\w\u3400-\u9fff]*?\s*字\s*第?\s*\d+\s*號)",str(text or ""))
    return re.sub(r"\s+","",match.group(1)) if match else None
def same_public_event(left,right):
    if left.get("id") and left.get("id")==right.get("id"):return True
    left_case=left.get("case_id") or extract_case_id(left.get("title","")+" "+left.get("summary",""))
    right_case=right.get("case_id") or extract_case_id(right.get("title","")+" "+right.get("summary",""))
    if left_case or right_case:return bool(left_case and left_case==right_case)
    left_urls={norm_url(x.get("url","")) for x in left.get("sources",[]) if isinstance(x,dict)}
    right_urls={norm_url(x.get("url","")) for x in right.get("sources",[]) if isinstance(x,dict)}
    if left_urls.intersection(right_urls):return True
    case_pattern=r"\d{3,4}\s*年度\s*[\w\u3400-\u9fff]*\s*字\s*第?\s*\d+\s*號"
    a=re.search(case_pattern,left.get("title","")+" "+left.get("summary",""));b=re.search(case_pattern,right.get("title","")+" "+right.get("summary",""))
    if a or b:return bool(a and b and re.sub(r"\s+","",a.group())==re.sub(r"\s+","",b.group()))
    if left.get("category")!=right.get("category") or title_similarity(left.get("title"),right.get("title"))<0.84:return False
    a_date=parse_date(left.get("published_at"));b_date=parse_date(right.get("published_at"))
    return bool(a_date and b_date and abs((a_date-b_date).total_seconds())<=5*86400)

def merge_event_records(old,new,keep_history=False):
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
    if not keep_history:
        merged=[x for x in merged if (parse_date(x.get("published_at")) or parse_date(x.get("first_seen_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc))>=cutoff]
    merged.sort(key=lambda x:parse_date(x.get("event_date") or x.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return merged[:1000 if keep_history else MAX_ITEMS]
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
def is_relevant_factcheck(item):
    """僅保留與兩岸、國安、台灣選舉錯假訊息或資安事件直接相關的查核內容。"""
    title=str(item.get("title") or "").lower()
    text=" ".join(str(item.get(key) or "") for key in ("title","claim","explanation","summary")).lower()
    if any(term in title for term in ("podcast","活動報名","講座活動","徵才","招募會員","募款")):
        return False
    security_terms=("中國海關","中國","中共","兩岸","台海","國台辦","統戰","境外勢力","國安","國家安全","國防","共機","共艦","間諜","滲透","對台","反滲透")
    election_terms=("選舉","投票","選務","作票","介選")
    misinformation_terms=("假訊息","錯假訊息","謠言","網傳","網路流傳","不實","造假","查核","澄清","闢謠")
    cyber_terms=("深偽","deepfake","認知作戰","網軍","駭客攻擊","網路攻擊","資安威脅","個資外洩","ai變造","藍色天空1010")
    has=lambda terms:any(term.lower() in text for term in terms)
    return has(security_terms) or (has(election_terms) and has(misinformation_terms)) or has(cyber_terms)

def merge_factchecks(old,new,successful):
    """保留近 30 日資料；Feed/HTML 同時失敗或回傳空集合時絕不清空既有查核紀錄。"""
    by={norm_url(x.get("url","")):sanitize_factcheck(x) for x in old if norm_url(x.get("url","")) and is_relevant_factcheck(x)}
    if successful and new:
        for item in new:
            url=norm_url(item.get("url",""))
            if not url or not is_relevant_factcheck(item):continue
            item=sanitize_factcheck(item);item["url"]=url
            previous=by.get(url,{})
            for key in ("claim","explanation","thumbnail_url","published_at","verdict"):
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
    return f'<article class="card" data-category="{esc(x.get("category"))}" data-search="{esc(x.get("title","")+" "+x.get("source", ""))}"><div class="badges"><span class="media-tag">{"影音" if video else "新聞"}</span><span class="tag category-tag">{esc(x.get("category"))}</span>{extra}</div><div class="imagebox"><a href="{esc(link)}" target="_blank" rel="noopener noreferrer" aria-label="開啟原始報導：{esc(x.get("title"))}"><img src="{esc(image)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.onerror=null;this.src=\'{PLACEHOLDER}\';this.nextElementSibling.textContent=\'示意圖\';"><span class="img-credit">{"示意圖" if image==PLACEHOLDER else esc(x.get("source") or "")}</span></a>{preview}</div><div class="body"><h3 class="title"><a href="{esc(link)}" target="_blank" rel="noopener noreferrer">{esc(x.get("title"))}</a></h3>{summary}<div class="foot"><span>{esc(x.get("source"))}</span><time datetime="{esc(x.get("published_at"))}">{when}</time></div><a class="read" href="{esc(link)}" target="_blank" rel="noopener noreferrer">閱讀原始報導 ↗</a></div></article>'
def verdict_class(verdict):
    if verdict in ("錯誤","不實"):return "verdict-red"
    if verdict in ("部分錯誤","證據不足","查核中"):return "verdict-amber"
    return "verdict-teal"
def factcheck_card_markup(item):
    item=sanitize_factcheck(item)
    date=parse_date(item.get("published_at")) or now();when=date.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")
    verdict=f'<span class="verdict {verdict_class(item["verdict"])}">{esc(item["verdict"])}</span>' if item.get("verdict") else ""
    blocks=""
    if item.get("claim"):blocks+=f'<h4>網傳說法</h4><p>{esc(item["claim"])}</p>'
    if item.get("explanation"):blocks+=f'<h4>查核／報導說明</h4><p>{esc(item["explanation"])}</p>'
    content=f'<div class="factcheck-content">{blocks}</div>' if blocks else ""
    return f'<article class="factcheck-card"><div class="factcheck-card-head">{verdict}<time datetime="{esc(item.get("published_at"))}">{when}</time></div><h3>{esc(item.get("title"))}</h3>{content}<div class="factcheck-footer"><span>{esc(item.get("source") or "公開媒體")}</span><a class="read" href="{esc(item.get("url"))}" target="_blank" rel="noopener noreferrer">查看原始報導 ↗</a></div></article>'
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
        key=str(row.get("observation_date") or "")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}",key) and key not in by_day:by_day[key]=row
    days=[(today-dt.timedelta(days=i)).isoformat() for i in range(6,-1,-1)]
    values=[]
    for day in days:
        row=by_day.get(day,{})
        values.extend([v for v in (row.get("aircraft"),row.get("ships")) if isinstance(v,(int,float))])
    max_value=max(values+[1]);svg=['<svg class="trend-chart" viewBox="0 0 700 210" role="img" aria-label="近七日公開報導所列共機架次與共艦艘次趨勢"><text x="12" y="18">每日最新公開數值；來源未提供者不繪製長條</text>']
    for i,day in enumerate(days):
        row=by_day.get(day,{});metrics=row;x=38+i*94
        for value,offset,klass in ((metrics.get("aircraft"),0,"trend-bars"),(metrics.get("ships"),30,"trend-ships")):
            if isinstance(value,(int,float)):
                height=max(2,value/max_value*118);y=166-height
                svg.append(f'<rect x="{x+offset}" y="{y:.1f}" width="26" height="{height:.1f}" rx="4" class="{klass}"/><text x="{x+offset+13}" y="{y-5:.1f}" text-anchor="middle">{value}</text>')
        svg.append(f'<text x="{x+24}" y="190" text-anchor="middle">{day[5:]}</text>')
    svg.append('</svg><div class="trend-legend"><span>共機架次</span><span class="ships">共艦艘次</span></div>')
    recent=[row for row in rows if row.get("observation_date") in days]
    reports=[]
    for row in recent[:7]:
        date=parse_date(row.get("observation_date")) or now();amount=row.get("aircraft")
        label=(str(amount)+" 架次") if amount is not None else "共機未提供"
        reports.append(f'<p><time datetime="{esc(row.get("period_end"))}">{date.strftime("%Y/%m/%d")}</time>｜{label}｜{esc(row.get("source_name"))} <a href="{esc(row.get("source_url"))}" target="_blank" rel="noopener noreferrer">原始公告</a></p>')
    return "".join(svg)+("".join(reports) if reports else '<p class="muted">目前沒有近 7 日可列出的報導；尚無資料不代表沒有相關活動。</p>')

def pla_history_markup():
    """月報口徑與每日新聞分開；只繪製官方表列月份，缺漏不補零。"""
    try:payload=json.loads((ROOT/"data"/"pla_history.json").read_text(encoding="utf-8"))
    except Exception:payload={}
    rows=payload.get("data",[]) if isinstance(payload,dict) else []
    valid=sorted([row for row in rows if isinstance(row.get("aircraft_sorties"),int)],key=lambda row:row.get("period_start",""))
    if not valid:return '<p class="empty">官方月統計尚未取得。</p>'
    width=700;height=250;left=38;bottom=203;chart_h=166;max_value=max(row["aircraft_sorties"] for row in valid);gap=(width-left-12)/len(valid);bar_w=max(8,gap*.62);items=[]
    for index,row in enumerate(valid):
        x=left+index*gap+2;y=bottom-row["aircraft_sorties"]/max_value*chart_h;label=row.get("period_start","")[:7]
        items.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bottom-y:.1f}" rx="3" fill="var(--brand)"><title>{esc(label)}：共機{row["aircraft_sorties"]}架次；逾中線{row.get("median_line_aircraft_sorties","未提供")}架次</title></rect>')
        if index%3==0 or index==len(valid)-1:items.append(f'<text x="{x:.1f}" y="222" font-size="10" fill="currentColor" transform="rotate(-35 {x:.1f} 222)">{esc(label)}</text>')
    chart=f'<svg class="trend-chart" viewBox="0 0 {width} {height}" role="img" aria-label="國防部官方報告共機月架次，資料期間2023年9月至2025年8月"><line x1="{left}" y1="{bottom-chart_h}" x2="{left}" y2="{bottom}" stroke="currentColor"/><line x1="{left}" y1="{bottom}" x2="{width-6}" y2="{bottom}" stroke="currentColor"/><text x="{left}" y="18" font-size="12" fill="currentColor">共機月架次（最高 {max_value}）</text>{"".join(items)}</svg>'
    aggregate="".join(f'<p><b>另列官方期間累計（不併入月表）：</b>{esc(item.get("period_start"))} 至 {esc(item.get("period_end"))}，逾中線／進入西南與東部空域 {esc(item.get("aircraft_cross_median_or_enter_southwest_east_sorties"))} 架次；作戰艦駛入應變區 {esc(item.get("operational_ships_sorties"))} 艘次。<a href="{esc(item.get("source_url"))}" target="_blank" rel="noopener noreferrer">來源 ↗</a></p>' for item in payload.get("official_aggregates",[]))
    coverage=payload.get("coverage",{});pct=coverage.get("coverage_percent",0)
    return f'<h3>國防部官方報告月統計</h3><p>實際資料 {len(valid)} 個月；2022年至今完整月份涵蓋 {esc(pct)}%（缺漏月不補零）。月表共艦、公務／海警船欄是每日平均整數，與架次及期間累計採不同口徑。</p>{chart}{aggregate}<p><a href="data/pla_history.json">下載完整月資料與涵蓋率 JSON ↗</a> · <a href="https://www.mnd.gov.tw/newupload/ndr/114/114ndr.pdf#page=35" target="_blank" rel="noopener noreferrer">國防部114年國防報告書 ↗</a></p>'
def front_time(row):
    d=parse_date(row.get("published_at")) or now();return d.astimezone(dt.timezone(dt.timedelta(hours=8)))
def front_lead_markup(news,pla):
    lead=None
    for row in pla:
        if any(k in str(row.get("title") or "") for k in ("共機","軍機","擾台","共艦")):lead=row;break
    if lead is None and pla:lead=pla[0]
    if lead is None and news:lead=news[0]
    if lead is None:return '<p class="empty">目前沒有可列出的頭條報導。</p>'
    when=front_time(lead).strftime("%m/%d %H:%M")
    summary="" if summary_redundant(lead.get("summary"),lead.get("title"),lead.get("source")) else f'<p class="front-summary">{esc(lead.get("summary"))}</p>'
    image=lead.get("thumbnail_url") or ""
    img_html=f'<a class="front-lead-img" href="{esc(lead.get("url"))}" target="_blank" rel="noopener noreferrer"><img src="{esc(image)}" alt="" loading="eager" referrerpolicy="no-referrer" onerror="this.closest(\'.front-lead-img\').remove()"><span class="img-credit">{esc(lead.get("source") or "")}</span></a>' if image and "news-placeholder" not in image else ""
    return (f'<article class="front-lead">{img_html}'
      f'<p class="front-kicker">焦點頭條 · 台海動態</p><h2 class="front-lead-title"><a href="{esc(lead.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(lead.get("title"))}</a></h2>{summary}'
      f'<p class="front-meta">{esc(lead.get("source") or "公開來源")} · {when} · <a href="{esc(lead.get("url"))}" target="_blank" rel="noopener noreferrer">原始公告可查證 ↗</a></p></article>')
def front_ticker_markup(news):
    rows=unique_public_items(sorted(news,key=lambda r:parse_date(r.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True))[:8]
    if not rows:return '<span class="ticker-item">目前沒有快訊。</span>'
    return "".join(f'<a class="ticker-item" href="{esc(r.get("url"))}" target="_blank" rel="noopener noreferrer"><time datetime="{esc(r.get("published_at"))}">{front_time(r).strftime("%H:%M")}</time>{esc(r.get("title"))}</a>' for r in rows)
def front_latest_markup(news):
    rows=unique_public_items(sorted(news,key=lambda r:parse_date(r.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True))[:4]
    if not rows:return '<li class="empty">目前沒有最新消息。</li>'
    out=[]
    for row in rows:
        d=front_time(row);today=now().astimezone(dt.timezone(dt.timedelta(hours=8))).date()
        label=d.strftime("%H:%M") if d.date()==today else d.strftime("%m/%d")
        cat=str(row.get("category") or "重點新聞").replace("兩岸公開交流","台灣與中國交流")
        bar="bar-threat" if any(k in cat for k in ("統戰","共機","滲透","威脅")) else "bar-brand"
        out.append(f'<li class="pick-item"><span class="pick-bar {bar}"></span><div class="pick-body"><p class="pick-cat">{esc(cat)}</p><h3 class="pick-title"><a href="{esc(row.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(row.get("title"))}</a></h3><p class="front-meta">{esc(row.get("source") or "公開來源")} · {label}</p></div></li>')
    return "".join(out)
def front_cards_markup(news,factchecks):
    specs=[("赴中風險","旅遊與出差風險","tag-red"),("台灣與中國交流","兩岸公開交流","tag-blue"),("統戰政策","統戰與政策動態","tag-red"),("政黨滲透","台灣政黨與紅色滲透","tag-blue"),("經商就業","經商與就業實況","tag-green")]
    out=[]
    for label,cat,cls in specs:
        row=next((r for r in news if r.get("category")==cat),None)
        if row:out.append(f'<article class="front-card"><span class="front-tag {cls}">{label}</span><h3><a href="{esc(row.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(row.get("title"))}</a></h3><p class="front-meta">{esc(row.get("source") or "")} · {front_time(row).strftime("%m/%d %H:%M")}</p></article>')
    if factchecks:
        row=factchecks[0]
        out.append(f'<article class="front-card"><span class="front-tag tag-green">事實查核</span><h3><a href="{esc(row.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(row.get("title"))}</a></h3><p class="front-meta">{esc(row.get("source") or "")} · {front_time(row).strftime("%m/%d %H:%M")}</p></article>')
    return "".join(out) or '<p class="empty">目前沒有分類新聞。</p>'
def front_data_markup(news,military_daily,visits=None,updated=None):
    latest=sorted(military_daily or [],key=lambda r:r.get("period_end") or "",reverse=True)
    row=latest[0] if latest else {}
    aircraft=row.get("aircraft");cross=row.get("median_line_or_adiz")
    weekly=recent_public_items(news,7)
    counts={}
    for item in weekly:counts[item.get("category","未分類")]=counts.get(item.get("category","未分類"),0)+1
    detail=" · ".join(f'{k.replace("與政策動態","政策").replace("公開交流","交流").replace("與就業實況","就業")} {v}' for k,v in list(counts.items())[:3])
    upd=(parse_date(updated) or now()).astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d")
    obs=str(row.get("observation_date") or "尚未取得").replace("-","/")
    stale=""
    try:
        days=(dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()-dt.date.fromisoformat(str(row.get("observation_date")))).days
        if days>3:stale=f"（資料延遲：最新統計日距今 {days} 天，請以國防部原始公告為準）"
    except (TypeError,ValueError):pass
    party_total=sum(x.get("count",0) for x in party_counts(visits or []))
    conclusion=(f'<p class="ai-summary">截至 {upd}，本站近 30 日共收錄 {len(news)} 則台灣安全與中國影響力相關公開報導；'
      f'依據國防部／空軍公開資料，最新統計日 {obs} 共偵獲共機 {esc(aircraft if aircraft is not None else "未提供")} 架次、共艦 {esc(row.get("ships") if row.get("ships") is not None else "未提供")} 艘次{stale}；'
      f'近 30 日去重後台灣政黨與政治人物公開對中接觸報導共 {party_total} 則。統計僅反映本站已收錄公開資訊，每則均附原始來源供查證。</p>')
    return (conclusion+f'<a class="front-data-card" href="#pla-title"><span>最新偵獲共機</span><strong>{esc(aircraft if aircraft is not None else "未提供")} <small>架次</small></strong><small>逾越中線／相關空域 {esc(cross if cross is not None else "未提供")} · {esc(row.get("observation_date") or "")}</small></a>'
      f'<a class="front-data-card" href="#weekly-digest"><span>近 7 日收錄報導</span><strong>{len(weekly)} <small>則</small></strong><small>{esc(detail)}</small></a>'
      '<a class="front-data-card" href="#pretrip-checklist"><span>赴中行前查核</span><strong>12 <small>項清單</small></strong><small>點此開始勾選準備</small></a>')
def front_category_markup(news):
    rows=[r for r in news if r.get("category")=="統戰與政策動態"][:5]
    if not rows:return '<p class="empty">目前沒有統戰與政策動態報導。</p>'
    out=[]
    for row in rows:
        image=row.get("thumbnail_url") or ""
        thumb=f'<a class="front-thumb" href="{esc(row.get("url"))}" target="_blank" rel="noopener noreferrer" aria-label="開啟原始報導：{esc(row.get("title"))}"><img src="{esc(image)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.closest(\'.front-thumb\').remove()"><span class="img-credit">{esc(row.get("source") or "")}</span></a>' if image and "news-placeholder" not in image else '<span class="pick-bar bar-threat"></span>'
        out.append(f'<article class="front-row{" text-only" if not image or "news-placeholder" in image else ""}">{thumb}<div><h3><a href="{esc(row.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(row.get("title"))}</a></h3><p class="front-meta">{esc(row.get("source") or "")} · {front_time(row).strftime("%m/%d %H:%M")}</p></div></article>')
    return "".join(out)

def render_site(news,pla,visits,cyber,factchecks,ranking,updated,military_daily=None):
    # 首頁、摘要與 SEO 預渲染排除未通過專題範圍的舊報導；原始 news.json 仍保留供追溯。
    news=[row for row in news if row.get("category")!="待分類公開報導"]
    pla=[row for row in (pla or []) if is_pla_board_report(row)]
    p=ROOT/"index.html";s=p.read_text(encoding="utf-8")
    sections=section_markup("最新彙整",news,"news-list")+section_markup("共機擾台動態專區",pla,"pla-news")+section_markup("台灣政治人物赴中訊息專區",visits,"visit-news")+section_markup("數位安全與資訊查核（僅列具公開來源佐證資料）",cyber,"cyber-news")
    s=re.sub(r"<!-- GENERATED_SECTIONS_START -->.*?<!-- GENERATED_SECTIONS_END -->", "<!-- GENERATED_SECTIONS_START -->\n"+sections+"\n<!-- GENERATED_SECTIONS_END -->",s,flags=re.S)
    factcheck_html="".join(factcheck_card_markup(item) for item in factchecks[:12]) or '<p class="empty">目前沒有可顯示的查核報告；資料來源暫停時，系統會保留最近成功收錄內容。</p>'
    s=replace_marker(s,"FACTCHECK",factcheck_html)
    ranking_html="".join(politician_card_markup(item) for item in ranking) or '<p class="empty">近 30 日尚無符合條件的公開接觸報導。</p>'
    s=replace_marker(s,"POLITICIAN_RANKING",ranking_html)
    faq_markup="".join(f'<details><summary>{esc(question)}</summary><p>{esc(answer)}</p></details>' for question,answer in FAQ_ITEMS)
    s=re.sub(r"<!-- GENERATED_FAQ_START -->.*?<!-- GENERATED_FAQ_END -->", "<!-- GENERATED_FAQ_START -->"+faq_markup+"<!-- GENERATED_FAQ_END -->",s,count=1,flags=re.S)
    military_daily=sorted(military_daily or [],key=lambda row:row.get("period_end") or "",reverse=True)
    latest=military_daily[0] if military_daily else {}; nums=latest
    source_url=esc(latest.get("source_url") or "")
    period_start=parse_date(latest.get("period_start"));period_end=parse_date(latest.get("period_end"))
    tz=dt.timezone(dt.timedelta(hours=8))
    period=(period_start.astimezone(tz).strftime("%Y/%m/%d %H:%M") if period_start else "")+" – "+(period_end.astimezone(tz).strftime("%Y/%m/%d %H:%M") if period_end else "")
    stale_days=None
    if latest.get("observation_date"):
        try:stale_days=(dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()-dt.date.fromisoformat(str(latest["observation_date"]))).days
        except ValueError:stale_days=None
    delay_badge=f'<p class="data-delay" role="status">⚠ 資料延遲：最新統計距今 {stale_days} 天，官方公告尚未更新或擷取異常，請以原始來源為準。</p>' if stale_days is not None and stale_days>3 else ""
    dashboard=(delay_badge+f'<div class="stat-grid"><div class="stat"><small>最新統計日期</small><strong>{esc(latest.get("observation_date") or "資料尚未取得")}</strong></div><div class="stat"><small>偵獲共機架次</small><strong>{esc(nums.get("aircraft") if nums.get("aircraft") is not None else "資料尚未取得")}</strong></div><div class="stat"><small>逾越中線／相關空域架次</small><strong>{esc(nums.get("median_line_or_adiz") if nums.get("median_line_or_adiz") is not None else "資料尚未取得")}</strong></div><div class="stat"><small>共艦艘次</small><strong>{esc(nums.get("ships") if nums.get("ships") is not None else "資料尚未取得")}</strong></div><div class="stat"><small>公務船艘次</small><strong>{esc(nums.get("official_vessels") if nums.get("official_vessels") is not None else "資料尚未取得")}</strong></div></div><p>統計期間（台灣時間）：{esc(period or "尚無可驗證期間")}。來源：{esc(latest.get("source_name") or "尚未取得")}；驗證狀態：{esc(latest.get("verification_status") or "資料尚未取得")}。</p><p>主要活動空域：{esc("、".join(latest.get("activity_areas",[])) or "來源未明確列出")}。國軍應對：{esc(latest.get("response_summary", "來源未提供"))}</p>{f'<p><a href="{source_url}" target="_blank" rel="noopener noreferrer">查看統計原始來源 ↗</a> · ' if source_url else ''}<a href="data/military_daily.json">每日觀測資料 JSON ↗</a></p>')
    s=replace_marker(s,"PLA_STATS",dashboard)
    hero_news_count=len(recent_public_items(news,7))
    hero_pla_count=(str(nums.get("aircraft")) if nums.get("aircraft") is not None else "—")+" / "+(str(nums.get("ships")) if nums.get("ships") is not None else "—")
    s=replace_marker(s,"HERO_REPORTS",str(hero_news_count))
    s=replace_marker(s,"HERO_PLA",esc(hero_pla_count))
    parties=party_counts(visits)
    hero_party_count=sum(item.get("count",0) for item in parties)
    s=replace_marker(s,"HERO_PARTY",str(hero_party_count))
    s=replace_marker(s,"PLA_TREND",pla_trend_markup(military_daily))
    s=replace_marker(s,"PLA_HISTORY",pla_history_markup())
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
    s=replace_marker(s,"FRONT_TICKER",front_ticker_markup(news))
    s=replace_marker(s,"FRONT_LEAD",front_lead_markup(news,pla))
    s=replace_marker(s,"FRONT_LATEST",front_latest_markup(news))
    s=replace_marker(s,"FRONT_CARDS",front_cards_markup(news,factchecks))
    s=replace_marker(s,"FRONT_DATA",front_data_markup(news,military_daily,visits,updated))
    s=replace_marker(s,"FRONT_CATEGORY",front_category_markup(news))
    s=replace_marker(s,"FRESHNESS","資料更新時間："+esc((parse_date(updated) or now()).astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")))
    schema={"@context":"https://schema.org","@graph":[
        {"@type":"CollectionPage","url":BASE,"name":"紅色滲透資訊網｜台灣安全與中國影響力觀測","description":"整理赴中旅遊警示、中國海關與手機檢查風險、兩岸公開資訊及原始來源。","dateModified":updated,"mainEntity":{"@type":"ItemList","itemListElement":[{"@type":"ListItem","position":i+1,"name":x["title"],"url":x["url"]} for i,x in enumerate(news[:30]+pla[:15]+visits[:15]+cyber[:15])]}},
        {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":question,"acceptedAnswer":{"@type":"Answer","text":answer}} for question,answer in FAQ_ITEMS]},
        {"@type":"Dataset","name":"台海周邊共機與共艦每日觀測統計","description":"以國防部公開觀測期間為主，保存共機、共艦、公務船及相關空域數值、欄位來源與統計口徑；未知數值維持空值。","url":BASE+"#pla-title","dateModified":updated,"distribution":{"@type":"DataDownload","contentUrl":BASE+"data/military_daily.json","encodingFormat":"application/json"},"isAccessibleForFree":True},
        {"@type":"Dataset","name":"台灣各政黨與中國公開接觸報導統計","description":"依公開報導整理政黨與中國公開接觸事件；同一報導涉及多黨時可能分別計數。","url":BASE+"#party-title","dateModified":updated,"distribution":{"@type":"DataDownload","contentUrl":BASE+"data/party_contact.json","encodingFormat":"application/json"},"isAccessibleForFree":True},
    ]}
    ld='<script id="generated-jsonld" type="application/ld+json">'+json.dumps(schema,ensure_ascii=False,separators=(",",":"))+'</script>'
    if "<!-- GENERATED_JSONLD -->" in s:s=s.replace("<!-- GENERATED_JSONLD -->",ld)
    else:s=re.sub(r'<script id="generated-jsonld" type="application/ld\+json">.*?</script>',ld,s,count=1,flags=re.S)
    if 'rel="alternate" type="application/rss+xml"' not in s:
        s=s.replace('<link rel="canonical" href="'+BASE+'">',
          '<link rel="canonical" href="'+BASE+'">\n  <link rel="alternate" type="application/rss+xml" title="紅色滲透資訊網最新焦點與每週摘要" href="'+BASE+'feed.xml">',1)
    p.write_text(s,encoding="utf-8")
    write_feed(news,updated)
    render_topic_pages(news,pla,visits,ranking,updated,military_daily)
def write_feed(news,updated):
    """產生 feed.xml RSS：最新焦點報導，供搜尋引擎與訂閱者讀取。"""
    items=[]
    for row in news[:30]:
        pub=parse_date(row.get("published_at")) or parse_date(updated) or now()
        desc=(row.get("summary") or row.get("title") or "")[:300]
        items.append("<item><title>"+esc(row.get("title"))+"</title><link>"+esc(row.get("url"))+"</link>"
          "<guid isPermaLink=\"false\">"+esc(row.get("url"))+"</guid>"
          "<description>"+esc(desc)+"</description><category>"+esc(row.get("category") or "公開報導")+"</category>"
          "<pubDate>"+email.utils.format_datetime(pub)+"</pubDate></item>")
    weekly_item=("<item><title>每週台海安全與紅色滲透週報</title><link>"+BASE+"weekly/</link>"
      "<guid isPermaLink=\"false\">"+BASE+"weekly/</guid>"
      "<description>依 ISO 週次彙整收錄則數與分類分佈、共機共艦合計、政黨公開接觸去重分佈的每週摘要存檔。</description>"
      "<pubDate>"+email.utils.format_datetime(parse_date(updated) or now())+"</pubDate></item>")
    feed=('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
      "<title>紅色滲透資訊網｜台灣安全與中國影響力觀測</title><link>"+BASE+"</link>"
      "<description>危邦不入，亂邦不居；沒有統一，只有侵略。彙整共機共艦動態、政黨公開對中接觸、赴中風險與事實查核公開資訊。</description>"
      "<language>zh-Hant</language><lastBuildDate>"+email.utils.format_datetime(parse_date(updated) or now())+"</lastBuildDate>"
      +weekly_item+"".join(items)+"</channel></rss>\n")
    (ROOT/"feed.xml").write_text(feed,encoding="utf-8")

# ---------- SEO 主題靜態頁（pla-activity / politician-contacts / pretrip-risk / weekly） ----------
OG_IMAGE = BASE + "assets/social-preview.svg?v=20261217-seo"
TOPIC_NAV = [("首頁", ""), ("共機動態", "pla-activity/"), ("政黨接觸", "politician-contacts/"), ("赴中風險", "pretrip-risk/"), ("每週週報", "weekly/")]
PRETRIP_GROUPS = [
    ("一般旅遊", [("travel-official", "出發前查看主管機關最新旅遊與安全提醒"), ("travel-itinerary", "將行程、住宿與緊急聯絡方式告知可信任親友"), ("travel-insurance", "確認保險保障範圍、除外條款與求助流程")]),
    ("商務行程", [("business-host", "確認邀請單位、會面對象、地址與聯絡窗口"), ("business-docs", "備妥必要文件，確認工作與行程安排"), ("business-contact", "預先約定報平安時間及失聯時的聯絡方式")]),
    ("公職／交流行程", [("official-registration", "查看並評估是否使用官方動態登錄與提醒服務"), ("official-record", "確認主辦、接待及公開行程資訊，留存正式聯絡資料"), ("official-guidance", "行前向所屬機關或主辦單位確認最新規範")]),
    ("電子設備與資料", [("device-backup", "備份重要資料，確認遺失或故障時可恢復"), ("device-minimize", "只攜帶行程所需設備與資料，妥善保管裝置"), ("device-security", "更新系統、設定螢幕鎖定並確認帳號復原方式")]),
]

def _tz8():
    return dt.timezone(dt.timedelta(hours=8))

def _fmt_day(value):
    d = parse_date(value)
    return d.astimezone(_tz8()).strftime("%Y/%m/%d") if d else str(value or "")

def _breadcrumb(items):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name, "item": BASE + path}
        for i, (name, path) in enumerate(items)]}

def topic_shell(*, title, description, path, updated, body, graph, prefix="../"):
    canonical = BASE + path
    nav = "".join(
        f'<a href="{prefix}{p}"{" class=\"on\"" if p == path else ""}>{esc(name)}</a>'
        for name, p in TOPIC_NAV)
    updated_tw = (parse_date(updated) or now()).astimezone(_tz8()).strftime("%Y/%m/%d %H:%M")
    ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, separators=(",", ":"))
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <meta name="author" content="紅色滲透資訊網">
  <meta name="robots" content="index,follow,max-image-preview:large">
  <meta name="theme-color" content="#0F1E2E">
  <link rel="icon" type="image/svg+xml" href="{prefix}assets/favicon.svg?v=20261217-redesign">
  <link rel="apple-touch-icon" href="{prefix}assets/logo.svg?v=20261217-redesign">
  <link rel="manifest" href="{prefix}manifest.webmanifest">
  <link rel="canonical" href="{esc(canonical)}">
  <link rel="alternate" type="application/rss+xml" title="紅色滲透資訊網最新焦點與每週摘要" href="{BASE}feed.xml">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="zh_TW">
  <meta property="og:site_name" content="紅色滲透資訊網">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(canonical)}">
  <meta property="og:image" content="{OG_IMAGE}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(title)}">
  <meta name="twitter:description" content="{esc(description)}">
  <meta name="twitter:image" content="{OG_IMAGE}">
  <script type="application/ld+json">{ld}</script>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700;800;900&family=Noto+Serif+TC:wght@700;900&family=IBM+Plex+Mono:wght@400;600&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="{prefix}style.css?v=20261217-paper">
</head>
<body>
<a class="skip-link" href="#main-content">跳至主要內容</a>
<header class="top"><div class="utility-bar"><div class="wrap utility-in"><span class="masthead-date">台灣時間 {updated_tw} 更新</span><span>台灣安全與中國影響力觀測</span></div></div>
<div class="wrap topin"><a class="brand" href="{prefix}"><img class="brand-mark" src="{prefix}assets/logo.svg?v=20261217-redesign" alt="" width="44" height="44"><span class="brand-copy"><strong>紅色滲透資訊網</strong><small>台灣安全與中國影響力觀測</small><span class="brand-slogan">沒有統一，只有侵略</span></span></a>
<nav class="top-nav" aria-label="主要導覽">{nav}<a class="support-nav-link" href="{prefix}support/">支持我們</a></nav><a class="support-btn" href="{prefix}support/">支持我們</a></div>
<nav class="cat-nav wrap" aria-label="主題專頁導覽">{nav}</nav></header>
<main id="main-content" class="wrap topic-page" tabindex="-1">
{body}
<div class="sponsor-slot" data-sponsor-slot="topic-bottom"></div>
<aside class="support-strip" aria-label="支持平台運作"><h2>無中資、免費開放，靠讀者支持持續運作</h2><p>本站不接受中資與境外勢力資金，公開資訊免費開放查證。若你認同台灣安全資訊透明，歡迎支持平台持續運作，或與理念相近的台灣品牌直接合作。資料抓取自動化、查核工具與進階功能需要實際營運資金，你的支持能讓觀測更完整、功能早一點上線。</p><div class="support-strip-actions"><a class="primary" href="{prefix}support/">支持平台運作</a><a class="secondary" href="{prefix}support/#ad-cooperation">廣告與合作洽詢</a></div></aside>
</main>
<script src="{prefix}config.js?v=20261217-paper" defer></script>
<footer><div class="wrap footer"><div class="footer-slogan"><img src="{prefix}assets/logo.svg?v=20261217-redesign" alt="" width="44" height="44"><p>危邦不入，亂邦不居｜沒有統一，只有侵略</p></div>
<p>免責聲明：資料由自動化程式彙整自公開新聞媒體與政府公開資訊，僅供資訊參考，不構成法律、旅遊或安全建議。發布時間、分類和統計可能存在誤差。</p>
<nav class="footer-nav" aria-label="頁尾導覽">{nav}<a href="{prefix}transparency.html">資料透明</a><a href="{prefix}resilience.html">安全教育</a></nav>
<span class="footer-link-note">台灣的安全與印太、美日歐民主社會緊密相連；本站以公開來源記錄中國影響力與灰色地帶侵略，守護台灣社會韌性。</span>
<span class="site-credit">網站製作人：Ryan Shelby Huang</span></div></footer>
<nav class="bottom-nav" aria-label="手機底部導覽"><a href="{prefix}">頭條</a><a href="{prefix}pla-activity/">動態</a><a href="{prefix}pretrip-risk/">查核</a><a href="{prefix}weekly/">週報</a></nav>
</body>
</html>
"""

def _write_page(rel_path, content):
    target = ROOT / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

def _pla_sums(rows):
    def total(key):
        vals = [r.get(key) for r in rows if isinstance(r.get(key), (int, float))]
        return int(sum(vals)) if vals else None
    return {k: total(k) for k in ("aircraft", "median_line_or_adiz", "ships", "official_vessels")}

def _delta_text(current, previous, unit):
    if current is None or previous is None:
        return "前期資料不足，無法計算增減"
    diff = current - previous
    if diff > 0:
        return f"較前期增加 {diff} {unit}"
    if diff < 0:
        return f"較前期減少 {abs(diff)} {unit}"
    return "與前期相同"

def _news_list(rows, limit=20):
    items = []
    for row in unique_public_items(rows)[:limit]:
        when = front_time(row).strftime("%Y/%m/%d %H:%M")
        brief = "" if summary_redundant(row.get("summary"), row.get("title"), row.get("source")) else f'<p>{esc(row.get("summary"))}</p>'
        items.append(
            f'<article class="digest-item"><p class="front-meta">{esc(row.get("category") or "公開報導")} · {esc(row.get("source") or "公開來源")} · <time datetime="{esc(row.get("published_at"))}">{when}</time></p>'
            f'<h3><a href="{esc(row.get("url"))}" target="_blank" rel="noopener noreferrer">{esc(row.get("title"))}</a></h3>{brief}</article>')
    return "".join(items) or '<p class="empty">目前沒有可列出的公開報導；尚無資料不代表沒有相關事件。</p>'

def render_topic_pages(news, pla, visits, ranking, updated, military_daily):
    military_daily = sorted(military_daily or [], key=lambda r: r.get("observation_date") or "", reverse=True)
    latest = military_daily[0] if military_daily else {}
    try:
        latest_day = dt.date.fromisoformat(str(latest.get("observation_date")))
    except (TypeError, ValueError):
        latest_day = now().astimezone(_tz8()).date()
    stale_days = (now().astimezone(_tz8()).date() - latest_day).days
    recent7 = [r for r in military_daily if r.get("observation_date") and latest_day - dt.timedelta(days=6) <= dt.date.fromisoformat(str(r["observation_date"])) <= latest_day]
    prev7 = [r for r in military_daily if r.get("observation_date") and latest_day - dt.timedelta(days=13) <= dt.date.fromisoformat(str(r["observation_date"])) < latest_day - dt.timedelta(days=6)]
    sums, prev_sums = _pla_sums(recent7), _pla_sums(prev7)
    parties = party_counts(visits)
    party_total = sum(p["count"] for p in parties)
    party_dist = "、".join(f'{p["party"]} {p["count"]} 則' for p in parties)

    # --- 共機動態專頁 ---
    delay = (f'<p class="data-delay" role="status">⚠ 資料延遲：最新統計距今 {stale_days} 天，官方公告尚未更新或擷取異常，請以原始來源為準。</p>'
             if stale_days > 3 else "")
    def _num(v):
        return esc(v) if v is not None else "未提供"
    history_rows = "".join(
        f'<tr><td>{esc(r.get("observation_date"))}</td><td>{_num(r.get("aircraft"))}</td><td>{_num(r.get("median_line_or_adiz"))}</td>'
        f'<td>{_num(r.get("ships"))}</td><td>{_num(r.get("official_vessels"))}</td>'
        f'<td>{esc("、".join(r.get("activity_areas") or []) or "未明確列出")}</td>'
        f'<td>{("<a href=\"" + esc(r.get("source_url")) + "\" target=\"_blank\" rel=\"noopener noreferrer\">原始公告 ↗</a>") if r.get("source_url") else "—"}</td></tr>'
        for r in military_daily[:30])
    pla_summary = (
        f"截至 {esc(str(latest.get('observation_date') or '尚未取得').replace('-','/'))}，依據國防部／空軍公開資料，"
        f"最新統計期間共偵獲共機 {_num(latest.get('aircraft'))} 架次、"
        f"逾越中線／相關空域 {_num(latest.get('median_line_or_adiz'))} 架次、共艦 {_num(latest.get('ships'))} 艘次、公務船 {_num(latest.get('official_vessels'))} 艘次。"
        f"近 7 日（{len(recent7)} 個統計日）共機合計 {_num(sums['aircraft'])} 架次，{_delta_text(sums['aircraft'], prev_sums['aircraft'], '架次')}；"
        f"共艦合計 {_num(sums['ships'])} 艘次，{_delta_text(sums['ships'], prev_sums['ships'], '艘次')}。"
        "數值以國防部／空軍公開公告的觀測期間為準，未知欄位維持「未提供」，不補零、不推估。")
    pla_body = f"""
<section class="topic-hero"><p class="eyebrow">PLA ACTIVITY · 台海動態</p>
<h1>共機與共艦擾台每日紀錄與歷史統計</h1>
<p class="topic-summary">{pla_summary}</p>{delay}
<div class="stat-grid">
<div class="stat"><small>最新統計日期</small><strong>{esc(latest.get('observation_date') or '尚未取得')}</strong></div>
<div class="stat"><small>偵獲共機架次</small><strong>{_num(latest.get('aircraft'))}</strong></div>
<div class="stat"><small>逾越中線／相關空域</small><strong>{_num(latest.get('median_line_or_adiz'))}</strong></div>
<div class="stat"><small>共艦艘次</small><strong>{_num(latest.get('ships'))}</strong></div>
<div class="stat"><small>公務船艘次</small><strong>{_num(latest.get('official_vessels'))}</strong></div>
</div>
<p>主要活動空域：{esc('、'.join(latest.get('activity_areas') or []) or '來源未明確列出')}。國軍應對：{esc(latest.get('response_summary') or '來源未提供')}。</p>
<p>{f'<a href="{esc(latest.get("source_url"))}" target="_blank" rel="noopener noreferrer">查看最新原始公告 ↗</a> · ' if latest.get('source_url') else ''}<a href="../data/military_daily.json">每日觀測資料 JSON ↗</a> · <a href="../weekly/">每週週報</a></p></section>
<section class="panel"><h2>歷史趨勢</h2>{pla_trend_markup(military_daily)}{pla_history_markup().replace(chr(34)+"data/pla_history.json",chr(34)+"../data/pla_history.json")}</section>
<section class="panel"><h2>每日紀錄（近 30 個統計日）</h2>
<div class="table-scroll"><table class="data-table"><thead><tr><th>統計日</th><th>共機架次</th><th>逾中線／相關空域</th><th>共艦艘次</th><th>公務船艘次</th><th>主要活動空域</th><th>原始公告</th></tr></thead>
<tbody>{history_rows or '<tr><td colspan="7">尚無每日紀錄。</td></tr>'}</tbody></table></div>
<p class="method-note">判讀說明：單日架次受天候、演訓節奏與公告口徑影響，應以連續 7 日合計與逾中線比例觀察灰色地帶侵略強度，不要只看單日高低。</p></section>
<section class="panel"><h2>相關公開報導</h2>{_news_list(pla, 15)}</section>
"""
    _write_page("pla-activity/index.html", topic_shell(
        title="共機共艦擾台每日紀錄｜台灣台海動態統計｜紅色滲透資訊網",
        description=f"台灣台海共機、共艦與公務船每日觀測紀錄與歷史趨勢。最新統計日 {latest.get('observation_date') or ''}，共機 {_num(latest.get('aircraft'))} 架次，附國防部原始公告連結。沒有統一，只有侵略。",
        path="pla-activity/", updated=updated, body=pla_body,
        graph=[
            {"@type": "CollectionPage", "url": BASE + "pla-activity/", "name": "共機與共艦擾台每日紀錄與歷史統計", "description": pla_summary, "dateModified": updated, "inLanguage": "zh-Hant"},
            {"@type": "Dataset", "name": "台海周邊共機與共艦每日觀測統計", "description": "以國防部公開觀測期間為主，保存共機、共艦、公務船及相關空域數值；未知數值維持空值。", "url": BASE + "pla-activity/", "dateModified": updated,
             "distribution": {"@type": "DataDownload", "contentUrl": BASE + "data/military_daily.json", "encodingFormat": "application/json"}, "isAccessibleForFree": True},
            _breadcrumb([("首頁", ""), ("共機動態", "pla-activity/")]),
        ]))

    # --- 政黨接觸專頁 ---
    max_count = max([p["count"] for p in parties] + [1])
    bars = "".join(
        f'<div class="bar-row" style="--party-color:var(--brand)"><span class="bar-name">{esc(p["party"])}</span>'
        f'<span class="bar-track"><span class="bar-fill" style="width:{max(3, round(100 * p["count"] / max_count)) if p["count"] else 0}%"></span></span>'
        f'<span class="bar-count">{p["count"]} 則</span></div>' for p in parties)
    ranking_html = "".join(politician_card_markup(item) for item in ranking) or '<p class="empty">近 30 日尚無符合條件的公開接觸報導。</p>'
    event_sections = ""
    for p in parties:
        if not p["events"]:
            continue
        rows = "".join(
            f'<article class="event-item"><div class="event-meta">{_fmt_day(e.get("date"))} · {esc(e.get("source"))} · {esc(e.get("itinerary_tag"))}</div>'
            f'<h4>{esc(e.get("title"))}</h4>'
            + ("" if summary_redundant(e.get("summary"), e.get("title"), e.get("source")) else f'<p>{esc(e.get("summary"))}</p>')
            + f'<a href="{esc(e.get("url"))}" target="_blank" rel="noopener noreferrer">查看原始報導 ↗</a></article>'
            for e in p["events"])
        event_sections += f'<section class="panel"><h2>{esc(p["party"])}（{p["count"]} 則）</h2><div class="event-list">{rows}</div></section>'
    party_summary = (
        f"截至 {(parse_date(updated) or now()).astimezone(_tz8()).strftime('%Y/%m/%d')}，近 30 日去重後共收錄 {party_total} 則台灣政黨與政治人物公開對中接觸報導，分佈為：{party_dist}。"
        "同一事件的多家報導以網址與標題相似度去重；同一報導涉及多個政黨時可能分別計數。"
        "統計只反映本站已收錄的公開報導，不代表接觸事件總量，也不對個別接觸作法律評價，每則均附原始來源供查證。")
    party_body = f"""
<section class="topic-hero"><p class="eyebrow">POLITICAL CONTACTS · 台灣與中國交流</p>
<h1>台灣各政黨與政治人物公開對中接觸統計</h1>
<p class="topic-summary">{party_summary}</p>
<div class="bar-chart">{bars}</div>
<p><a href="../data/party_contact.json">政黨接觸統計 JSON ↗</a> · <a href="../data/politician_ranking.json">人物排行 JSON ↗</a> · <a href="../weekly/">每週週報</a></p></section>
<section class="panel"><h2>政治人物公開接觸排行（近 30 日）</h2><div class="ranking-grid">{ranking_html}</div>
<p class="method-note">判讀說明：關注指數由接觸報導次數、是否涉及官方層級會見與公職／政黨高層身分組成，公式公開於每張卡片的計分明細；指數高低反映公開曝光與層級，不等同違法或不當。</p></section>
{event_sections}
"""
    _write_page("politician-contacts/index.html", topic_shell(
        title="台灣政黨與政治人物對中接觸統計｜公開交流紀錄｜紅色滲透資訊網",
        description=f"近 30 日去重統計台灣各政黨與政治人物公開對中接觸報導共 {party_total} 則：{party_dist}。附分類事件列表與原始來源。",
        path="politician-contacts/", updated=updated, body=party_body,
        graph=[
            {"@type": "CollectionPage", "url": BASE + "politician-contacts/", "name": "台灣各政黨與政治人物公開對中接觸統計", "description": party_summary, "dateModified": updated, "inLanguage": "zh-Hant"},
            {"@type": "Dataset", "name": "台灣各政黨與中國公開接觸報導統計", "description": "依公開報導整理政黨與中國公開接觸事件，去重後近 30 日統計。", "url": BASE + "politician-contacts/", "dateModified": updated,
             "distribution": {"@type": "DataDownload", "contentUrl": BASE + "data/party_contact.json", "encodingFormat": "application/json"}, "isAccessibleForFree": True},
            _breadcrumb([("首頁", ""), ("政黨接觸", "politician-contacts/")]),
        ]))

    # --- 赴中風險專頁 ---
    risk_news = [r for r in news if r.get("category") == "旅遊與出差風險"]
    checklist = "".join(
        f'<fieldset class="check-group"><legend>{esc(group)}</legend>'
        + "".join(f'<label><input type="checkbox" data-check="{esc(key)}">{esc(label)}</label>' for key, label in items)
        + "</fieldset>" for group, items in PRETRIP_GROUPS)
    faq_html = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in FAQ_ITEMS)
    pretrip_summary = (
        f"本站近 30 日收錄 {len(risk_news)} 則赴中旅遊與出差風險相關公開報導。"
        "行前查核重點依序是：先確認主管機關最新旅遊警示與動態登錄，再把行程與失聯聯絡方式交給可信任親友，"
        "最後做電子設備與資料最小化——只帶行程必要的裝置與資料、事前備份、確認帳號復原方式。"
        "清單共 12 項，勾選狀態只存在你的瀏覽器。")
    pretrip_body = f"""
<section class="topic-hero"><p class="eyebrow">PRETRIP RISK · 赴中風險</p>
<h1>赴中風險與行前查核指南</h1>
<p class="checklist-quote">危邦不入，亂邦不居</p>
<p class="topic-summary">{pretrip_summary}</p>
<p><a class="button button-primary" href="https://hmtravel.mac.gov.tw/MHCP_WEB_C/" target="_blank" rel="noopener noreferrer">陸委會國人赴陸港澳動態登錄 ↗</a>
<a class="button button-secondary" href="https://www.mac.gov.tw/cp.aspx?n=16F6C9D66219D903" target="_blank" rel="noopener noreferrer">陸委會官方赴中風險提醒 ↗</a></p></section>
<section class="panel checklist" id="pretrip-checklist"><h2>赴中行前查核清單（12 項）</h2>
<p class="muted">勾選狀態只儲存在目前瀏覽器。此清單為一般準備提醒，請以官方最新資訊為準。</p>
<div class="checklist-grid">{checklist}</div>
<p id="checklist-progress-text" role="status">已完成 0 / 12 項</p></section>
<section class="panel faq"><h2>常見問題</h2>{faq_html}</section>
<section class="panel"><h2>近期赴中風險公開報導</h2>{_news_list(risk_news, 15)}</section>
<script>(function(){{var k="cross-strait-pretrip-checklist-v1",s={{}};try{{s=JSON.parse(localStorage.getItem(k)||"{{}}")}}catch(e){{}}var boxes=document.querySelectorAll("[data-check]");function paint(){{var done=0;boxes.forEach(function(b){{if(b.checked)done++}});document.getElementById("checklist-progress-text").textContent="已完成 "+done+" / "+boxes.length+" 項";}}boxes.forEach(function(b){{b.checked=!!s[b.dataset.check];b.addEventListener("change",function(){{s[b.dataset.check]=b.checked;try{{localStorage.setItem(k,JSON.stringify(s))}}catch(e){{}}paint();}});}});paint();}})();</script>
"""
    _write_page("pretrip-risk/index.html", topic_shell(
        title="赴中風險與行前查核指南｜旅遊警示與12項清單｜紅色滲透資訊網",
        description="赴中國旅遊、出差前必看：旅遊警示查核、動態登錄、手機與資料風險、12 項行前查核清單與常見問題。危邦不入，亂邦不居。",
        path="pretrip-risk/", updated=updated, body=pretrip_body,
        graph=[
            {"@type": "CollectionPage", "url": BASE + "pretrip-risk/", "name": "赴中風險與行前查核指南", "description": pretrip_summary, "dateModified": updated, "inLanguage": "zh-Hant"},
            {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ_ITEMS]},
            _breadcrumb([("首頁", ""), ("赴中風險", "pretrip-risk/")]),
        ]))

    # --- 每週週報 ---
    weeks = {}
    for row in news:
        d = parse_date(row.get("published_at"))
        if not d:
            continue
        local = d.astimezone(_tz8()).date()
        iso = local.isocalendar()
        key = f"{iso[0]}-w{iso[1]:02d}"
        monday = local - dt.timedelta(days=local.weekday())
        weeks.setdefault(key, {"monday": monday, "news": []})["news"].append(row)
    week_keys = sorted(weeks, reverse=True)[:12]
    index_items = []
    for idx, key in enumerate(week_keys):
        monday = weeks[key]["monday"]
        sunday = monday + dt.timedelta(days=6)
        rows = weeks[key]["news"]
        week_pla = [r for r in military_daily if r.get("observation_date") and monday <= dt.date.fromisoformat(str(r["observation_date"])) <= sunday]
        wsums = _pla_sums(week_pla)
        cats = {}
        for r in rows:
            cats[r.get("category") or "未分類"] = cats.get(r.get("category") or "未分類", 0) + 1
        cat_text = "、".join(f"{c} {n} 則" for c, n in sorted(cats.items(), key=lambda kv: -kv[1]))
        week_visits = [v for v in visits if (parse_date(v.get("published_at")) and monday <= parse_date(v.get("published_at")).astimezone(_tz8()).date() <= sunday)]
        week_parties = party_counts(week_visits)
        week_party_text = "、".join(f'{p["party"]} {p["count"]} 則' for p in week_parties if p["count"]) or "本週無符合條件的公開接觸報導"
        prev_text = "上週存檔資料不足，無法對照增減。"
        if idx + 1 < len(week_keys):
            prev_key = week_keys[idx + 1]; prev_rows = weeks[prev_key]["news"]
            prev_monday = weeks[prev_key]["monday"]; prev_sunday = prev_monday + dt.timedelta(days=6)
            prev_pla = [r for r in military_daily if r.get("observation_date") and prev_monday <= dt.date.fromisoformat(str(r["observation_date"])) <= prev_sunday]
            prev_sums = _pla_sums(prev_pla)
            prev_text = (f"與上週（{prev_key}，收錄 {len(prev_rows)} 則、共機合計 {_num(prev_sums['aircraft'])} 架次）相比，"
                         f"本週收錄{_delta_text(len(rows), len(prev_rows), '則')}、共機合計{_delta_text(wsums['aircraft'], prev_sums['aircraft'], '架次')}。")
        summary = (
            f"{monday.strftime('%Y/%m/%d')}–{sunday.strftime('%Y/%m/%d')} 本站收錄 {len(rows)} 則公開報導（{cat_text}）。{prev_text}"
            f"台海動態方面，{len(week_pla)} 個統計日共機合計 {_num(wsums['aircraft'])} 架次、逾中線／相關空域 {_num(wsums['median_line_or_adiz'])} 架次、"
            f"共艦合計 {_num(wsums['ships'])} 艘次。政黨公開對中接觸去重後分佈：{week_party_text}。"
            "以下為本週收錄報導，統計僅反映本站已收錄公開資訊，每則附原始來源。")
        title = f"每週台海安全與紅色滲透週報 {key}（{monday.strftime('%Y/%m/%d')}–{sunday.strftime('%Y/%m/%d')}）"
        body = f"""
<section class="topic-hero"><p class="eyebrow">WEEKLY · 每週週報</p>
<h1>{esc(title)}</h1>
<p class="topic-summary">{esc(summary)}</p>
<div class="stat-grid">
<div class="stat"><small>本週收錄報導</small><strong>{len(rows)} 則</strong></div>
<div class="stat"><small>共機合計架次</small><strong>{_num(wsums['aircraft'])}</strong></div>
<div class="stat"><small>共艦合計艘次</small><strong>{_num(wsums['ships'])}</strong></div>
<div class="stat"><small>統計日數</small><strong>{len(week_pla)} 日</strong></div>
</div>
<p><a href="../">週報總覽</a> · <a href="../../pla-activity/">共機動態專頁</a> · <a href="../../politician-contacts/">政黨接觸專頁</a> · <a href="../../pretrip-risk/">赴中風險專頁</a></p></section>
<section class="panel"><h2>本週收錄報導</h2>{_news_list(rows, 40)}</section>
"""
        _write_page(f"weekly/{key}/index.html", topic_shell(
            title=f"{title}｜紅色滲透資訊網",
            description=summary[:150],
            path=f"weekly/{key}/", updated=updated, body=body, prefix="../../",
            graph=[
                {"@type": "CollectionPage", "url": BASE + f"weekly/{key}/", "name": title, "description": summary, "dateModified": updated, "inLanguage": "zh-Hant"},
                _breadcrumb([("首頁", ""), ("每週週報", "weekly/"), (key, f"weekly/{key}/")]),
            ]))
        index_items.append(
            f'<article class="digest-item"><p class="front-meta">{monday.strftime("%Y/%m/%d")}–{sunday.strftime("%Y/%m/%d")} · 收錄 {len(rows)} 則 · 共機合計 {_num(wsums["aircraft"])} 架次</p>'
            f'<h3><a href="{key}/">{esc(title)}</a></h3><p>{esc(summary)}</p></article>')
    weekly_index_summary = (
        f"週報依 ISO 週次彙整本站收錄的台海安全與紅色滲透公開報導，目前存檔 {len(week_keys)} 期，"
        f"最新一期為 {week_keys[0] if week_keys else '尚無'}。每期含原創數據摘要：收錄則數與分類分佈、共機共艦合計、政黨公開接觸去重分佈。")
    _write_page("weekly/index.html", topic_shell(
        title="每週台海安全與紅色滲透週報存檔｜紅色滲透資訊網",
        description=weekly_index_summary,
        path="weekly/", updated=updated,
        body=f"""
<section class="topic-hero"><p class="eyebrow">WEEKLY ARCHIVE · 每週週報</p>
<h1>每週台海安全與紅色滲透週報</h1>
<p class="topic-summary">{esc(weekly_index_summary)}</p></section>
<section class="panel"><h2>週報存檔</h2>{''.join(index_items) or '<p class="empty">尚無週報存檔。</p>'}</section>
""",
        graph=[
            {"@type": "CollectionPage", "url": BASE + "weekly/", "name": "每週台海安全與紅色滲透週報存檔", "description": weekly_index_summary, "dateModified": updated, "inLanguage": "zh-Hant"},
            _breadcrumb([("首頁", ""), ("每週週報", "weekly/")]),
        ]))
    return week_keys


def update_sitemap(updated):
    pages=["","transparency.html","economy.html","legal-warfare.html","cybersecurity.html","exchanges.html","international.html","knowledge.html","reports.html","resilience.html","preparedness.html","literacy.html","verify.html","travel-safety.html","topics.html"]
    pages += [str(path.relative_to(ROOT)).replace("\\","/") for path in (ROOT/"events").glob("*/index.html")]
    pages += [str(path.relative_to(ROOT)).replace("\\","/") for path in (ROOT/"reports").glob("*/*.html")]
    for topic in ("pla-activity","politician-contacts","pretrip-risk","weekly","support"):
        pages += [str(path.relative_to(ROOT)).replace("\\","/") for path in (ROOT/topic).glob("**/index.html")]
    urls=[]
    for page in sorted(set(pages)):
        loc=BASE+(page[:-10] if page.endswith("/index.html") else page)
        urls.append("<url><loc>"+html.escape(loc)+"</loc><lastmod>"+updated+"</lastmod></url>")
    (ROOT/"sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+"".join(urls)+"</urlset>\n",encoding="utf-8")

def main():
    new,successful=fetch_all();updated=stamp(now())
    names=("news.json","pla_activity.json","politicians_visit.json","cyber_cognitive.json")
    previous_news=load_json(names[0])
    archive_expired_news(previous_news)
    combined=merge_records(previous_news,new,successful)
    pla_new,visits_new,cyber_new=make_special(combined)
    # 舊 pla_activity.json 曾混入預算與評論；只有通過每日觀測條件的報導可留在活動新聞列表。
    legacy_pla=[row for row in load_json(names[1]) if is_pla_board_report(row)]
    pla=merge_special_records(legacy_pla,pla_new)
    daily_candidates=[]
    for row in combined:
        observation=parse_military_observation(row)
        if observation:daily_candidates.append(observation)
    official_daily=fetch_mnd_daily()
    military_daily=merge_military_daily(load_json("military_daily.json"),daily_candidates+official_daily)
    visits=merge_special_records(load_json(names[2]),visits_new)
    cyber=merge_special_records(load_json(names[3]),cyber_new)
    # 專區舊列的佔位圖不會被新聞補抓覆蓋：先以同網址新聞圖回填，再補抓原文 og:image。
    thumb_by_url={norm_url(x.get("url","")):x.get("thumbnail_url") for x in combined if x.get("thumbnail_url") and "news-placeholder" not in x["thumbnail_url"]}
    need_image=[]
    for rows in (pla,visits,cyber):
        for row in rows:
            if not row.get("thumbnail_url") or "news-placeholder" in str(row["thumbnail_url"]):
                row["thumbnail_url"]=thumb_by_url.get(norm_url(row.get("url",""))) or PLACEHOLDER
                if row["thumbnail_url"]==PLACEHOLDER and row.get("url"):need_image.append(row)
    need_image=sorted({norm_url(r["url"]):r for r in need_image}.values(),key=lambda r:parse_date(r.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)[:30]
    if need_image:
        def _img(row):
            try:return row,page_meta(row["url"])[0]
            except Exception:return row,""
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8,len(need_image))) as pool:
            for row,image in pool.map(_img,need_image):
                if image:row["thumbnail_url"]=image
    factcheck_new,factcheck_success=fetch_tfc_factchecks()
    if not factcheck_success or not factcheck_new:
        backup=fallback_factchecks(combined,cyber)
        if backup:
            factcheck_new=backup
            factcheck_success=True
    factchecks=merge_factchecks(load_json("factcheck.json"),factcheck_new,factcheck_success)
    ranking=build_politician_ranking(visits)
    write_data(names[0],combined,updated);write_data(names[1],pla,updated);write_data("military_daily.json",military_daily,updated);write_data(names[2],visits,updated);write_data(names[3],cyber,updated);write_data("party_contact.json",party_counts(visits),updated)
    write_data("factcheck.json",factchecks,updated);write_data("politician_ranking.json",ranking,updated)
    official=fetch_official_records()
    previous_events=load_json("events.json");classification_review=load_json("event_classification_review.json");review_by_id={x.get("id"):x for x in classification_review if x.get("id")}
    # 將舊版誤列的資安事件從事件統計移出，另存更正紀錄並保留永久頁。
    retained_events=[]
    for row in previous_events:
        # 清除早期寬鬆分類造成的 TFC 列表頁與非兩岸經濟新聞；原始報導仍保留於新聞資料及封存。
        if is_factcheck_listing(row):continue
        if row.get("category")=="經濟措施" and classify(str(row.get("title") or "")+" "+str(row.get("summary") or ""))!="經商與就業實況":continue
        if row.get("category")!="資安事件":retained_events.append(row);continue
        source_text=" ".join(str(source.get("name") or "")+" "+str(source.get("url") or "") for source in row.get("sources",[]) if isinstance(source,dict)).lower()
        title_and_summary=str(row.get("title") or "")+" "+str(row.get("summary") or "")
        factcheck_source=any(token in source_text for token in ("tfc-taiwan.org.tw","mygopen.com","台灣事實查核中心","mygopen"))
        if factcheck_source and any(term in title_and_summary for term in ("查核","查證","謠言","假訊息","事實釐清")) and not is_factcheck_listing(row):
            row["category"]="事實查核";retained_events.append(row);continue
        if classify(title_and_summary)=="網路資安與事實查核":retained_events.append(row);continue
        review_by_id[row.get("id") or norm_url((row.get("sources") or [{}])[0].get("url",""))]={"id":row.get("id"),"title":row.get("title"),"previous_category":"資安事件","status":"已自事件統計撤下；保留新聞來源及永久頁","reason":"現行規則要求可辨識的網路攻擊／資料外洩事件、受影響目標與台灣範圍；原紀錄不足以支持資安事件分類。此更正不代表報導內容為假。","reviewed_at":updated,"sources":row.get("sources",[])}
    previous_events=retained_events
    classification_review=sorted(review_by_id.values(),key=lambda x:x.get("reviewed_at") or "",reverse=True)
    fresh_events=build_unified_events(combined+official)
    archive_expired_events(previous_events+fresh_events)
    unified=merge_event_records(previous_events,fresh_events)
    # 專區資料只接收已轉換成統一事件模型的列；原始官方抓取列缺少
    # category/sources 等必填欄位，不能直接混入案件資料庫。
    national=merge_event_records(load_json("national_security.json"),[row for row in unified if row["category"]=="國安案件"],keep_history=True)
    maritime=merge_event_records(load_json("maritime.json"),[row for row in unified if row["category"]=="海域安全"],keep_history=True)
    write_data("events.json",unified,updated);write_data("national_security.json",national,updated);write_data("maritime.json",maritime,updated)
    write_data("event_classification_review.json",classification_review,updated)
    try:
        import refresh_domain_data, build_observatory
        refresh_domain_data.ROOT=ROOT;build_observatory.ROOT=ROOT
        refresh_domain_data.main();build_observatory.main()
    except Exception as exc:
        print("Observatory page generation failed; existing static pages remain:",type(exc).__name__,str(exc)[:180])
    cyber=load_json("cybersecurity.json")+load_json("information_operations.json")
    # 共機每日數據過期（>3天）要在監控狀態反映，不可只看連線成功。
    stale_sources=0
    if military_daily:
        latest_day=parse_date(str(military_daily[0].get("observation_date") or "")+"T12:00:00+08:00")
        if latest_day:
            stale_days=(now().astimezone(dt.timezone(dt.timedelta(hours=8))).date()-latest_day.astimezone(dt.timezone(dt.timedelta(hours=8))).date()).days
            for row in SOURCE_HEALTH:
                if row.get("source_id")=="mnd-air-daily":
                    row["latest_observation_date"]=military_daily[0].get("observation_date");row["stale_days"]=stale_days
                    if stale_days>3:row["stale"]=True;stale_sources+=1
    counts={status:sum(1 for row in SOURCE_HEALTH if row.get("status")==status) for status in ("success","no_new_items","connection_failed","parse_failed","service_stopped")}
    source_status={"status":"success" if counts["success"] else ("not_yet_fetched" if not SOURCE_HEALTH else "partial_failure"),"updated_at":updated,"summary":{"checked":len(SOURCE_HEALTH),"stale":stale_sources,**counts,"error":counts["connection_failed"]+counts["parse_failed"]+counts["service_stopped"]},"data":SOURCE_HEALTH}
    atomic_json(ROOT/"data"/"source_health.json",source_status)
    render_site(combined,pla,visits,cyber,factchecks,ranking,updated,military_daily);update_sitemap(updated)
    print("Feeds OK:",successful,"news:",len(combined),"PLA activity reports:",len(pla),"military observations:",len(military_daily),"visits:",len(visits),"cyber:",len(cyber),"factcheck:",len(factchecks),"ranking:",len(ranking),"national security:",len(national),"maritime:",len(maritime),"events:",len(unified))
if __name__=="__main__":main()
