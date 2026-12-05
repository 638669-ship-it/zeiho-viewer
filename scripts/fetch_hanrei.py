"""裁決・判決の一覧を集めて docs/data/hanrei/ に JSON で書き出す。

集めるもの（どれも公開されている一次情報）
  1. 国税不服審判所「公表裁決事例」の目次（裁決事例集 No.43 以降の全号）
       https://www.kfs.go.jp/service/JP/index.html
  2. 国税不服審判所「公表裁決事例要旨」の本文（税法ごとの分類ページ）
       https://www.kfs.go.jp/service/MP/index.html
  3. 国税庁「税務訴訟資料」の課税関係判決・徴収関係判決の目次
       https://www.nta.go.jp/about/organization/ntc/soshoshiryo/index.htm

利用条件：両サイトとも「公共データ利用規約（第1.0版）」に準拠（出典の記載が条件）。
robots.txt で上記のパスは止められていない（2026-12-06 確認）。
相手のサーバーに負担をかけないよう、1回ごとに間を空けて取りに行く。

使い方:
  python scripts/fetch_hanrei.py            # 全部集める
  python scripts/fetch_hanrei.py --no-yoshi # 要旨本文を飛ばす（速い）
  python scripts/fetch_hanrei.py --cache DIR  # DIR に保存済みのページを優先して使う（試験用）
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
from urllib.parse import urljoin, urldefrag

from bs4 import BeautifulSoup

UA = 'zeiho-viewer (+https://638669-ship-it.github.io/zeiho-viewer/)'
WAIT = 1.5  # 秒。相手サーバーへの間隔
OUT = os.path.join(os.path.dirname(__file__), '..', 'docs', 'data', 'hanrei')

KFS_JP = 'https://www.kfs.go.jp/service/JP/index.html'
KFS_MP = 'https://www.kfs.go.jp/service/MP/index.html'
NTA_KAZEI = 'https://www.nta.go.jp/about/organization/ntc/soshoshiryo/kazei/index.htm'
NTA_CHOSHU = 'https://www.nta.go.jp/about/organization/ntc/soshoshiryo/choshu/index.htm'

CACHE = None
_last = [0.0]


def fetch(url):
    """ページを取って文字列で返す（両サイトとも Shift_JIS）。失敗したら None。"""
    if CACHE:
        p = os.path.join(CACHE, re.sub(r'[^\w.-]', '_', url))
        if os.path.exists(p):
            return open(p, 'rb').read().decode('cp932', errors='replace')
        return None  # 試験用：手元に無いページは取りに行かない
    wait = WAIT - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                b = r.read()
            _last[0] = time.time()
            m = re.search(rb'charset=["\']?([\w-]+)', b[:2000], re.I)
            enc = (m.group(1).decode().lower() if m else 'cp932')
            if enc in ('shift_jis', 'sjis', 'x-sjis', 'shift-jis'):
                enc = 'cp932'
            return b.decode(enc, errors='replace')
        except Exception as e:  # noqa: BLE001
            print(f'  取得失敗（{i + 1}回目）{url}: {e}', file=sys.stderr)
            time.sleep(5 * (i + 1))
    return None


def norm(s):
    s = unicodedata.normalize('NFKC', s or '')
    s = re.sub(r'\s+', ' ', s).strip()
    return s


ERA = {'明治': 1867, '大正': 1911, '昭和': 1925, '平成': 1988, '令和': 2018}


ERA1 = {'明': '明治', '大': '大正', '昭': '昭和', '平': '平成', '令': '令和'}


def wareki_to_iso(s):
    """「令和6年10月22日」「平21.11.16」→ 西暦の日付。読めなければ ''。"""
    s = norm(s)
    m = re.search(r'(明治|大正|昭和|平成|令和)\s*(元|\d+)\s*年\s*(\d+)\s*月\s*(\d+)\s*日', s)
    if m:
        era, y, mo, d = m.groups()
    else:
        m = re.search(r'(明|大|昭|平|令)\s*(元|\d+)\.(\d+)\.(\d+)', s)
        if not m:
            return ''
        era, y, mo, d = ERA1[m.group(1)], m.group(2), m.group(3), m.group(4)
    y = 1 if y == '元' else int(y)
    try:
        return dt.date(ERA[era] + y, int(mo), int(d)).isoformat()
    except ValueError:
        return ''


# 目次ごとに見出しの書き方が少し違うものをそろえる
ZEIHO_FIX = {'相続税関係': '相続税法関係', '徴収税法関係': '国税徴収法関係', '法人税法': '法人税法関係'}


def text_of(el):
    """img の alt（①②など）も文字として拾う。"""
    for img in el.find_all('img'):
        img.replace_with(img.get('alt', ''))
    return norm(el.get_text(' '))


# ───────────────────────── 1. 公表裁決事例の目次

def collect_saiketsu():
    top = fetch(KFS_JP)
    if not top:
        raise SystemExit('公表裁決事例の一覧が取れませんでした')
    soup = BeautifulSoup(top, 'html.parser')
    idx_links = []
    for a in soup.find_all('a', href=True):
        if re.match(r'idx/\d+\.html$', a['href']):
            u = urljoin(KFS_JP, a['href'])
            if u not in [x[0] for x in idx_links]:
                idx_links.append((u, norm(a.get_text())))
    print(f'公表裁決事例：目次 {len(idx_links)} ページ')
    out = []
    for url, label in idx_links:
        html = fetch(url)
        if not html:
            print(f'  目次を飛ばしました：{url}', file=sys.stderr)
            continue
        s = BeautifulSoup(html, 'html.parser')
        no = re.search(r'idx/(\d+)\.html', url).group(1)
        h1 = norm(s.find('h1').get_text()) if s.find('h1') else label
        main = s.find('h1').parent if s.find('h1') else s
        zeiho = bunrui = ''
        for el in main.find_all(['h2', 'h3', 'div']):
            if el.name == 'h2':
                zeiho = norm(el.get_text())
                zeiho = ZEIHO_FIX.get(zeiho, zeiho)
                continue
            if el.name == 'h3':
                bunrui = norm(el.get_text()).strip('（）()')
                continue
            if 'article' not in (el.get('class') or []):
                continue
            ps = el.find_all('p')
            point = el.find('p', class_='article_point')
            date_p = el.find('p', class_='article_date')
            body = [p for p in ps if p is not point and p is not date_p]
            title = text_of(body[0]) if body else ''
            if not title:
                continue
            yoshi_url = jirei_url = ''
            if point:
                for a in point.find_all('a', href=True):
                    t = norm(a.get_text())
                    if '要旨' in t:
                        yoshi_url = urljoin(url, a['href'])
                    elif '裁決事例' in t:
                        jirei_url = urljoin(url, a['href'])
            date_s = norm(date_p.get_text()) if date_p else ''
            m = re.search(r'[・／/]\s*([^・／/()（）]*?)\s*[)）]\s*$', title)
            out.append({
                'type': 'saiketsu',
                'no': int(no),
                'shu': h1,
                'zeiho': zeiho,
                'bunrui': bunrui,
                'title': title,
                'kekka': norm(m.group(1)) if m else '',
                'date': wareki_to_iso(date_s),
                'date_s': date_s.replace('裁決', '').strip(),
                'url': jirei_url,
                'yoshi_url': yoshi_url,
            })
        print(f'  {h1}：累計 {len(out)} 件')
    return out


# ───────────────────────── 2. 公表裁決事例要旨の本文

def collect_yoshi():
    """要旨ページを税法ごとにたどり、{裁決事例（全文）のURL: 要旨本文} を返す。

    結び付けは、要旨の各記事に付いている「裁決事例集 No.○ - ○頁」のリンク先
    （＝裁決事例の全文ページ）で行う。目次側の「#y02」のようなページ内の位置の印は、
    同じページに事例が足されるとずれるため使わない（2026-12-06 の検証で、位置の印で
    結び付けると別の事例の要旨が付くものがあると分かった）。
    """
    seen, queue, texts = set(), [KFS_MP], {}
    base = 'https://www.kfs.go.jp/service/MP/'
    n_art = n_nolink = 0
    while queue:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        html = fetch(url)
        if not html:
            continue
        s = BeautifulSoup(html, 'html.parser')
        h1 = s.find('h1')
        main = h1.parent if h1 else s
        for a in main.find_all('a', href=True):
            u = urldefrag(urljoin(url, a['href']))[0]
            if u.startswith(base) and u.endswith('.html') and u not in seen:
                queue.append(u)
        for art in main.find_all('div', class_='article'):
            point = art.find('p', class_='article_point')
            date_p = art.find('p', class_='article_date')
            jp = ''
            if point:
                for a in point.find_all('a', href=True):
                    u = urldefrag(urljoin(url, a['href']))[0]
                    if '/service/JP/' in u:
                        jp = u
                        break
            ps = art.find_all('p')
            body = ' '.join(text_of(p) for p in ps if p is not point and p is not date_p)
            if not body:
                continue
            n_art += 1
            if not jp:
                n_nolink += 1  # 平成3年以前など、全文が公表されていない要旨
                continue
            if jp in texts and body not in texts[jp]:
                texts[jp] += ' ／ ' + body   # 1つの裁決に論点が複数あるとき
            else:
                texts.setdefault(jp, body)
        if len(seen) % 50 == 0:
            print(f'  要旨：{len(seen)} ページ・{n_art} 件')
    print(f'公表裁決事例要旨：{len(seen)} ページ・要旨 {n_art} 件'
          f'（全文ページへのリンクあり {n_art - n_nolink} 件・なし {n_nolink} 件）・裁決 {len(texts)} 件分')
    return texts


# ───────────────────────── 3. 税務訴訟資料（判決）の目次

ZEIMOKU = ['相続税', '贈与税', '法人税', '所得税', '消費税', '源泉', '地方法人税', '印紙税', '登録免許税',
           '酒税', '関税', '固定資産税', '住民税', '事業税', '不動産取得税', '加算税', '延滞税',
           '差押', '滞納', '第二次納税義務', '供託', '公売']


def collect_sosho(index_url, kind):
    top = fetch(index_url)
    if not top:
        raise SystemExit(f'税務訴訟資料の一覧が取れませんでした：{index_url}')
    soup = BeautifulSoup(top, 'html.parser')
    years = []
    for a in soup.find_all('a', href=True):
        if re.search(r'/(\d{4})/index\.htm$', a['href']):
            u = urljoin(index_url, a['href'])
            if u not in [y[0] for y in years]:
                years.append((u, norm(a.get_text())))
    print(f'税務訴訟資料（{kind}）：{len(years)} 年分')
    out = []
    for url, label in years:
        html = fetch(url)
        if not html:
            print(f'  飛ばしました：{url}', file=sys.stderr)
            continue
        s = BeautifulSoup(html, 'html.parser')
        n0 = len(out)
        # 行の区切り（<tr>）が抜けている年がある（令和5年分の最後の行）。
        # そのため <tr> ではなく「判決PDFへのリンクを持つセル」を行の始まりとして数える。
        seen = set()
        for td0 in s.find_all('td'):
            a = td0.find('a', href=re.compile(r'\.pdf$', re.I))
            if not a or td0.find('td'):
                continue
            row = [td0]
            for sib in td0.find_next_siblings('td'):
                if sib.find('a', href=re.compile(r'\.pdf$', re.I)):
                    break
                row.append(sib)
            if len(row) < 5:
                print(f'  列が足りない行：{norm(td0.get_text())}（{url}）', file=sys.stderr)
                continue
            cells = [norm(td.get_text(' ')) for td in row]
            if cells[0] in seen:
                continue
            seen.add(cells[0])
            jiken = cells[2]
            out.append({
                'type': 'sosho_' + kind,
                'jun': cells[0],
                'court': cells[1],
                'title': jiken,
                'date': wareki_to_iso(cells[3]),
                'date_s': cells[3],
                'kekka': cells[4],
                'joso': cells[5] if len(cells) > 5 else '',
                'tags': [z for z in ZEIMOKU if z in jiken],
                'url': urljoin(url, a['href']),
                'shu': label,
            })
        # 表題の順号の範囲と件数が合うかを確かめる
        # （範囲が2つある年、「2024-1~2024-27」の形の年がある）
        rs = re.findall(r'(?:\d{4}-)?(\d+)\s*[~〜～]\s*(?:\d{4}-)?(\d+)', label)
        if rs:
            want = sum(int(b) - int(a) + 1 for a, b in rs)
            if want != len(out) - n0:
                print(f'  ※件数が表題と合いません：{label} 表題 {want} 件／取得 {len(out) - n0} 件', file=sys.stderr)
        print(f'  {label}：{len(out) - n0} 件')
    return out


def main():
    global CACHE
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-yoshi', action='store_true')
    ap.add_argument('--cache')
    args = ap.parse_args()
    CACHE = args.cache
    os.makedirs(OUT, exist_ok=True)

    saiketsu = collect_saiketsu()
    sosho = collect_sosho(NTA_KAZEI, 'kazei') + collect_sosho(NTA_CHOSHU, 'choshu')
    if not saiketsu or not sosho:
        raise SystemExit('件数が0件のため書き出しを止めました（相手のページの作りが変わった可能性）')

    seen_u, uniq = set(), []
    for x in saiketsu:
        if x['url'] and x['url'] in seen_u:
            continue
        seen_u.add(x['url'])
        uniq.append(x)
    saiketsu = uniq
    items = saiketsu + sosho
    items.sort(key=lambda x: x.get('date') or '', reverse=True)
    for i, x in enumerate(items):
        x['id'] = i

    def dump(name, obj):
        with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))

    dump('items.json', items)
    yoshi_n = 0
    if not args.no_yoshi:
        texts = collect_yoshi()
        # 裁決一覧と結び付ける（id → 本文）。鍵は裁決事例（全文）のURL。
        by_url = {}
        for x in saiketsu:
            u = urldefrag(x['url'])[0]
            if u in texts:
                by_url[str(x['id'])] = texts[u]
        miss = [x for x in saiketsu if str(x['id']) not in by_url]
        print(f'要旨と結び付いた裁決 {len(by_url)} 件／結び付かなかった裁決 {len(miss)} 件')
        for x in miss[:15]:
            print('   なし：', x['no'], x['url'], x['yoshi_url'])
        yoshi_n = len(by_url)
        dump('yoshi.json', by_url)
    jst = dt.timezone(dt.timedelta(hours=9))
    meta = {
        'fetched': dt.datetime.now(jst).strftime('%Y-%m-%d %H:%M'),
        'counts': {
            'saiketsu': len(saiketsu),
            'sosho_kazei': sum(1 for x in sosho if x['type'] == 'sosho_kazei'),
            'sosho_choshu': sum(1 for x in sosho if x['type'] == 'sosho_choshu'),
            'yoshi': yoshi_n,
        },
        'sources': [
            {'name': '国税不服審判所ホームページ 公表裁決事例', 'url': KFS_JP},
            {'name': '国税不服審判所ホームページ 公表裁決事例要旨', 'url': KFS_MP},
            {'name': '国税庁ホームページ 税務訴訟資料', 'url': 'https://www.nta.go.jp/about/organization/ntc/soshoshiryo/index.htm'},
        ],
    }
    dump('meta.json', meta)
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
