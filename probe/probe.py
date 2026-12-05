import json, time, subprocess, urllib.request, os, statistics
S = json.load(open('probe/sample.json'))
UA = 'zeiho-viewer (+https://638669-ship-it.github.io/zeiho-viewer/)'
rows = []
for s in S:
    t = time.time()
    try:
        b = urllib.request.urlopen(urllib.request.Request(s['url'], headers={'User-Agent': UA}), timeout=60).read()
    except Exception as e:
        rows.append({**s, 'err': str(e)}); time.sleep(1.5); continue
    dt = time.time() - t
    open('/tmp/a.pdf', 'wb').write(b)
    info = subprocess.run(['pdfinfo', '/tmp/a.pdf'], capture_output=True, text=True).stdout
    pages = int(next((l.split()[-1] for l in info.splitlines() if l.startswith('Pages:')), '0'))
    txt = subprocess.run(['pdftotext', '-layout', '/tmp/a.pdf', '-'], capture_output=True, text=True).stdout
    chars = len(''.join(txt.split()))
    jp = sum(1 for c in txt if '぀' <= c <= '鿿')
    rows.append({**s, 'kb': len(b)//1024, 'sec': round(dt, 2), 'pages': pages, 'chars': chars, 'jp': jp, 'head': ''.join(txt.split())[:60]})
    time.sleep(1.5)
json.dump(rows, open('probe/result.json', 'w'), ensure_ascii=False, indent=1)
ok = [r for r in rows if 'kb' in r]
print('件数', len(rows), '取得', len(ok), '失敗', len(rows)-len(ok))
for r in rows: print(r.get('year'), r.get('type'), r.get('kb'), r.get('pages'), r.get('chars'), r.get('jp'), r.get('sec'), r.get('err',''), r.get('head',''))
for k in ['kb','pages','chars','sec']:
    v = [r[k] for r in ok]; print(k, '平均', round(statistics.mean(v),1), '中央', statistics.median(v), '最大', max(v), '合計', sum(v))
print('文字が読めない（日本語100字未満）', sum(1 for r in ok if r['jp'] < 100))
