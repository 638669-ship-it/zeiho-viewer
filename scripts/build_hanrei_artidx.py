"""判決文（docs/data/hanrei/fulltext/）から「どの判決にどの条文が書かれているか」の索引を作る。

出力：docs/data/hanrei/artidx.json
  {"keys": [判決のキー…], "idx": {"法人税法": {"34": [keysの番号…], "22の2": […]}, …}}

条文画面の「この条の裁決・判決を探す」が使う（判決文そのものを読み込まずに済ませるため）。

拾い方（判決文は NFKC・小文字・空白除去済み）：
  ・「法人税法34条」「法人税法(平成22年法律第6号による改正前のもの)第34条」… 法令名＋条番号
  ・「措置法」「通則法」などの略称
  ・その判決の中で定義された略称（「法人税法(以下「法」という。)」→ 以後の「法34条」）
  ・直前に出た法令を受ける「同法34条」、続けて並ぶ「、35条」「及び36条」
拾えないもの：法令名が離れた所にしか無い書き方、PDFの文字読み取りが誤っている箇所。
"""
import glob
import json
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), '..', 'docs', 'data', 'hanrei')

BASE = ['国税通則法', '国税徴収法', '所得税法', '法人税法', '相続税法', '消費税法', '租税特別措置法', '印紙税法', '地方税法']
CANON = {}
for b in BASE:
    for suf in ('', '施行令', '施行規則'):
        CANON[b + suf] = b + suf
for short, full in (('通則法', '国税通則法'), ('徴収法', '国税徴収法'), ('措置法', '租税特別措置法'), ('租特法', '租税特別措置法')):
    for suf in ('', '施行令', '施行規則'):
        CANON[short + suf] = full + suf
CANON['措置令'] = CANON['措置法令'] = '租税特別措置法施行令'
CANON['措置規則'] = '租税特別措置法施行規則'
# 名前の一部が重なる別の法令（拾わないために先に食べさせる）
ABSORB = ['地方法人税法', '地方法人特別税等に関する暫定措置法', '復興特別所得税', '災害被害者に対する租税の減免、徴収猶予等に関する法律']

KAN = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
NUM = r'(?:\d+|[一二三四五六七八九十百]+)'


def num(s):
    if s.isdigit():
        return int(s)
    total, cur = 0, 0
    for c in s:
        if c in KAN:
            cur = KAN[c]
        elif c == '十':
            total += (cur or 1) * 10
            cur = 0
        elif c == '百':
            total += (cur or 1) * 100
            cur = 0
    return total + cur


def jo_of(n, br):
    parts = [str(num(n))]
    for b in re.findall(r'の(' + NUM + ')', br or ''):
        v = num(b)
        if v < 2:      # 「34条の一部」などの誤読を避ける（枝番は2から）
            break
        parts.append(str(v))
    return 'の'.join(parts)


DEF_RE = re.compile(r'(' + '|'.join(sorted(map(re.escape, CANON), key=len, reverse=True)) + r')\((?:[^()「」]{0,80})以下[^「」()]{0,12}「([^」]{1,12})」とい')
BR = r'((?:の' + NUM + r')*)'


def scan(text):
    """1件の判決文から {(法令名, 条)} を返す。"""
    alias = dict(CANON)
    for m in DEF_RE.finditer(text):
        a = m.group(2)
        if a not in CANON and not a.endswith(('条', '項', '号')):
            alias[a] = CANON[m.group(1)]
    names = sorted(set(alias) | set(ABSORB), key=len, reverse=True)
    alt = []
    for n in names:
        e = re.escape(n)
        if len(n) <= 2:          # 「法」「令」など短い略称は、前が漢字のときは別の語の一部とみなす
            e = r'(?<![一-鿿])' + e
        alt.append(e)
    tok = re.compile(
        r'(?P<law>' + '|'.join(alt) + r')(?:\([^()]{0,120}\))?第?(?P<n>' + NUM + r')条' + BR.replace('(', '(?P<b>', 1)
        + r'|同(?P<same>法|令|規則)第?(?P<n2>' + NUM + r')条' + BR.replace('(', '(?P<b2>', 1)
        + r'|(?:、|,|及び|又は|並びに|ないし|から)第?(?P<n3>\d+)条' + BR.replace('(', '(?P<b3>', 1))
    out = set()
    cur, end = None, -10 ** 9
    for m in tok.finditer(text):
        if m.group('law'):
            law = alias.get(m.group('law'))
            cur, end = law, m.end()
            if law:
                out.add((law, jo_of(m.group('n'), m.group('b'))))
        elif m.group('same'):
            if cur and m.start() - end < 400:
                base = re.sub(r'(施行令|施行規則)$', '', cur)
                law = base + {'法': '', '令': '施行令', '規則': '施行規則'}[m.group('same')]
                out.add((law, jo_of(m.group('n2'), m.group('b2'))))
                end = m.end()
        else:
            if cur and m.start() - end < 30:
                out.add((cur, jo_of(m.group('n3'), m.group('b3'))))
                end = m.end()
    return out


def main():
    texts = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'fulltext', '*-*.json'))):
        texts.update(json.load(open(f, encoding='utf-8')))
    keys = sorted(texts)
    idx = {}
    pairs = 0
    for i, k in enumerate(keys):
        for law, jo in scan(texts[k]):
            idx.setdefault(law, {}).setdefault(jo, []).append(i)
            pairs += 1
    data = json.dumps({'keys': keys, 'idx': idx}, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    open(os.path.join(ROOT, 'artidx.json'), 'w', encoding='utf-8').write(data)
    none = sum(1 for k in keys if not scan(texts[k]))
    print(f'条文の索引：判決 {len(keys)} 件／法令 {len(idx)}／条文と判決の組 {pairs}／{len(data) / 1e6:.2f}MB／条文が1つも拾えない判決 {none} 件')


if __name__ == '__main__':
    main()
