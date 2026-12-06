"""国税庁の「質疑応答事例」「文書回答事例」「個別通達（法令解釈通達のうち基本通達以外）」を集める。

出力（docs/data/hanrei/）：
  qa_items.json … 一覧 [{id, type('qa_shitsugi'|'qa_bunsho'|'qa_kobetsu'), zei(税目), sec(分類), title, date, date_s,
                        dept(回答部署), refs(関係法令通達), url}]
  qa_text.json  … {id: 本文}（照会要旨・回答要旨など。画面は必要なときだけ読む）
  qa_art.json   … 条文→事例の索引 {"法人税法": {"34": [id…]}}

条文との結び付けは、質疑応答事例は「【関係法令通達】」欄、文書回答事例は「関係する法令条項等」欄
（無ければ題名と本文）、個別通達は題名と本文から拾う。拾い方は build_hanrei_artidx.scan と同じ。

相手サイトへの配慮として1ページごとに WAIT 秒待つ。文書回答事例は一度取ったものは取り直さない
（--refetch で取り直す）。質疑応答事例は毎年改訂されるので毎回取り直す。
利用条件：国税庁ホームページは「公共データ利用規約（第1.0版）」に準拠（出典の記載が条件）。
"""
import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
from urllib.parse import urljoin, urldefrag

from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(__file__))
from build_hanrei_artidx import scan  # noqa: E402
from fetch_hanrei import wareki_to_iso  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), '..', 'docs', 'data', 'hanrei')
B = 'https://www.nta.go.jp'
UA = 'zeiho-viewer (+https://638669-ship-it.github.io/zeiho-viewer/)'
WAIT = 1.5
CACHE = None
_last = [0.0]

SHITSUGI = [('shotoku', '所得税'), ('gensen', '源泉所得税'), ('joto', '譲渡所得'), ('sozoku', '相続税・贈与税'),
            ('hyoka', '財産の評価'), ('hojin', '法人税'), ('shohi', '消費税'), ('inshi', '印紙税'), ('hotei', '法定調書')]
BUNSHO = [('shotoku/02', '所得税'), ('gensen/03', '源泉所得税'), ('joto-sanrin/04', '譲渡・山林所得'),
          ('sozoku/05', '相続税'), ('zoyo/06', '贈与税'), ('hyoka/07', '財産評価'), ('hojin/08', '法人税'),
          ('shohi/09', '消費税'), ('shozei/10', '間接諸税'), ('sonota/01', 'その他の国税')]


KOBETSU = [('shotoku/shinkoku/sinkoku', '申告所得税'), ('shotoku/gensen/gensen', '源泉所得税'), ('shotoku/joto-sanrin/sanrin', '譲渡・山林所得'),
           ('sozoku/souzoku', '相続税'), ('hyoka/zaisan', '財産評価'), ('hojin/houzin', '法人税'), ('kansetsu/syouhi', '間接税'),
           ('chosyu/chosyu', '徴収'), ('zeimuchosa/zeimuchosa', '税務調査手続'), ('hotei/shiryo', '法定資料'),
           ('denshichoubo/index', '電子帳簿保存法'), ('sonota/sonota', 'その他')]


def fetch(url):
    if CACHE is not None:
        p = os.path.join(CACHE, re.sub(r'[^\w.-]', '_', url.replace(B, '')))
        b = open(p, 'rb').read() if os.path.exists(p) else None
    else:
        w = WAIT - (time.time() - _last[0])
        if w > 0:
            time.sleep(w)
        b = None
        for i in range(3):
            try:
                req = urllib.request.Request(url, headers={'User-Agent': UA})
                b = urllib.request.urlopen(req, timeout=40).read()
                break
            except Exception as e:  # noqa: BLE001
                if getattr(e, 'code', 0) == 404:
                    break
                time.sleep(3 * (i + 1))
        _last[0] = time.time()
    if not b:
        return None
    enc = 'cp932' if re.search(rb'charset=["\']?shift_jis', b[:3000], re.I) else 'utf-8'
    return BeautifulSoup(b.decode(enc, 'replace'), 'html.parser')


def norm(s):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', s or '')).strip()


def flat(s):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s or '').lower())


