# Fetch Wikimedia Commons categories for every attached photo; store in photo_cats(page, cats).
import json, sys, time, urllib.request, urllib.parse, subprocess, re
UA='BroKnowsATrail/1.0 (https://github.com/Piyushmishra29/bro-knows-a-trail) python-urllib'
def psql(sql, inp=None):
    return subprocess.run(['docker','compose','exec','-T','db','psql','-U','trails','-d','trails','-At','-F','\t','-c',sql],input=inp,capture_output=True,text=True,cwd='/home/piyushmishra/bro-knows-a-trail/db').stdout
psql("create table if not exists photo_cats(page text primary key, cats text)")
pages=[p for p in psql("select distinct page from photos where page not in (select page from photo_cats)").split('\n') if p]
print('todo',len(pages),flush=True)
def title(p): return urllib.parse.unquote(p.rsplit('/wiki/',1)[-1]).replace('_',' ')
def api(params):
    for i in range(6):
        try:
            r=urllib.request.Request('https://commons.wikimedia.org/w/api.php',data=urllib.parse.urlencode(params).encode(),headers={'User-Agent':UA})
            return json.load(urllib.request.urlopen(r,timeout=60))
        except urllib.error.HTTPError as e:
            time.sleep(int(e.headers.get('Retry-After') or 20)+5)
        except Exception: time.sleep(10)
    return {}
for i in range(0,len(pages),50):
    b=pages[i:i+50]; tm={title(p):p for p in b}; cats={p:[] for p in b}
    params={'action':'query','format':'json','prop':'categories','cllimit':'max','clshow':'!hidden','titles':'|'.join(tm)}
    while True:
        d=api(params); q=d.get('query',{})
        norm={n['to']:n['from'] for n in q.get('normalized',[])}
        for pg in q.get('pages',{}).values():
            t=pg.get('title'); p=tm.get(t) or tm.get(norm.get(t,''))
            if p: cats[p]+= [c['title'][9:] for c in pg.get('categories',[])]
        if 'continue' in d: params.update(d['continue'])
        else: break
    rows=''.join(p.replace('\t',' ')+'\t'+' | '.join(cats[p]).replace('\t',' ').replace('\n',' ').replace('\\','/')+'\n' for p in b)
    subprocess.run(['docker','compose','exec','-T','db','psql','-U','trails','-d','trails','-c',"create temp table t(page text,cats text); copy t from stdin; insert into photo_cats select * from t on conflict do nothing"],input=rows,capture_output=True,text=True,cwd='/home/piyushmishra/bro-knows-a-trail/db')
    if i%1000==0: print(i,flush=True)
    time.sleep(.4)
print('DONE',flush=True)
