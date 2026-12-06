"""判決文（国税庁 税務訴訟資料のPDF）から文字を抜き出して保存する。

入力：docs/data/hanrei/items.json（scripts/fetch_hanrei.py が作る判決の目次）
出力：docs/data/hanrei/fulltext/
  index.json        … ファイルの一覧（年・件数・大きさ）と、読めなかったPDFの一覧
  YYYY-N.json       … {キー: 判決文} 。キーは PDF の URL の "soshoshiryo/" より後ろ
                      （例 "kazei/2024/pdf/14075.pdf"）。1ファイル 20MB までに分ける。

判決文は NFKC に揃え、小文字にし、空白・改行をすべて取り除いて保存する
（PDFの改行で語が切れても探せるように。画面の検索も同じ揃え方で比べる）。

2回目以降は、まだ持っていない判決だけを取りに行く。相手サイトへの配慮として1件ごとに WAIT 秒待つ。
--minutes で打ち切り時間を決められる（途中までの分は保存され、次の実行で続きから取る）。
利用条件：国税庁ホームページは「公共データ利用規約（第1.0版）」に準拠（出典の記載が条件）。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.request

ROOT = os.path.join(os.path.dirname(__file__), '..', 'docs', 'data', 'hanrei')
OUT = os.path.join(ROOT, 'fulltext')
UA = 'zeiho-viewer (+https://638669-ship-it.github.io/zeiho-viewer/)'
WAIT = 1.5
MAX_BYTES = 20 * 1000 * 1000
SAVE_EVERY = 200


def key_of(url):
    return url.split('soshoshiryo/', 1)[1]


def clean(text):
    t = unicodedata.normalize('NFKC', text).lower()
    return re.sub(r'\s+', '', t)


def load_existing():
    have = {}
    if not os.path.isdir(OUT):
        return have, {}
    idx = {}
    p = os.path.join(OUT, 'index.json')
    if os.path.exists(p):
        idx = json.load(open(p, encoding='utf-8'))
    for f in os.listdir(OUT):
        if re.fullmatch(r'\d{4}-\d+\.json', f):
            have.update(json.load(open(os.path.join(OUT, f), encoding='utf-8')))
    return have, idx


def save(have, year_of, failed):
    os.makedirs(OUT, exist_ok=True)
    by_year = {}
    for k, v in have.items():
        by_year.setdefault(year_of.get(k, '0000'), {})[k] = v
    files = []
    keep = set()
    for y in sorted(by_year, reverse=True):
        part, size, n = {}, 0, 1
        chunks = []
        for k in sorted(by_year[y]):
            b = len(by_year[y][k].encode('utf-8')) + len(k) + 8
            if part and size + b > MAX_BYTES:
                chunks.append(part)
                part, size = {}, 0
            part[k] = by_year[y][k]
            size += b
        if part:
            chunks.append(part)
        for i, c in enumerate(chunks, 1):
            name = f'{y}-{i}.json'
            data = json.dumps(c, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
            p = os.path.join(OUT, name)
            if not os.path.exists(p) or open(p, encoding='utf-8').read() != data:
                open(p, 'w', encoding='utf-8').write(data)
            keep.add(name)
            files.append({'name': name, 'year': y, 'count': len(c), 'bytes': len(data.encode('utf-8'))})
    for f in os.listdir(OUT):
        if re.fullmatch(r'\d{4}-\d+\.json', f) and f not in keep:
            os.remove(os.path.join(OUT, f))
    idx = {
        'count': len(have),
        'bytes': sum(f['bytes'] for f in files),
        'files': files,
        'failed': sorted(failed.items()),
        'note': '判決文はNFKC・小文字・空白除去で保存。出典：国税庁ホームページ 税務訴訟資料',
    }
    json.dump(idx, open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return idx


def pdf_text(data):
    with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
        f.write(data)
        f.flush()
        r = subprocess.run(['pdftotext', '-enc', 'UTF-8', f.name, '-'], capture_output=True, timeout=120)
        return r.stdout.decode('utf-8', 'replace')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--minutes', type=float, default=0, help='この分数を過ぎたら打ち切る（0は打ち切らない）')
    ap.add_argument('--limit', type=int, default=0, help='取りに行く件数の上限（試験用）')
    args = ap.parse_args()
    t0 = time.time()

    items = [x for x in json.load(open(os.path.join(ROOT, 'items.json'), encoding='utf-8'))
             if x['type'].startswith('sosho_')]
    year_of = {key_of(x['url']): (x.get('date') or '0000')[:4] for x in items}
    have, idx = load_existing()
    # 目次から消えた判決の本文は持たない
    have = {k: v for k, v in have.items() if k in year_of}
    failed = {}
    todo = [x for x in items if key_of(x['url']) not in have]
    if args.limit:
        todo = todo[:args.limit]
    print(f'判決 {len(items)} 件／保存済み {len(have)} 件／今回取りに行く {len(todo)} 件')

    done = 0
    for x in todo:
        if args.minutes and time.time() - t0 > args.minutes * 60:
            print(f'打ち切り時間（{args.minutes}分）に達しました。残りは次の実行で取ります。')
            break
        k = key_of(x['url'])
        try:
            req = urllib.request.Request(x['url'], headers={'User-Agent': UA})
            data = urllib.request.urlopen(req, timeout=60).read()
            if not data.startswith(b'%PDF'):
                raise ValueError('PDFではありません')
            text = clean(pdf_text(data))
            if sum(1 for c in text if '぀' <= c <= '鿿') < 100:
                raise ValueError(f'文字が読めません（{len(text)}字）')
            have[k] = text
        except Exception as e:  # noqa: BLE001
            failed[k] = str(e)[:120]
            print(f'  読めませんでした：{k}：{e}', file=sys.stderr)
        done += 1
        if done % SAVE_EVERY == 0:
            save(have, year_of, failed)
            print(f'  {done}/{len(todo)} 件（{(time.time() - t0) / 60:.0f}分）')
        time.sleep(WAIT)

    idx = save(have, year_of, failed)
    rest = len(items) - idx['count'] - len(failed)
    print(f'判決文：保存 {idx["count"]} 件・{idx["bytes"] / 1e6:.1f}MB・{len(idx["files"])} ファイル'
          f'／読めず {len(failed)} 件／未取得 {max(rest, 0)} 件（{(time.time() - t0) / 60:.0f}分）')

    meta_p = os.path.join(ROOT, 'meta.json')
    meta = json.load(open(meta_p, encoding='utf-8'))
    meta.setdefault('counts', {})['fulltext'] = idx['count']
    json.dump(meta, open(meta_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
