#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""以已核對 JSON 產生事件永久頁、專區頁及確定性摘要；不抓取或推論新事實。"""
import datetime as dt
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://b7516555-max.github.io/cross-strait-news-risk/"

def read_data(name):
    try:
        value=json.loads((ROOT/"data"/name).read_text(encoding="utf-8"))
        return value.get("data",[]) if isinstance(value,dict) else []
    except (OSError,ValueError): return []

def esc(value): return html.escape(str(value or ""),quote=True)

def safe_url(value):
    value=str(value or "")
    return value if re.match(r"^https?://",value,re.I) else ""

def wrapper(title, description, body, canonical):
    path = canonical.removeprefix(BASE)
    base_href = "../../" if path.startswith(("events/","reports/")) else "./"
    return f'''<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><base href="{base_href}"><title>{esc(title)}｜紅色滲透資訊網</title><meta name="description" content="{esc(description)}"><link rel="canonical" href="{esc(canonical)}"><meta property="og:type" content="article"><meta property="og:title" content="{esc(title)}｜紅色滲透資訊網"><meta property="og:description" content="{esc(description)}"><meta property="og:url" content="{esc(canonical)}"><meta property="og:image" content="https://b7516555-max.github.io/cross-strait-news-risk/assets/social-preview.png?v=20261217-redesign"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{esc(title)}"><meta name="twitter:description" content="{esc(description)}"><meta name="twitter:image" content="https://b7516555-max.github.io/cross-strait-news-risk/assets/social-preview.png?v=20261217-redesign"><link rel="manifest" href="manifest.webmanifest"><link rel="icon" href="assets/favicon-48.png?v=20261217-redesign"><link rel="stylesheet" href="style.css?v=20261206-p1"><script defer src="assets/qrcode.min.js"></script><script defer src="event-share.js?v=20261204-p5"></script><script defer src="observatory.js?v=20261204-p4"></script><script defer src="education.js?v=20261204-p4"></script><link rel="apple-touch-icon" href="assets/apple-touch-icon.png?v=20261217-redesign"></head><body><a class="skip-link" href="#main-content">跳至主要內容</a><header class="site-header"><a href="index.html" class="site-brand"><img src="assets/logo-shield.png?v=20261217-redesign" width="42" height="42" alt=""><span>紅色滲透資訊網<small>台灣安全與中國影響力觀測</small></span></a><button class="small-button" type="button" id="theme-toggle" aria-label="切換外觀">切換外觀</button><nav aria-label="主要導覽"><a href="index.html">首頁</a><a href="index.html#security-dashboard">安全觀測</a><a href="resilience.html">安全教育</a><a href="index.html#event-search">歷史搜尋</a><a href="transparency.html">資料透明</a></nav></header><main id="main-content" class="observatory wrap" tabindex="-1"><p class="eyebrow">PUBLIC INFORMATION OBSERVATORY</p><h1>{esc(title)}</h1><p class="lead">{esc(description)}</p>{body}</main><footer class="wrap"><p>本站為非政府公共資訊平台，整理公開資訊供查證與研究參考；不是官方緊急警報發布平台。</p><a href="transparency.html">資料來源與方法</a></footer></body></html>'''

def card(item):
    sources=item.get("sources") or ([{"name":item.get("source","公開來源"),"url":item.get("url","")} ] if item.get("url") else [])
    links="".join(f'<a rel="noopener noreferrer" target="_blank" href="{esc(safe_url(x.get("url")))}">{esc(x.get("name","原始來源"))} ↗</a>' for x in sources if safe_url(x.get("url")))
    tags=[item.get(k) for k in ("verification_status","attribution_status","judicial_status","evidence_level") if item.get(k)]
    return f'<article class="observatory-card"><p class="event-meta">{esc(item.get("event_date") or item.get("published_at") or "日期未提供")} · {esc(item.get("subcategory") or item.get("industry") or item.get("source","公開資料"))}</p><h2>{esc(item.get("title") or item.get("name"))}</h2><p>{esc(item.get("summary") or item.get("description") or item.get("claim"))}</p><div class="evidence-tags">{"".join(f"<span>{esc(t)}</span>" for t in tags)}</div><div class="source-links">{links}</div></article>'

