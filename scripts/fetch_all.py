#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公開資訊摘要管線：更新新聞、軍事動態、政治人物赴中與資安/認知作戰資料。"""
import datetime as dt
import difflib
import email.utils
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://b7516555-max.github.io/cross-strait-news-risk/"
PLACEHOLDER = "assets/news-placeholder.svg?v=20261202-2"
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
 "統戰與政策動態": ["統戰", "惠台", "反間諜法", "懲獨", "國台辦", "軍演", "灰色地帶", "交流團", "落地招待", "認知作戰", "共機", "共艦", "臺海周邊", "海空域動態"],
 "經商與就業實況": ["台商", "撤資", "中國經濟", "失業率", "外資", "台幹", "供應鏈移轉", "稅務稽查", "欠薪"],
 "台灣政黨與紅色滲透": ["紅色滲透", "中共介選", "境外勢力", "反滲透法", "國安法", "中資", "統戰部", "政黨", "立委", "訪問團", "赴中交流", "赴陸交流", "海峽論壇", "秘密接觸", "國民黨", "民眾黨", "民進黨", "藍營", "白營", "綠營", "網路攻擊", "網軍", "假訊息", "錯假訊息", "資安威脅", "駭客攻擊", "資訊戰", "AI深偽"],
}
POLITICIAN = ["立委", "議員", "縣市長", "縣長", "市長", "黨主席", "秘書長", "訪問團", "政黨"]
VISIT = ["赴中", "赴陸", "訪問北京", "國台辦", "海峽論壇", "雙城論壇", "兩岸交流"]
CYBER = ["認知作戰", "網路攻擊", "網軍", "假訊息", "錯假訊息", "資安威脅", "駭客攻擊", "境外勢力操弄", "資訊戰", "AI深偽"]
PLA = ["共機", "共艦", "海峽中線", "西南空域", "東部空域", "北部空域", "臺海周邊", "台海周邊", "無人機"]
AD = re.compile(r"(廣告|業配|贊助|立即購買|限時優惠|延伸閱讀|更多影音|點我看)")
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
        actual_source=child(n,{"source"}) or source
        rows.append({"title":title,"url":normalized,"published_at":stamp(parse_date(date) or now()),"source":actual_source,"summary":clean_summary(child(n,{"description","summary","content"})),"thumbnail_url":image,"media_type":"video" if video else "news"})
    return rows

def fetch_all():
    records=[]; successful=0
    sources=list(NEWS_FEEDS)
    for label,q in GOOGLE_NEWS_QUERIES:
        url="https://news.google.com/rss/search?q="+urllib.parse.quote(q)+"&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        sources.append((label,url,"news"))
    for source,url,kind in sources:
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PublicNewsDigest/1.0)"})
            with urllib.request.urlopen(req,timeout=12) as response: records.extend(parse_feed(response.read(),source,kind))
            successful+=1
        except Exception as e: print("Source unavailable; preserving existing records:",source,type(e).__name__,str(e)[:160])
    return records,successful

def classify(text):
    scores=[(sum(w.lower() in text.lower() for w in words),cat) for cat,words in KEYWORDS.items()]
    scores.sort(reverse=True);return scores[0][1] if scores and scores[0][0]>0 else ""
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
def make_special(records):
    pla=[]; politicians=[]; cyber=[]
    party_words={
        "中國國民黨":["國民黨","藍營","朱立倫","傅崐萁","夏立言","連勝文","馬英九","蔣萬安","盧秀燕","侯友宜"],
        "台灣民眾黨":["民眾黨","白營","柯文哲","黃國昌","黃珊珊","陳昭姿"],
        "民主進步黨":["民進黨","綠營","賴清德","鄭文燦","海基會","陸委會"],
    }
    substantive=["赴中參訪","赴陸參訪","參訪","交流團","論壇","正式會見","赴中交流","赴陸交流","訪問北京","海峽論壇","雙城論壇"]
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
        if any(w in text for w in POLITICIAN) and any(w in text for w in VISIT):
            tags=[party for party,words in party_words.items() if any(w in text for w in words)]
            # 民進黨相關新聞僅在內容描述實際交流、論壇、參訪或正式會見時納入。
            if "民主進步黨" in tags and not any(w in text for w in substantive): tags.remove("民主進步黨")
            if not tags and any(w in text for w in ("無黨籍","里長","村里長","宗教交流","宮廟","同鄉會","縣市議員")):
                tags=["無黨籍／地方團體／未能判定"]
            if tags:
                x["party_tags"]=tags;x["party_tag"]="#"+tags[0];x["itinerary_tag"]=visit_label(text);politicians.append(x)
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
        events=[{"date":x.get("published_at"),"title":x.get("title"),"summary":x.get("summary"),"itinerary_tag":x.get("itinerary_tag"),"source":x.get("source"),"url":x.get("url")} for x in matching[:5]]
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
    cutoff=now()-MAX_AGE; rows=[]; enrichment_attempts=0
    for x in by.values():
        if "placehold.co" in str(x.get("thumbnail_url", "")) or "assets/news-placeholder.svg" in str(x.get("thumbnail_url", "")):
            x["thumbnail_url"]=PLACEHOLDER
        d=parse_date(x.get("published_at")) or parse_date(x.get("fetched_at"))
        if d and d>=cutoff:
            x["thumbnail_url"]=x.get("thumbnail_url") or PLACEHOLDER
            last_enriched=parse_date(x.get("last_enriched_at"))
            if (not x.get("summary") or x["thumbnail_url"]==PLACEHOLDER) and (not last_enriched or now()-last_enriched>dt.timedelta(hours=24)) and enrichment_attempts<12:
                enrichment_attempts+=1
                try:
                    im,desc=page_meta(x["url"])
                    if x["thumbnail_url"]==PLACEHOLDER and im:x["thumbnail_url"]=im
                    if not x.get("summary"):x["summary"]=clean_summary(desc)
                except Exception:pass
                x["last_enriched_at"]=stamp(now())
            if x.get("category"):rows.append(x)
    rows.sort(key=lambda x:parse_date(x.get("published_at")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc),reverse=True)
    return rows[:MAX_ITEMS]