def body_of(soup):
    m = soup.find(id='bodyArea') or soup.find(id='contents') or soup.body
    for t in m.find_all(['script', 'style', 'ol']):
        if t.name != 'ol' or 'breadcrumb' in (t.get('class') or []):
            t.decompose()
    for img in m.find_all('img'):       # 丸数字の画像（alt="1" など）を文字に戻す
        alt = img.get('alt') or ''
        img.replace_with(f'({alt})' if re.fullmatch(r'\d{1,2}', alt) else '')
    return m


def collect_shitsugi(have, limit=0, refetch=True):
    items, texts = [], {}
    for key, zei in SHITSUGI:
        top = f'{B}/law/shitsugi/{key}/01.htm'
        s = fetch(top)
        if not s:
            print(f'  目次が読めません：{top}', file=sys.stderr)
            continue
        sec, n0, seen = '', len(items), set()
        for p in body_of(s).find_all(['p', 'li', 'h2', 'h3']):
            if p.find('a', id=re.compile(r'^a-')) or p.find('a', attrs={'name': re.compile(r'^a-')}):
                sec = norm(p.get_text()).strip('()（）')
            a = p.find('a', href=re.compile(rf'/law/shitsugi/{key}/[\w-]+/[\w-]+\.htm'))
            if not a:
                continue
            url = urldefrag(urljoin(top, a['href']))[0]
            if url in seen:
                continue
            seen.add(url)
            items.append({'type': 'qa_shitsugi', 'zei': zei, 'sec': sec, 'title': norm(a.get_text()), 'url': url})
        print(f'  質疑応答事例 {zei}：{len(items) - n0} 件')
    if limit:
        items = items[:limit]
    out = []
    for x in items:
        old = have.get(x['url'])
        if old and not refetch:
            out.append({**x, **old['meta'], '_text': old['text']})
            continue
        s = fetch(x['url'])
        if not s:
            if CACHE is None:
                print(f'  読めませんでした：{x["url"]}', file=sys.stderr)
                out.append({**x, 'refs': '', 'date': '', 'date_s': '', 'dept': ''})
            continue
        m = body_of(s)
        parts, cur = {}, None
        for el in m.find_all(['h1', 'h2', 'p', 'table', 'ul', 'ol', 'div'], recursive=True):
            if el.name == 'h2':
                cur = norm(el.get_text()).strip('【】')
                continue
            if el.name == 'h1' or cur is None or el.find_parent(['table', 'ul', 'ol']) or el.name == 'div':
                continue
            if 'red' in (el.get('class') or []) or norm(el.get_text()).startswith('注記'):
                cur = '注記'
            parts.setdefault(cur, []).append(norm(el.get_text(' ')))
        refs = ' '.join(parts.get('関係法令通達', []))
        asof = re.search(r'(令和|平成)\s*(元|\d+)\s*年\s*\d+\s*月\s*\d+\s*日現在', norm(' '.join(parts.get('注記', []))))
        h1 = m.find('h1')
        x = {**x, 'title': norm(h1.get_text()) if h1 else x['title'], 'refs': refs,
             'date': wareki_to_iso(asof.group(0)) if asof else '', 'date_s': (asof.group(0) + 'の法令等') if asof else '', 'dept': ''}
        body = ' '.join(f'【{k}】' + ' '.join(v) for k, v in parts.items() if k not in ('注記', '関係法令通達', '法令等'))
        x['_text'] = body
        out.append(x)
    return out


