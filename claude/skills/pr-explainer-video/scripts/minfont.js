// 縮めた文字の検査：scenes/sNN.html を STEP 秒ごとに止め、見えている文字の実際の大きさ
// （font-size × 祖先の transform と寄りの倍率）が MIN px 未満のものを、続いて見えた区間ごとに報告する
// usage: node minfont.js <作業ディレクトリ> [シーン番号 ...] [--min 20] [--step 0.5] [--ignore セレクタ]   番号を省くと scenes/ のすべて
//   --min / --step が無ければ環境変数 MINFONT_MIN / MINFONT_STEP、それも無ければ 20 / 0.5
//   --ignore：数えない部品の CSS セレクタ（カンマ区切り）。既定の除外に足す
// puppeteer-core は作業ディレクトリの node_modules から読む。Chrome は環境変数 CHROME_PATH、無ければ macOS / Linux の標準の場所
// 数えない物：opacity が 0.5 未満、visibility:hidden、画面（1920x1080）の外に完全に出ている物、カメラで切り抜くスクリーンショット・クリップの中（.shot .cam）、
//   雛形の窓の帯（.shot .bar の URL、.tw .tbar の題。実物に合わせて 17〜18px にしてある飾り）
// 1 回の標本だけに出た区間には「一瞬」と付ける（pop の縮小から入る途中など）。止まって読ませる文字でなければ許容してよい
// 注意：別の物で覆っただけの文字も数える（隠すなら opacity 0 にする）
const path = require('path');
const fs = require('fs');
const argv = process.argv.slice(2);
const pos = [];
let minArg, stepArg;
const IGNORE = ['.shot .bar', '.tw .tbar'];
const USAGE = 'usage: node minfont.js <作業ディレクトリ> [シーン番号 ...] [--min 20] [--step 0.5] [--ignore セレクタ]';
const val = (i) => {  // オプションの値。無いか次のオプションなら使い方を出して止める
  if (i >= argv.length || argv[i].startsWith('--')) { console.error(`${argv[i - 1]} に値が要る\n${USAGE}`); process.exit(2); }
  return argv[i];
};
for (let i = 0; i < argv.length; i++) {
  if (argv[i] === '--min') minArg = val(++i);
  else if (argv[i] === '--step') stepArg = val(++i);
  else if (argv[i] === '--ignore') IGNORE.push(val(++i));
  else pos.push(argv[i]);
}
const [dirArg, ...idArgs] = pos;
if (!dirArg) { console.error(USAGE); process.exit(2); }
const MIN = Number(minArg ?? process.env.MINFONT_MIN ?? 20), STEP = Number(stepArg ?? process.env.MINFONT_STEP ?? 0.5);
if (!(MIN > 0) || !(STEP > 0)) { console.error('--min と --step は正の数にする'); process.exit(2); }
const dir = path.resolve(dirArg);
const puppeteer = require(require.resolve('puppeteer-core', { paths: [dir] }));
const chromePath = () => {
  const c = [process.env.CHROME_PATH, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
  const p = c.find((x) => x && fs.existsSync(x));
  if (!p) throw new Error('Chrome が見つからない。環境変数 CHROME_PATH に実行ファイルを指定する');
  return p;
};
const ids = idArgs.length ? idArgs.map(Number)
  : fs.readdirSync(path.join(dir, 'scenes')).map((f) => /^s(\d\d)\.html$/.exec(f)).filter(Boolean).map((m) => Number(m[1])).sort((a, b) => a - b);

// ページの中で実行する検査（時刻を合わせたあとに呼ぶ）
const inspect = (MIN, ignoreSel) => {
  const out = [];
  const ignored = (e) => !!ignoreSel && !!e.closest(ignoreSel);
  const op = (e) => { let o = 1; for (let x = e; x && x !== document.body; x = x.parentElement) o *= parseFloat(getComputedStyle(x).opacity); return o; };
  const label = (e) => (e.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 24);
  const hidden = (e) => getComputedStyle(e).visibility === 'hidden';  // visibility は子に継承される
  const offscreen = (r) => r.right <= 0 || r.left >= 1920 || r.bottom <= 0 || r.top >= 1080;
  // HTML の文字：自分の文字ノードを持つ要素。倍率は描画の幅 / レイアウトの幅
  document.querySelectorAll('.camx *').forEach((e) => {
    if (e.closest('.shot .cam') || e.closest('svg') || ignored(e)) return;
    if (![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) return;
    if (op(e) < 0.5 || hidden(e)) return;
    const r = e.getBoundingClientRect();
    if (!r.width || !e.offsetWidth || offscreen(r)) return;
    const fs = parseFloat(getComputedStyle(e).fontSize) * (r.width / e.offsetWidth);
    if (fs < MIN - 0.5) out.push(`${fs.toFixed(1)}px ${e.id || ''} ${label(e)}`);
  });
  // SVG の text：font-size × 画面への変換の倍率
  document.querySelectorAll('.camx svg text').forEach((e) => {
    if (op(e) < 0.5 || !e.textContent.trim() || hidden(e) || ignored(e)) return;
    const m = e.getScreenCTM(); if (!m) return;
    if (offscreen(e.getBoundingClientRect())) return;
    const s = Math.hypot(m.a, m.b);
    const fs = parseFloat(getComputedStyle(e).fontSize) * s;
    if (fs < MIN - 0.5) out.push(`${fs.toFixed(1)}px svg:${e.closest('svg').id || ''} ${label(e)}`);
  });
  return out;
};

(async () => {
  const browser = await puppeteer.launch({ executablePath: chromePath(), headless: true, args: ['--hide-scrollbars', '--allow-file-access-from-files'] });
  let total = 0, totalBlips = 0;
  console.log(`除いた部品: ${IGNORE.join(', ')}`);
  for (const id of ids) {
    const page = await browser.newPage();
    await page.setViewport({ width: 1920, height: 1080 });
    page.on('pageerror', (e) => console.error('PAGEERROR', id, e.message));
    await page.goto(`file://${dir}/scenes/s${String(id).padStart(2, '0')}.html`, { waitUntil: 'load' });
    await page.waitForFunction(() => window.__ready === true, { timeout: 30000 });
    await page.evaluate(() => document.fonts.ready);
    const dur = await page.evaluate(() => window.TL.dur);
    // 文字 → 続いて見えた区間の並び [最初の時刻, 最後の時刻, 最小の大きさ]。間が空いたら別の区間にする
    const seen = new Map();
    for (let ms = 0; ms <= dur * 1000; ms += STEP * 1000) {
      await page.evaluate((t) => window.__seek(t), ms);  // 時刻を合わせる（video の seeked と描画を待つ）
      const hits = await page.evaluate(inspect, MIN, IGNORE.join(','));
      const t = ms / 1000;
      hits.forEach((h) => {
        const [sz, ...rest] = h.split(' '); const key = rest.join(' '); const v = parseFloat(sz);
        const spans = seen.get(key) || []; const cur = spans[spans.length - 1];
        if (cur && t - cur[1] <= STEP * 1.5) { cur[1] = t; cur[2] = Math.min(cur[2], v); } else spans.push([t, t, v]);
        seen.set(key, spans);
      });
    }
    const rows = [...seen].flatMap(([k, spans]) => spans.map((s) => [k, s])).sort((a, b) => a[1][0] - b[1][0]);
    const blips = rows.filter(([, [t0, t1]]) => t0 === t1).length;
    total += rows.length; totalBlips += blips;
    console.log(`== s${String(id).padStart(2, '0')}（${rows.length} 件${blips ? `、うち一瞬 ${blips} 件` : ''}）`);
    rows.forEach(([k, [t0, t1, v]]) => console.log(`  ${t0.toFixed(1)}–${t1.toFixed(1)}s  ${v.toFixed(1)}px  ${k}${t0 === t1 ? '  （一瞬）' : ''}`));
    await page.close();
  }
  await browser.close();
  console.log(total ? `合計 ${total} 件（< ${MIN}px${totalBlips ? `、うち一瞬 ${totalBlips} 件` : ''}）` : `no small text (< ${MIN}px)`);
})().catch((e) => { console.error(e); process.exit(1); });
