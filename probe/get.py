import os, re, time, urllib.request, glob, random
from urllib.parse import urljoin
UA='zeiho-viewer (+https://638669-ship-it.github.io/zeiho-viewer/)'
B='https://www.nta.go.jp'
def get(u):
    time.sleep(1.2)
    try: return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=40).read()
    except Exception as e: print('NG',u,e); return b''
def save(u,b): open('probe/html/'+re.sub(r'[^\w.-]','_',u.replace(B,'')),'wb').write(b)
random.seed(5)
for f in sorted(glob.glob('probe/html/_law_tsutatsu_kobetsu_*')):
    base=B+'/law/tsutatsu/kobetsu/x/y.htm'
    t=open(f,'rb').read().decode('cp932','replace')
    ls=[h for h in dict.fromkeys(re.findall(r'href="(/law/tsutatsu/kobetsu/[^"#]+\.htm)"',t)) if '/kaisei' not in h]
    print(f,len(ls))
    for h in random.sample(ls,min(4,len(ls))):
        b=get(B+h); save(B+h,b)
        if h.endswith('index.htm'):
            subs=[urljoin(B+h,x) for x in dict.fromkeys(re.findall(r'href="([^"#]+\.htm)"',b.decode('cp932','replace'))) if not x.startswith('/') and not x.startswith('http')][:2]
            for u in subs: save(u,get(u))
