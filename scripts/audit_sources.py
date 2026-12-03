#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""對設定來源做可重現連線/RSS/發布者/robots抽查，輸出 source_audit.json。"""
import concurrent.futures
import datetime as dt
import json
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from pathlib import Path
import fetch_all

ROOT=Path(__file__).resolve().parents[1]
BOT='PublicNewsDigest/1.0'
TIMEOUT=6

def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; '+BOT+')'})
    with urllib.request.urlopen(req,timeout=TIMEOUT) as res:return res.status,res.read(600000)

def host_of(url):return (urllib.parse.urlsplit(url).hostname or '').lower()

def robot_check(host,url):
    if not host:return None,'missing_host'
    robots_url='https://'+host+'/robots.txt'
    try:
        _,body=get(robots_url);parser=urllib.robotparser.RobotFileParser();parser.set_url(robots_url);parser.parse(body.decode('utf-8','replace').splitlines())
        return parser.can_fetch(BOT,url),''
    except urllib.error.HTTPError as exc:
        if exc.code==404:return True,'robots.txt_not_found'
        return None,'robots_http_'+str(exc.code)
    except Exception as exc:return None,type(exc).__name__

def source_spec(item):
    url=item.get('url') if item.get('type')=='rss' else 'https://news.google.com/rss/search?q='+urllib.parse.quote(item.get('query',''))+'&hl=zh-TW&gl=TW&ceid=TW:zh-Hant'
    return item,url

def audit(spec):
    item,url=spec;source_id=item.get('id');name=item.get('name');kind=item.get('type');expected=(item.get('expected_domain') or '').lower();expected_endpoint=(item.get('endpoint_domain') or expected).lower();endpoint_host=host_of(url);checked=dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z')
    row={'source_id':source_id,'source':name,'url':url,'source_type':item.get('source_type',kind),'is_primary_source':bool(item.get('is_primary_source',False)),'expected_domain':expected,'expected_endpoint_domain':expected_endpoint,'endpoint_domain':endpoint_host,'last_checked_at':checked,'last_success_at':'','records_fetched':0,'records_accepted':0,'records_rejected':0,'rejection_reason':'','coverage_notes':item.get('coverage_notes',''),'terms_review':'網站條款及robots規範仍須依來源政策人工確認；本稽核不作授權判定。'}
    try:
        status,body=get(url);row['http_status']=status;root=ET.fromstring(body)
        entries=[]
        for node in root.iter():
            if node.tag.rsplit('}',1)[-1].lower() not in ('item','entry'):continue
            title=fetch_all.child(node,{'title'});link=fetch_all.child(node,{'link'})
            if not link:
                link=next((child.attrib.get('href','') for child in node if child.tag.rsplit('}',1)[-1].lower()=='link'), '')
            publisher=next((child for child in node if child.tag.rsplit('}',1)[-1].lower()=='source'),None)
            source_url=fetch_all.norm_url(publisher.attrib.get('url','')) if publisher is not None else ''
            entries.append({'title':title,'url':fetch_all.norm_url(link),'source_url':source_url,'summary':fetch_all.clean_summary(fetch_all.child(node,{'description','summary','content'}))})
        row['records_fetched']=len(entries)
        if kind=='rss':
            meta={'category':item.get('category','news'),'expected_domain':expected,'source_type':item.get('source_type','rss')}
            accepted=[x for x in entries if x.get('url') and fetch_all.query_accepts(x,meta)]
            row['records_accepted']=len(accepted);row['records_rejected']=len(entries)-len(accepted);row['status']='success' if entries else 'no_new_items'
            if entries and not accepted:row['status']='records_rejected';row['rejection_reason']=item.get('rejection_reason','Feed項目未通過目前事件分類條件')
            publisher_hosts=sorted({host_of(x['url']) for x in accepted if host_of(x['url'])})
            row['observed_link_domains']=publisher_hosts[:20]
            if expected_endpoint and endpoint_host!=expected_endpoint and not endpoint_host.endswith('.'+expected_endpoint):row['rejection_reason']='設定預期端點網域與實際URL不一致'
        else:
            meta={'category':item.get('category','news'),'expected_domain':expected,'source_type':'news_search'}
            accepted=[x for x in entries if fetch_all.query_accepts(x,meta)]
            row['records_accepted']=len(accepted);row['records_rejected']=len(entries)-len(accepted)
            publishers=sorted({host_of(x.get('source_url','')) for x in entries if x.get('source_url')})
            row['publisher_domains']=publishers[:30]
            matching=[x for x in accepted if not expected or host_of(x.get('source_url',''))==expected or host_of(x.get('source_url','')).endswith('.'+expected)]
            row['records_expected_domain_match']=len(matching)
            row['status']='success' if accepted else ('no_new_items' if not entries else 'records_rejected')
            if entries and not accepted:row['rejection_reason']=item.get('rejection_reason','搜尋結果未通過事件條件')
            if expected and entries and not matching:row['status']='publisher_domain_mismatch';row['rejection_reason']='搜尋結果 publisher URL 與設定官方網域不符'
        row['last_success_at']=checked
        # 檢查實際抓取的端點。Google News 搜尋不是直接抓取發布者網站，
        # 不可把 news.google.com 的 robots 政策誤標成發布媒體拒絕。
        row['endpoint_robots_allowed'],row['endpoint_robots_status']=robot_check(endpoint_host,url)
        if kind=='rss':
            row['publisher_robots_status']='not_checked'
            if row['endpoint_robots_allowed'] is False:row['status']='robots_disallow'
        else:
            row['publisher_robots_status']='not_crawled_via_search'
    except ET.ParseError as exc:row.update({'status':'parse_failed','error':str(exc)[:160]})
    except urllib.error.HTTPError as exc:row.update({'status':'service_stopped' if exc.code in (404,410) else 'connection_failed','http_status':exc.code,'error':str(exc)[:160]})
    except Exception as exc:row.update({'status':'connection_failed','error':type(exc).__name__+': '+str(exc)[:140]})
    return row

def main():
    config=json.loads((ROOT/'config/sources.json').read_text(encoding='utf-8'))
    items=[x for x in config.get('sources',[]) if x.get('enabled',True)]
    specs=[source_spec(x) for x in items]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8,max(1,len(specs)))) as pool:results=list(pool.map(audit,specs))
    counts={}
    for row in results:counts[row['status']]=counts.get(row['status'],0)+1
    duplicate_urls={}
    for row in results:duplicate_urls[row['url']]=duplicate_urls.get(row['url'],0)+1
    duplicates=[url for url,count in duplicate_urls.items() if count>1]
    payload={'status':'success' if results else 'not_yet_fetched','updated_at':dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z'),'summary':{'checked':len(results),'statuses':counts,'duplicate_endpoints':len(duplicates)},'data':results,'limitations':['連線成功或RSS可解析不代表報導正確、完整或來源具官方性。','Google News 搜尋只作候選；依RSS publisher URL核對預期網域。','robots.txt只是一項自動檢查；網站條款及公開資料使用條件仍須人工確認。','搜尋結果來源若缺publisher URL，不能視為符合指定官方網域。']}
    (ROOT/'data/source_audit.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(payload['summary'],ensure_ascii=False))

if __name__=='__main__':main()