def render_collection(filename,title,description,items, json_file):
    if not items: content='<p class="empty">目前沒有符合驗證條件的資料。來源或資料不足時不以模擬內容填補。</p>'
    else: content=''.join(card(x) for x in items)
    body=f'<p class="method-note">資料筆數：{len(items)}。每筆保留原始來源；來源機構的判斷以來源標記呈現，不作平台自身的法律或政治結論。<a href="data/{esc(json_file)}">下載 JSON 資料</a></p><section class="observatory-grid">{content}</section>'
    (ROOT/filename).write_text(wrapper(title,description,body,BASE+filename),encoding="utf-8")

def event_page(event):
    eid=event["id"]
    sources=''.join(f'<li><a rel="noopener noreferrer" target="_blank" href="{esc(safe_url(x.get("url")))}">{esc(x.get("name"))} 原始資料 ↗</a></li>' for x in event.get("sources",[]) if safe_url(x.get("url")))
    history=''.join(f'<li>{esc(x.get("date","日期未提供"))}：{esc(x.get("status","狀態更新"))} — {esc(x.get("source","來源"))}</li>' for x in event.get("judicial_history",[]))
    body=f'<article class="observatory-card"><p class="event-meta">{esc(event.get("category"))} · 事件日期：{esc(event.get("event_date") or "尚未確認")} · 發布日期：{esc(event.get("published_at") or "未提供")}</p><h2>{esc(event.get("title"))}</h2><p>{esc(event.get("summary"))}</p><h2>查證與歸因狀態</h2><dl><dt>佐證等級</dt><dd>{esc(event.get("evidence_level","D"))}（資料支持程度，不代表嚴重程度）</dd><dt>查證狀態</dt><dd>{esc(event.get("verification_status","待查證"))}</dd><dt>歸因狀態</dt><dd>{esc(event.get("attribution_status","未確認"))}</dd><dt>司法狀態</dt><dd>{esc(event.get("judicial_status","未提供"))}</dd></dl><h2>司法或更正歷程</h2><ul>{history or '<li>尚無可呈現的程序歷程。</li>'}</ul><h2>原始來源</h2><ul>{sources or '<li>來源連結尚未取得。</li>'}</ul><p class="method-note">本頁只整理來源可支持的內容；資料不足時顯示「尚無足夠公開資料判斷」。偵查、起訴或羈押不代表有罪。</p></article>'
    share=f'<section class="event-share panel"><h2>分享此公開事件</h2><p>分享時保留事件名稱、日期、來源與查證狀態。QR Code 在瀏覽器本機產生，不會把網址送往第三方服務。</p><button type="button" data-share-page>分享事件</button> <button type="button" data-copy-page>複製永久網址</button> <button type="button" data-show-qr aria-expanded="false" aria-controls="event-qr">顯示 QR Code</button> <button type="button" onclick="window.print()">列印</button><div id="event-qr" class="event-qr" hidden role="img" aria-label="此事件的永久網址 QR Code"></div></section>'
    body += share
    path=ROOT/"events"/eid/"index.html";path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(wrapper(event.get("title","公開事件"),event.get("summary","公開事件與來源資料"),body,BASE+"events/"+eid+"/"),encoding="utf-8")