def write_data(name,rows,updated):
    p=ROOT/"data"/name;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps({"status":"success","updated_at":updated,"data":rows},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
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
def render_site(news,pla,visits,cyber,updated):
    p=ROOT/"index.html";s=p.read_text(encoding="utf-8")
    sections=section_markup("最新彙整",news,"news-list")+section_markup("共機擾台動態專區",pla,"pla-news")+section_markup("台灣政治人物赴中訊息專區",visits,"visit-news")+section_markup("網路攻擊與認知作戰專區",cyber,"cyber-news")
    s=re.sub(r"<!-- GENERATED_SECTIONS_START -->.*?<!-- GENERATED_SECTIONS_END -->", "<!-- GENERATED_SECTIONS_START -->\n"+sections+"\n<!-- GENERATED_SECTIONS_END -->",s,flags=re.S)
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
    s=replace_marker(s,"FRESHNESS","資料更新："+esc((parse_date(updated) or now()).astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y/%m/%d %H:%M")))
    schema={"@context":"https://schema.org","@graph":[
        {"@type":"CollectionPage","url":BASE,"name":"赴中風險與兩岸資訊彙整平台","description":"整理赴中旅遊警示、中國海關與手機檢查風險、兩岸公開資訊及原始來源。","dateModified":updated,"mainEntity":{"@type":"ItemList","itemListElement":[{"@type":"ListItem","position":i+1,"name":x["title"],"url":x["url"]} for i,x in enumerate(news[:30]+pla[:15]+visits[:15]+cyber[:15])]}},
        {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":question,"acceptedAnswer":{"@type":"Answer","text":answer}} for question,answer in FAQ_ITEMS]},
        {"@type":"Dataset","name":"台海周邊共機與共艦公開動態彙整","description":"彙整公開來源所載台海周邊共機、共艦動態與統計欄位；數據只代表已收錄報導。","url":BASE+"#pla-title","dateModified":updated,"distribution":{"@type":"DataDownload","contentUrl":BASE+"data/pla_activity.json","encodingFormat":"application/json"},"isAccessibleForFree":True},
        {"@type":"Dataset","name":"台灣各政黨與中國公開接觸報導統計","description":"依公開報導整理政黨與中國公開接觸事件；同一報導涉及多黨時可能分別計數。","url":BASE+"#party-title","dateModified":updated,"distribution":{"@type":"DataDownload","contentUrl":BASE+"data/party_contact.json","encodingFormat":"application/json"},"isAccessibleForFree":True},
    ]}
    ld='<script id="generated-jsonld" type="application/ld+json">'+json.dumps(schema,ensure_ascii=False,separators=(",",":"))+'</script>'
    if "<!-- GENERATED_JSONLD -->" in s:s=s.replace("<!-- GENERATED_JSONLD -->",ld)
    else:s=re.sub(r'<script id="generated-jsonld" type="application/ld\+json">.*?</script>',ld,s,count=1,flags=re.S)
    p.write_text(s,encoding="utf-8")
def update_sitemap(updated):
    (ROOT/"sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'+BASE+'</loc><lastmod>'+updated+'</lastmod><changefreq>hourly</changefreq><priority>1.0</priority></url></urlset>\n',encoding="utf-8")

def main():
    new,successful=fetch_all();updated=stamp(now())
    names=("news.json","pla_activity.json","politicians_visit.json","cyber_cognitive.json")
    combined=merge_records(load_json(names[0]),new,successful)
    pla,visits,cyber=make_special(combined)
    write_data(names[0],combined,updated);write_data(names[1],pla,updated);write_data(names[2],visits,updated);write_data(names[3],cyber,updated);write_data("party_contact.json",party_counts(visits),updated)
    render_site(combined,pla,visits,cyber,updated);update_sitemap(updated)
    print("Feeds OK:",successful,"news:",len(combined),"PLA:",len(pla),"visits:",len(visits),"cyber:",len(cyber))
if __name__=="__main__":main()