def collect_bunsho(have_text, limit=0, refetch=False):
    items, seen = [], {}
    for path, zei in BUNSHO:
        top = f'{B}/law/bunshokaito/{path}.htm'
        s = fetch(top)
        if not s:
            print(f'  目次が読めません：{top}', file=sys.stderr)
            continue
        n0 = len(items)
        for tb in body_of(s).find_all('table'):
            row = {norm(tr.find('th').get_text()): tr.find('td') for tr in tb.find_all('tr') if tr.find('th') and tr.find('td')}
            td = row.get('照会事項')
            if td is None:
                continue
            for a in td.find_all('a', href=re.compile(r'\.htm')):
                url = urldefrag(urljoin(top, a['href']))[0]
                if url in seen:
                    continue
                ds = norm(row['回答年月日'].get_text()) if '回答年月日' in row else ''
                x = {'type': 'qa_bunsho', 'zei': zei, 'sec': '', 'title': norm(a.get_text()), 'url': url,
                     'date': wareki_to_iso(ds), 'date_s': ds,
                     'dept': norm(row['回答部署'].get_text()) if '回答部署' in row else '', 'refs': ''}
                seen[url] = x
                items.append(x)
        print(f'  文書回答事例 {zei}：{len(items) - n0} 件')
    if limit:
        items = items[:limit]
    out = []
    for x in items:
        old = have_text.get(x['url'])
        if old and not refetch:
            x['refs'], x['_text'] = old['meta']['refs'], old['text']
            out.append(x)
            continue
        s = fetch(x['url'])
        if not s:
            if CACHE is None:
                print(f'  読めませんでした：{x["url"]}', file=sys.stderr)
                out.append(x)
            continue
        m = body_of(s)
        for th in m.find_all('th'):
            if '関係する法令条項' in th.get_text():
                td = th.find_next_sibling('td') or (th.find_parent('tr').find('td') if th.find_parent('tr') else None)
                if td:
                    x['refs'] = norm(td.get_text(' '))
                break
        text = norm(m.get_text(' '))
        # 別紙（照会の中身）があれば続けて読む（2ページまで）
        subs = []
        for a in m.find_all('a', href=re.compile(r'besshi[\w-]*\.htm')):
            u = urldefrag(urljoin(x['url'], a['href']))[0]
            if u not in subs and u != x['url']:
                subs.append(u)
        for u in subs[:2]:
            s2 = fetch(u)
            if s2:
                text += ' ' + norm(body_of(s2).get_text(' '))
        x['_text'] = text[:60000]
        out.append(x)
    return out


def collect_kobetsu(have, limit=0, refetch=False):
    items, seen = [], set()
    for path, zei in KOBETSU:
        top = f'{B}/law/tsutatsu/kobetsu/{path}.htm'
        s = fetch(top)
        if not s:
            print(f'  目次が読めません：{top}', file=sys.stderr)
            continue
        n0 = len(items)
        for a in body_of(s).find_all('a', href=re.compile(r'\.htm')):
            url = urldefrag(urljoin(top, a['href']))[0]
            title = norm(a.get_text())
            if '/law/tsutatsu/kobetsu/' not in url or '/kaisei' in url or url == top or url in seen:
                continue
            if not title or '一部改正通達' in title or title.endswith('目次'):
                continue
            seen.add(url)
            items.append({'type': 'qa_kobetsu', 'zei': zei, 'sec': '', 'title': title, 'url': url,
                          'date': '', 'date_s': '', 'dept': '', 'refs': ''})
        print(f'  個別通達 {zei}：{len(items) - n0} 件')
    if limit:
        items = items[:limit]
    out = []
    for x in items:
        old = have.get(x['url'])
        if old and not refetch:
            out.append({**x, **old['meta'], '_text': old['text']})
            continue
        s = fetch(x['url'])
        if not s:
            if CACHE is None:
                print(f'  読めませんでした：{x["url"]}', file=sys.stderr)
                out.append(x)
            continue
        m = body_of(s)
        h1 = m.find('h1')
        if h1 and len(norm(h1.get_text())) > 4:
            x['title'] = norm(h1.get_text())
        text = norm(m.get_text(' '))
        d = re.search(r'(昭和|平成|令和)\s*(元|\d+)\s*年\s*\d+\s*月\s*\d+\s*日', text)
        if d:
            x['date_s'], x['date'] = d.group(0).replace(' ', ''), wareki_to_iso(d.group(0))
        x['_text'] = text[:60000]
        out.append(x)
    return out