def reviewed_event_page(item):
    eid=item.get("id")
    if not eid:return
    links=''.join(f'<li><a rel="noopener noreferrer" target="_blank" href="{esc(safe_url(x.get("url")))}">{esc(x.get("name","原始來源"))} ↗</a></li>' for x in item.get("sources",[]) if safe_url(x.get("url")))
    body=f'<article class="observatory-card"><p class="event-meta">分類紀錄已更新</p><h2>{esc(item.get("title"))}</h2><p>{esc(item.get("reason"))}</p><p>原先分類：{esc(item.get("previous_category"))} · 更正日期：{esc(item.get("reviewed_at"))}</p><h2>原始來源</h2><ul>{links or "<li>沒有保存可用來源連結。</li>"}</ul><p class="method-note">此永久網址保留更正歷程；此紀錄已退出事件統計，不代表原始報導內容為假。</p><a href="index.html#event-search">前往全站事件查詢</a></article>'
    path=ROOT/"events"/eid/"index.html";path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(wrapper(item.get("title","分類更正紀錄"),item.get("reason","事件分類更正紀錄"),body,BASE+"events/"+eid+"/"),encoding="utf-8")

def reports(events):
    today=dt.datetime.now(dt.timezone.utc).date()
    for kind,days in (("daily",1),("weekly",7),("monthly",30)):
        start=today-dt.timedelta(days=days-1)
        chosen=[e for e in events if (e.get("event_date") or e.get("published_at") or "")[:10] and start.isoformat() <= (e.get("event_date") or e.get("published_at"))[:10] <= today.isoformat()]
        counts={}
        for e in chosen: counts[e.get("category","未分類")]=counts.get(e.get("category","未分類"),0)+1
        summary={"period":{"start":start.isoformat(),"end":today.isoformat()},"data_basis":"實際收錄事件；依事件日期優先，無事件日期才以發布日期列入。未收錄不代表沒有事件。","event_count":len(chosen),"category_counts":counts,"event_ids":[e["id"] for e in chosen]}
        folder=ROOT/"reports"/kind;folder.mkdir(parents=True,exist_ok=True)
        out=folder/(today.isoformat()+".html");items=''.join(card(e) for e in chosen) or '<p class="empty">本期間尚無符合條件的已收錄事件；未收錄不代表沒有事件。</p>'
        body=f'<p>期間：{start.isoformat()} 至 {today.isoformat()} · 已收錄事件 {len(chosen)} 件</p><p>分類數量：{esc("、".join(k+" "+str(v) for k,v in counts.items()) or "無資料")}</p><p class="method-note">統計反映資料庫收錄，不代表事件總量或風險程度變化。事件日期優先；沒有事件日期時才使用發布日。</p><section class="observatory-grid">{items}</section>'
        report_html=wrapper(kind+"安全情勢摘要", "依公開來源資料確定性彙整；收錄量不代表風險程度。", body, BASE+"reports/"+kind+"/"+today.isoformat()+".html")
        out.write_text(report_html,encoding="utf-8")
        (folder/(today.isoformat()+".json")).write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def render_knowledge():
    knowledge=[("灰色地帶行動","描述未達傳統武裝衝突門檻、以多種手段施加壓力的分析概念；判斷個案須引用具體行為與來源，不能只由軍事活動頻率下結論。","data/pla_history.json"),("經濟脅迫","涉及經濟措施及施壓目的的分析用語。單一貿易措施本身不足以證明脅迫；需分列政策事實、發布者理由、受影響數據及主管機關判斷。","economy.html"),("情報活動與司法程序","偵查、搜索、羈押或起訴是不同程序階段；起訴不等於有罪，最終狀態應依最新裁判及官方公告更新。","index.html#national-security"),("資訊操弄與一般錯假訊息","錯假訊息是內容描述；資訊操弄需要可查驗的協同行為或來源證據。不能因為內容錯誤或涉及政治議題就直接歸因境外行為者。","cybersecurity.html"),("共機架次能說明什麼","架次是特定統計期間的活動計數，不是單獨的戰爭機率指標。不同來源的日數、月平均、累計架次口徑不可混加；缺漏資料不得視為零。","data/pla_history.json"),("公開交流與違法滲透","公開交流是活動描述；是否違法須有具體證據並依主管機關調查與司法程序判斷。不得由赴中、宗教、籍貫或政治立場推定個人風險。","exchanges.html"),("家庭社會韌性","家庭聯絡、日常物資、官方避難資訊與照護安排可提升平時準備；具體警報與行動依政府即時公告。","resilience.html"),("影像與深偽查核","影像判讀須核對原始檔案、時間、地點及其他來源；AI 偵測只可作輔助線索。","verify.html"),("赴中官方旅遊警示","旅遊警示須依主管機關最新公告與適用範圍確認；本站快照不取代官方即時資訊。","travel-safety.html"),("資訊操弄與錯誤資訊","錯誤內容與協同操弄歸因是不同主張；須有可查證的協同行為或來源證據。","cybersecurity.html"),("司法程序與證據","偵查、起訴、審判及判決確定是不同狀態，須標明來源與日期。","topics.html")]
    blocks=''.join(f'<article class="observatory-card"><h2>{esc(name)}</h2><p>{esc(definition)}</p><a href="{esc(link)}">延伸資料 ↗</a></article>' for name,definition,link in knowledge)
    page=wrapper("事件知識與查證方法","以公開來源說明安全與資訊查證概念，區分事實、立場及分析。",f'<section class="observatory-grid">{blocks}</section>',BASE+"knowledge.html")
    (ROOT/"knowledge.html").write_text(page,encoding="utf-8")

