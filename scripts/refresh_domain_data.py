#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""將既有公開資料按明確規則分流；不推定操弄歸因、不覆寫舊資料檔。"""
import datetime as dt
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def load(name):
    try:return json.loads((ROOT/'data'/name).read_text(encoding='utf-8'))
    except (OSError,ValueError):return {"status":"unavailable","data":[]}
def save(name,payload):
    path=ROOT/'data'/name;tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(path)
def text(row):return ' '.join(str(row.get(k) or '') for k in ('title','summary','claim','explanation'))
def main():
    stamp=dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z')
    old=load('cyber_cognitive.json'); rows=old.get('data',[])
    security=[]; influence=[]
    for row in rows:
        value=text(row);host=str(row.get('source_url') or row.get('url') or '').lower()
        direct_security=any(x in value for x in ('遭駭','遭受攻擊','遭入侵','勒索軟體','資料外洩','個資外洩','漏洞遭利用','DDoS攻擊'))
        target=any(x in value for x in ('政府機關','公務機關','關鍵基礎設施','企業','系統','網站','資料庫','電信'))
        official=any(x in host for x in ('gov.tw','nics.nat.gov.tw','cna.com.tw','pts.org.tw','ltn.com.tw'))
        if direct_security and target and official:
            item=dict(row);item.update({'category':'資安事件','attribution_status':'未確認；未依關鍵字推定攻擊者','verification_status':'公開報導；應查原始公告','evidence_level':'C'});security.append(item);continue
        coordinated=any(x in value for x in ('協同行為','協同網路','假帳號網絡','網路水軍','境外資訊操弄','資訊操弄網絡'))
        source_supported=any(x in host for x in ('gov.tw','nics.nat.gov.tw','cna.com.tw','pts.org.tw','tfc-taiwan.org.tw','mygopen.com'))
        if coordinated and source_supported:
            item=dict(row);item.update({'category':'資訊操弄公開報導','attribution_status':'僅依來源明確表述；未由本站獨立歸因','verification_status':'來源說法待原文查證','evidence_level':'C'});influence.append(item)
    # 事實查核維持獨立原檔；本次不以一般假訊息新聞冒充查核結論。
    security_by_url={x.get('id') or x.get('url'):x for x in security}
    security_by_url['moda-government-threat-stats-2025']={'id':'moda-government-threat-stats-2025','title':'數發部公布114年度政府資安威脅統計','category':'資安威脅統計','event_date':None,'published_at':None,'summary':'數發部資通安全署114年政府資安威脅統計列示：資訊蒐集36.5%、入侵攻擊27.8%、入侵嘗試19.8%，另有惡意內容、惡意程式、服務阻斷、資訊內容安全、詐欺攻擊及系統弱點等類型。該統計是威脅情資分類，不等於已確認成功入侵事件，也不對攻擊者作來源歸因。','evidence_level':'A','verification_status':'政府年度統計文件','attribution_status':'未提供攻擊者歸因；不得據此推定','source':'數發部資通安全署','url':'https://www-api.moda.gov.tw/File/Get/acs/zh-tw/xcIAJQzhitab5T1#page=16','sources':[{'name':'數發部資通安全署114年政府資安威脅統計','url':'https://www-api.moda.gov.tw/File/Get/acs/zh-tw/xcIAJQzhitab5T1#page=16','source_type':'政府統計文件','is_primary_source':True}]}
    save('cybersecurity.json',{'status':old.get('status','success'),'updated_at':stamp,'classification_note':'僅納入明確攻擊事件、明確受影響對象及可靠公開來源；無法確認攻擊者時歸因標示未確認。政府年度威脅情資統計另標示為統計而非成功入侵事件。','data':list(security_by_url.values())})
    save('information_operations.json',{'status':old.get('status','success'),'updated_at':stamp,'classification_note':'僅納入來源明確記載協同行為／資訊操弄的報導；提及假訊息或認知作戰本身不足以成立分類或歸因。','data':influence})
    existing=load('exchange_events.json').get('data',[]);by={x.get('id') or x.get('url'):x for x in existing}
    for row in load('politicians_visit.json').get('data',[]):
        value=text(row);title=str(row.get('title') or '')
        if not any(term in value for term in ('赴北京','赴上海','赴廈門','赴中參訪','赴中交流','赴陸參訪','赴陸交流','會見宋濤','與宋濤會見','出席海峽論壇','出席雙城論壇')):continue
        # 民間活動專區不建立個人風險檔案，只收有明確公開行程語句的活動；保留少量人物名稱用於識別公開活動。
        person=next((name for name,_,_ in __import__('fetch_all').POLITICIAN_DIRECTORY if name in title), '')
        subject=next((name for name in ('宋濤','國台辦','海峽論壇','雙城論壇') if name in value), '')
        if not person or not subject:continue
        activity_key=person+'|'+subject
        activity_id='exchange_'+__import__('hashlib').sha256(activity_key.encode('utf-8')).hexdigest()[:14]
        item=by.get(activity_id,{'id':activity_id,'title':title,'summary':row.get('summary',''),'person':person,'activity_type':row.get('itinerary_tag') or '公開交流','contact_object':subject,'sources':[],'related_reports':[]})
        url=row.get('url','')
        if url and not any(s.get('url')==url for s in item['sources']):item['sources'].append({'name':row.get('source','公開媒體'),'url':url,'published_at':row.get('published_at')})
        item['related_reports'].append({'title':title,'published_at':row.get('published_at')})
        if (row.get('published_at') or '')>(item.get('published_at') or ''):item['title']=title;item['summary']=row.get('summary','');item['published_at']=row.get('published_at')
        item.update({'category':'公開交流活動','event_date':row.get('event_date'),'attribution_status':'不適用；不由交流行為推定風險','evidence_level':'C'})
        by[activity_id]=item
    exchanges=sorted(by.values(),key=lambda x:x.get('event_date') or x.get('published_at') or '',reverse=True)[:200]
    save('exchange_events.json',{'status':'success','updated_at':stamp,'unit':'公開活動/事件；不建立民間個人名單','data':exchanges})
    print('Split',len(rows),'legacy records into',len(security),'security events and',len(influence),'supported information-operation reports; exchanges',len(exchanges))
if __name__=='__main__':main()