def main():
    global CACHE
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', help='試験用：このフォルダにあるページだけで作る')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--refetch', default='qa_shitsugi',
                    help='取り直す種類（カンマ区切り。既定は質疑応答事例だけ。all で全部、none で新しいものだけ）')
    args = ap.parse_args()
    CACHE = args.cache
    t0 = time.time()

    # 文書回答事例は、前回までに取った本文を使い回す
    have = {}
    old_urls = {}
    try:
        old_items = json.load(open(os.path.join(ROOT, 'qa_items.json'), encoding='utf-8'))
        old_text = json.load(open(os.path.join(ROOT, 'qa_text.json'), encoding='utf-8'))
        for o in old_items:
            old_urls[o['url']] = o
            if old_text.get(o['id']):
                have[o['url']] = {'text': old_text[o['id']],
                                  'meta': {k: o.get(k, '') for k in ('title', 'refs', 'date', 'date_s', 'dept')}}
    except (OSError, ValueError):
        pass

    rf = {'all': {'qa_shitsugi', 'qa_bunsho', 'qa_kobetsu'}, 'none': set()}.get(args.refetch, set(args.refetch.split(',')))
    items = (collect_shitsugi(have, args.limit, 'qa_shitsugi' in rf) + collect_bunsho(have, args.limit, 'qa_bunsho' in rf)
             + collect_kobetsu(have, args.limit, 'qa_kobetsu' in rf))
    if CACHE is None and len(items) < 2000:
        print(f'件数が少なすぎます（{len(items)} 件）。保存しません。', file=sys.stderr)
        sys.exit(1)

    # id は URL から作る（毎回同じ番号になるように）
    texts, art = {}, {}
    for x in items:
        x['id'] = re.sub(r'^/(law|about/organization)/', '', x['url'].replace(B, '')).replace('.htm', '').replace('/index', '')
        t = x.pop('_text', '')
        if t:
            texts[x['id']] = t
        src = x['refs'] if x['refs'] else (x['title'] + ' ' + t if x['type'] != 'qa_shitsugi' else '')
        for law, jo in scan(flat(src)):
            art.setdefault(law, {}).setdefault(jo, []).append(x['id'])
    items.sort(key=lambda x: (x['type'], x['date'] or ''), reverse=True)

    def dump(name, obj):
        data = json.dumps(obj, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
        open(os.path.join(ROOT, name), 'w', encoding='utf-8').write(data)
        return len(data.encode('utf-8'))

    b1, b2, b3 = dump('qa_items.json', items), dump('qa_text.json', texts), dump('qa_art.json', art)
    ns = sum(1 for x in items if x['type'] == 'qa_shitsugi')
    nb = sum(1 for x in items if x['type'] == 'qa_bunsho')
    nk = len(items) - ns - nb
    norefs = sum(1 for x in items if x['type'] == 'qa_shitsugi' and not x['refs'])
    notext = sum(1 for x in items if x['id'] not in texts)
    print(f'質疑応答事例 {ns} 件／文書回答事例 {nb} 件／個別通達 {nk} 件／本文なし {notext} 件／質疑応答で関係法令通達の欄なし {norefs} 件／'
          f'条文と事例の組 {sum(len(v) for d in art.values() for v in d.values())}／'
          f'一覧 {b1 / 1e6:.2f}MB・本文 {b2 / 1e6:.2f}MB・索引 {b3 / 1e6:.2f}MB（{(time.time() - t0) / 60:.0f}分）')

    # 前回からの増減（毎月の更新で、何が新しく載ったかを記録に残す）
    names = {'qa_shitsugi': '質疑応答事例', 'qa_bunsho': '文書回答事例', 'qa_kobetsu': '個別通達'}
    now_urls = {x['url']: x for x in items}
    added = [x for u, x in now_urls.items() if u not in old_urls]
    gone = [o for u, o in old_urls.items() if u not in now_urls]
    if old_urls:
        for t, nm in names.items():
            a = [x for x in added if x['type'] == t]
            g = [o for o in gone if o['type'] == t]
            print(f'前回から：{nm} 新しく載った {len(a)} 件・無くなった {len(g)} 件')
            for x in a[:20]:
                print(f'  ＋ {x["title"][:60]}')
            for o in g[:20]:
                print(f'  － {o["title"][:60]}')

    if CACHE is None:
        mp = os.path.join(ROOT, 'meta.json')
        meta = json.load(open(mp, encoding='utf-8'))
        meta.setdefault('counts', {}).update({'qa_shitsugi': ns, 'qa_bunsho': nb, 'qa_kobetsu': nk})
        json.dump(meta, open(mp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