def render_reports_index():
    today=dt.datetime.now(dt.timezone.utc).date().isoformat();cards=[]
    for kind,label in (("daily","每日摘要"),("weekly","每週摘要"),("monthly","每月摘要")):
        path=f"reports/{kind}/{today}.html"
        if (ROOT/path).exists():cards.append(f'<article class="observatory-card"><h2>{label}</h2><p>統計日期：{today} · 以實際收錄事件產生</p><a href="{esc(path)}">閱讀摘要 ↗</a></article>')
    old=[]
    for kind,label in (("daily","每日"),("weekly","每週"),("monthly","每月")):
        for path in sorted((ROOT/"reports"/kind).glob("*.html"),reverse=True):
            if path.name==today+".html":continue
            old.append(f'<li><a href="{esc(path.relative_to(ROOT).as_posix())}">{label}摘要 · {esc(path.stem)}</a></li>')
    body=f'<p class="method-note">摘要使用固定模板與事件資料欄位生成。當日新收錄與事件發生日期分開；資料收錄量變化不代表實際風險變化。</p><section class="observatory-grid">{"".join(cards) or "<p class=empty>本日摘要尚未產生。</p>"}</section><h2>歷史摘要</h2><ul>{"".join(old) or "<li>尚無更早摘要。</li>"}</ul>'
    (ROOT/"reports.html").write_text(wrapper("每日、每週及每月安全觀測摘要","依已收錄公開事件產生的可追溯摘要與歷史報告。",body,BASE+"reports.html"),encoding="utf-8")

def main():
    collections=[("economy.html","經濟安全與經濟措施觀測","整理官方公開貿易及經濟政策文件，將政策事實與經濟脅迫等來源分析分開標示。","economy.json"),("legal-warfare.html","法律文件與國際地位觀測","原文、已確認事實、各方解釋與研究分析分開呈現；爭議事項不視為各方共識。","legal_warfare.json"),("cybersecurity.html","數位安全與資訊查核","依公開事件性質分流資安事件、資訊操弄報導與事實查核，不因假訊息或攻擊關鍵字自動歸因。","cybersecurity.json"),("exchanges.html","兩岸宗教、文化與民間交流","以公開活動為統計單位；一般交流不推定為滲透，並附活動來源。","exchange_events.json"),("international.html","國際台海安全觀測","保留各國政府原始文件及研究機構分析的來源身分，不將研究分析冒充政府立場。","international.json")]
    for filename,title,description,datafile in collections:render_collection(filename,title,description,read_data(datafile),datafile)
    events=read_data("events.json")
    for item in events:
        if item.get("id"):event_page(item)
    for item in read_data("event_classification_review.json"):
        reviewed_event_page(item)
    reports(events)
    render_reports_index()
    render_knowledge()
    print("Generated",len(collections),"observatory pages,",len(events),"event pages, and deterministic reports")

if __name__=="__main__":main()
