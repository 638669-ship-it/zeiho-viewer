/* 裁決・判決を探す（税務六法 Web）
 * データ：docs/data/hanrei/ （scripts/fetch_hanrei.py が月1回つくる）
 *   items.json … 裁決（公表裁決事例の目次）と判決（税務訴訟資料の目次）
 *   yoshi.json … 裁決の「要旨」本文（id → 本文）。要旨まで探すときだけ読み込む
 *   meta.json  … 取得日時・件数・出典
 */
'use strict';
const $ = (s) => document.querySelector(s);
const PAGE = 50;
let ITEMS = [], YOSHI = null, META = null, hits = [], shown = 0, words = [];

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// 全角・半角、カタカナの揺れを吸収して比べる
const nz = (s) => String(s ?? '').normalize('NFKC').toLowerCase();

async function getJSON(p) {
  const r = await fetch(p, { cache: 'no-cache' });
  if (!r.ok) throw new Error(`${p} を読めませんでした（${r.status}）`);
  return r.json();
}

function hl(text) {
  let h = esc(text);
  for (const w of words) {
    if (!w) continue;
    const re = new RegExp(esc(w).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi');
    h = h.replace(re, (m) => `<mark>${m}</mark>`);
  }
  return h;
}

function snippet(text, w) {
  const t = text.normalize('NFKC');
  const i = nz(t).indexOf(w);
  if (i < 0) return '';
  const s = Math.max(0, i - 60), e = Math.min(t.length, i + w.length + 90);
  return (s > 0 ? '…' : '') + t.slice(s, e) + (e < t.length ? '…' : '');
}

function hay(x) {
  if (!x._h) {
    x._h = nz([x.title, x.zeiho, x.bunrui, x.court, x.kekka, x.shu, (x.tags || []).join(' ')].join(' '));
  }
  return x._h;
}

async function search() {
  words = nz($('#q').value).split(/[\s　]+/).filter(Boolean);
  const types = new Set([$('#tS').checked && 'saiketsu', $('#tK').checked && 'sosho_kazei', $('#tC').checked && 'sosho_choshu'].filter(Boolean));
  const zeiho = $('#zeiho').value;
  const years = Number($('#period').value || 0);
  const since = years ? `${new Date().getFullYear() - years}-01-01` : '';
  const useYoshi = $('#useYoshi').checked && types.has('saiketsu') && words.length;
  if (useYoshi && !YOSHI) {
    $('#count').textContent = '要旨の本文を読み込んでいます…';
    try { YOSHI = await getJSON('data/hanrei/yoshi.json'); } catch (e) { YOSHI = {}; }
  }
  hits = ITEMS.filter((x) => {
    if (!types.has(x.type)) return false;
    if (zeiho && x.zeiho !== zeiho) return false;
    if (since && (!x.date || x.date < since)) return false;
    if (!words.length) return true;
    const h = hay(x);
    const y = useYoshi && x.type === 'saiketsu' ? nz(YOSHI[x.id] || '') : '';
    x._inYoshi = false;
    for (const w of words) {
      if (h.includes(w)) continue;
      if (y && y.includes(w)) { x._inYoshi = true; continue; }
      return false;
    }
    return true;
  });
  shown = 0;
  $('#list').innerHTML = '';
  const n = hits.length;
  $('#count').textContent = words.length || zeiho || since
    ? `${n.toLocaleString()} 件見つかりました（新しい順）`
    : `全 ${n.toLocaleString()} 件（新しい順）。キーワードを入れて絞り込んでください。`;
  more();
  const u = new URLSearchParams();
  if ($('#q').value.trim()) u.set('q', $('#q').value.trim());
  if (zeiho) u.set('z', zeiho);
  history.replaceState(null, '', u.toString() ? `?${u}` : location.pathname);
}

function card(x) {
  if (x.type === 'saiketsu') {
    const y = x._inYoshi && YOSHI && YOSHI[x.id];
    const sn = y ? words.map((w) => snippet(y, w)).find(Boolean) : '';
    return `<div class="hItem s">
      <div class="hMeta"><span class="hBadge">裁決</span><span>${esc(x.date_s)}</span>
        <span>${esc(x.zeiho)}${x.bunrui ? '／' + esc(x.bunrui) : ''}</span>
        ${x.kekka ? `<span class="hKekka">${esc(x.kekka)}</span>` : ''}<span>${esc(x.shu)}</span></div>
      <div class="hText">${hl(x.title)}</div>
      ${sn ? `<div class="hSnip"><b>要旨より</b>${hl(sn)}</div>` : ''}
      <div class="hLinks">
        ${x.url ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">裁決事例（全文）</a>` : ''}
        ${x.yoshi_url ? `<a href="${esc(x.yoshi_url)}" target="_blank" rel="noopener">裁決事例要旨</a>` : ''}
      </div></div>`;
  }
  const c = x.type === 'sosho_kazei' ? 'k' : 'c';
  return `<div class="hItem ${c}">
    <div class="hMeta"><span class="hBadge">判決・${c === 'k' ? '課税' : '徴収'}</span><span>${esc(x.date_s)}</span>
      <span>${esc(x.court)}</span><span class="hKekka">${esc(x.kekka)}</span>
      ${x.joso ? `<span>上訴：${esc(x.joso)}</span>` : ''}<span>順号 ${esc(x.jun)}</span></div>
    <div class="hText">${hl(x.title)}</div>
    <div class="hLinks"><a href="${esc(x.url)}" target="_blank" rel="noopener">判決文（PDF・国税庁）</a></div></div>`;
}

function more() {
  const part = hits.slice(shown, shown + PAGE);
  $('#list').insertAdjacentHTML('beforeend', part.map(card).join(''));
  shown += part.length;
  $('#more').hidden = shown >= hits.length;
  $('#more').textContent = `さらに表示（残り ${(hits.length - shown).toLocaleString()} 件）`;
}

(async function boot() {
  try {
    [ITEMS, META] = await Promise.all([getJSON('data/hanrei/items.json'), getJSON('data/hanrei/meta.json')]);
  } catch (e) {
    $('#lead').textContent = `データを読めませんでした：${e.message}`;
    return;
  }
  const c = META.counts;
  $('#lead').innerHTML = `国税不服審判所の公表裁決事例 <b>${c.saiketsu.toLocaleString()}件</b>（うち要旨の本文 ${c.yoshi.toLocaleString()}件）と、
    国税庁の税務訴訟資料 <b>${(c.sosho_kazei + c.sosho_choshu).toLocaleString()}件</b>（課税関係 ${c.sosho_kazei.toLocaleString()}・徴収関係 ${c.sosho_choshu.toLocaleString()}）を横断して探します。
    空白で区切ると「すべてを含む」で絞り込みます。データ取得：${esc(META.fetched)}`;
  const zs = [...new Set(ITEMS.filter((x) => x.type === 'saiketsu').map((x) => x.zeiho).filter(Boolean))];
  $('#zeiho').insertAdjacentHTML('beforeend', zs.map((z) => `<option>${esc(z)}</option>`).join(''));
  $('#note').innerHTML = `
    <b>ご注意</b><br>
    ・ここにあるのは公開されている一次情報の目次と要旨だけです。すべての裁決・判決を網羅してはいません。<br>
    ・判決は目次（事件名・裁判所・日付・結果）だけを探します。判決文の中身は、PDFを開いて確かめてください。<br>
    ・裁決は、その前提となった税制・税法が変わっている場合があります。個別の事案への当てはめは、原文と現行法令で確かめてください。<br>
    ・最高裁などの判決は、裁判所の<a href="https://www.courts.go.jp/hanrei/search1/index.html" target="_blank" rel="noopener">裁判例検索</a>でも探せます（当事者名などは記号に置き換えられています）。<br>
    ・出典：${META.sources.map((s) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a>`).join('／')}。
      目次と要旨を加工して表示しています。正確な内容は原文を確認してください。`;
  $('#footBuild').textContent = `取得 ${META.fetched}`;

  const p = new URLSearchParams(location.search);
  if (p.get('q')) $('#q').value = p.get('q');
  if (p.get('z')) $('#zeiho').value = p.get('z');
  $('#go').onclick = search;
  $('#q').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) search(); });
  ['#tS', '#tK', '#tC', '#zeiho', '#period', '#useYoshi'].forEach((s) => $(s).addEventListener('change', search));
  $('#more').onclick = more;
  search();
})();
