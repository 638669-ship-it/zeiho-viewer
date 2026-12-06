import os, re, time, urllib.request, sys
UA='zeiho-viewer (+https://638669-ship-it.github.io/zeiho-viewer/)'
B='https://www.nta.go.jp'
def get(u):
    time.sleep(1.2)
    try:
        return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=40).read()
    except Exception as e:
        print('NG',u,e); return b''
def save(u,b):
    p='probe/html/'+re.sub(r'[^\w.-]','_',u.replace(B,''))
    open(p,'wb').write(b)
os.makedirs('probe/html',exist_ok=True)
tops=[B+'/law/shitsugi/01.htm',B+'/law/bunshokaito/01.htm',B+'/law/tsutatsu/menu.htm',B+'/law/shitsugi/shinki.htm']
taxes=['shotoku','gensen','joto','sozoku','hyoka','hojin','shohi','inshi','hotei']
tops+=[f'{B}/law/shitsugi/{t}/01.htm' for t in taxes]
tops+=[B+p for p in ['/law/tsutatsu/kobetsu/shotoku/shinkoku/sinkoku.htm','/law/tsutatsu/kobetsu/shotoku/gensen/gensen.htm','/law/tsutatsu/kobetsu/shotoku/joto-sanrin/sanrin.htm','/law/tsutatsu/kobetsu/sozoku/souzoku.htm','/law/tsutatsu/kobetsu/hyoka/zaisan.htm','/law/tsutatsu/kobetsu/hojin/houzin.htm','/law/tsutatsu/kobetsu/kansetsu/syouhi.htm','/law/tsutatsu/kobetsu/chosyu/chosyu.htm','/law/tsutatsu/kobetsu/sonota/sonota.htm']]
for u in tops: save(u,get(u))
# 文書回答事例：目次からたどれる下位の目次を2段まで
seen=set(tops)
def links(b,base):
    from urllib.parse import urljoin
    t=b.decode('cp932','replace')
    return [urljoin(base,h).split('#')[0] for h in re.findall(r'href="([^"]+)"',t)]
b=open('probe/html/_law_bunshokaito_01.htm','rb').read()
lv1=[u for u in dict.fromkeys(links(b,B+'/law/bunshokaito/01.htm')) if '/law/bunshokaito/' in u and u not in seen][:40]
for u in lv1:
    c=get(u); save(u,c); seen.add(u)
# 各種別の事例ページを少しずつ
import random; random.seed(2)
for t in taxes[:9]:
    b=open(f'probe/html/_law_shitsugi_{t}_01.htm','rb').read()
    ls=[u for u in dict.fromkeys(links(b,f'{B}/law/shitsugi/{t}/01.htm')) if re.search(rf'/law/shitsugi/{t}/\d+/\d+\.htm',u)]
    print(t,len(ls))
    for u in random.sample(ls,min(3,len(ls))): save(u,get(u))
for u in lv1[:12]:
    p='probe/html/'+re.sub(r'[^\w.-]','_',u.replace(B,''))
    b=open(p,'rb').read()
    ls=[x for x in dict.fromkeys(links(b,u)) if '/law/bunshokaito/' in x and x not in seen and re.search(r'\.htm$',x)]
    print('bunsho',u,len(ls))
    for x in ls[:2]: save(x,get(x)); seen.add(x)
