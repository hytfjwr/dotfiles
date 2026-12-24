#!/usr/bin/env python3
"""PR 解説図（HTML）の雛形、検査、PNG 化。

  figtool.py new    <dir>/<name>.html     空の雛形を作り、canvas.css と wires.js を同じ所に置く
  figtool.py check  fig.html [...]        headless Chrome で、読めるか、重なりが無いかを検査する
  figtool.py render fig.html [...]        検査したうえで、次の 3 枚を書く
      fig.png         添付用（2 倍）
      fig.gh.png      GitHub の表示幅で見た姿
      fig.glance.png  見出し（h1）を隠して小さく縮めた姿。パッと見で分かるかを試す

検査するのは、読めるかどうかと載せた量だけで、見た目の好みは判定しない。問題ごとに 1 行を出し、
ERROR が 1 件でもあれば終了コード 1 を返す（render は ERROR があっても PNG を書く）。
意図した重なりなどは、その要素に data-allow="overlap" のように理由の種類を書くと外れる
（種類は ERROR や WARN の次の語。空白区切りで複数可）。外した件数は ALLOW として表示する。
複数の図は並列で処理する。Chrome の場所は環境変数 CHROME で上書きできる。標準ライブラリのみで動く。
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
GITHUB_WIDTH = 880  # PR 本文の画像の表示幅（デスクトップ）
GLANCE_WIDTH = 420  # パッと見の代わり。15px の文字が 6px ほどになり、大きな語と形だけが残る
FIG_WIDTH = 1000  # .fig の幅。canvas.css と揃える
WORKERS = 4  # 同時に動かす Chrome の数
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
]


def find_chrome() -> str:
    env = os.environ.get("CHROME")
    if env:
        return env
    for c in CHROME_CANDIDATES:
        if os.path.isabs(c) and os.path.exists(c):
            return c
        if not os.path.isabs(c) and shutil.which(c):
            return shutil.which(c)  # type: ignore[return-value]
    sys.exit("Chrome が見つからない。環境変数 CHROME にパスを指定する")


def run_chrome(args: list[str], done, timeout: float = 60) -> str:
    """Chrome は出力を書いた後も終了しないことがあるので、done() が真になったら殺す。stdout を返す。"""
    profile = tempfile.mkdtemp(prefix="figtool-chrome-")
    cmd = [
        find_chrome(),
        "--headless=new",
        f"--user-data-dir={profile}",
        "--disable-gpu",
        "--hide-scrollbars",
        "--allow-file-access-from-files",
        "--virtual-time-budget=5000",
        *args,
    ]
    out_path = Path(profile) / "stdout.txt"
    with open(out_path, "wb") as out:
        p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.DEVNULL)
        start = time.time()
        while time.time() - start < timeout:
            if done(out_path) or p.poll() is not None:
                break
            time.sleep(0.1)
        if p.poll() is None:
            p.kill()
            p.wait()
    text = out_path.read_text(errors="replace")
    shutil.rmtree(profile, ignore_errors=True)
    return text


CHECK_JS = r"""
<style>.fig, .fig * { pointer-events: all !important; }</style>
<script>
const figFail = e => { const p = document.createElement('pre'); p.id = 'figtool-result'; p.textContent = JSON.stringify({issues: [['ERROR', 'script', `図か検査の script が止まった: ${e && e.message || e}`]]}); document.body.appendChild(p); };
Promise.resolve(window.figReady).then(() => document.fonts.ready).then(() => setTimeout(function () { try {
  const out = [], result = document.createElement('pre');
  result.id = 'figtool-result';
  let allowed = 0;
  // el に data-allow="<kind>" があれば数えるだけにする
  const add = (lvl, kind, msg, ...els) => {
    for (const el of els) for (let e = el; e && e.getAttribute; e = e.parentElement)
      if ((e.getAttribute('data-allow') || '').split(/\s+/).includes(kind)) { allowed++; return; }
    out.push([lvl, kind, msg]);
  };
  const finish = extra => { result.textContent = JSON.stringify({issues: out, allowed, ...extra}); document.body.appendChild(result); };
  const fig = document.querySelector('.fig');
  if (!fig) { add('ERROR', 'structure', '.fig が無い（figtool.py new の雛形から作る）'); return finish({}); }
  const F = fig.getBoundingClientRect();
  for (const e of (window.figErrors || [])) add('ERROR', 'wires', e);

  const label = s => '「' + s.replace(/\s+/g, ' ').trim().slice(0, 28) + '」';
  const wlen = s => [...s.replace(/\s/g, '')].reduce((a, c) => a + (c.charCodeAt(0) < 128 ? 0.5 : 1), 0);
  const isSvg = e => e instanceof SVGElement;
  const ctmScale = e => { const m = isSvg(e) && e.getScreenCTM && e.getScreenCTM(); return m ? Math.sqrt(Math.abs(m.a * m.d - m.b * m.c)) : 1; };

  // 色。oklch なども含め、canvas に塗って RGBA にする
  const cv = document.createElement('canvas').getContext('2d', {willReadFrequently: true}), cache = {};
  const rgba = c => cache[c] || (cv.clearRect(0, 0, 1, 1), cv.fillStyle = 'rgba(0,0,0,0)', cv.fillStyle = c, cv.fillRect(0, 0, 1, 1),
    cache[c] = (d => [d[0], d[1], d[2], d[3] / 255])(cv.getImageData(0, 0, 1, 1).data));
  const over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const lum = c => { const [r, g, b] = c.map(v => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const opacity = e => { let o = 1; for (; e && e.nodeType === 1; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity); return o; };
  const SHAPES = 'path,line,polyline,polygon,circle,ellipse,rect';
  // 要素が (x, y) に塗る色。塗らなければ null、画像やグラデーションで分からなければ 'unknown'
  const paint = e => {
    const cs = getComputedStyle(e);
    if (isSvg(e)) {
      if (!e.matches(SHAPES) || cs.fill === 'none') return null;
      if (/url\(/.test(cs.fill)) return 'unknown';
      const c = rgba(cs.fill).slice(); c[3] *= parseFloat(cs.fillOpacity) * opacity(e); return c[3] > 0.01 ? c : null;
    }
    if (/^(IMG|CANVAS|VIDEO)$/.test(e.tagName) || cs.backgroundImage !== 'none') return 'unknown';
    const c = rgba(cs.backgroundColor).slice(); c[3] *= opacity(e); return c[3] > 0.01 ? c : null;
  };
  // 塗りの無い svg の図形は、線の上でなければ塗らない要素として読み飛ばす
  const ground = (x, y, el) => {
    const stack = document.elementsFromPoint(x, y), layers = [];
    for (const e of stack.slice(Math.max(0, stack.indexOf(el)))) {
      const c = paint(e);
      if (c === 'unknown') return null;
      if (c) { layers.push(c); if (c[3] > 0.99) break; }
    }
    return layers.reverse().reduce((b, c) => over(c, b), [255, 255, 255, 1]);
  };

  // 文字の断片
  const items = [], walker = document.createTreeWalker(fig, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const n = walker.currentNode, text = n.nodeValue.trim(), el = n.parentElement;
    if (!text || el.closest('script, style, title, desc')) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || opacity(el) < 0.02) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    const rects = [...r.getClientRects()].filter(x => x.width > 0.5 && x.height > 0.5);
    if (!rects.length) continue;
    // 行の高さではなく字面に近い範囲で重なりを見る
    const fs = parseFloat(cs.fontSize) * ctmScale(el);
    const ink = rects.map(q => { const cut = Math.max(0, (q.height - fs) / 2); return {left: q.left, right: q.right, top: q.top + cut, bottom: q.bottom - cut}; });
    items.push({el, text, rects: ink, fs, bold: parseInt(cs.fontWeight) >= 600, color: isSvg(el) ? cs.fill : cs.color});
  }

  // 1. 大きさとコントラスト
  const small = {};
  for (const it of items) if (it.fs < 14.95) (small[it.fs.toFixed(1)] = small[it.fs.toFixed(1)] || []).push(it);
  for (const [fs, a] of Object.entries(small)) for (const it of a.slice(0, 3))
    add('ERROR', 'small', `${fs}px は GitHub の表示幅で ${(fs * 0.88).toFixed(1)}px になる（15px 以上にする、同じ大きさ ${a.length} 件）: ${label(it.text)}`, it.el);
  for (const it of items) {
    const r = it.rects[0], ratios = [];
    for (const t of [0.1, 0.5, 0.9]) {
      const g = ground(r.left + (r.right - r.left) * t, (r.top + r.bottom) / 2, it.el); if (!g) continue;
      const c = rgba(it.color).slice(); c[3] *= opacity(it.el);
      ratios.push(contrast(over(c, g), g));
    }
    if (!ratios.length) continue;
    const k = Math.min(...ratios), big = it.fs >= 24 || (it.fs >= 19 && it.bold);
    if (k < (big ? 2.5 : 3)) add('ERROR', 'contrast', `地との差が小さく読めない（${k.toFixed(1)}:1）: ${label(it.text)}`, it.el);
    else if (k < (big ? 3 : 4.5)) add('WARN', 'contrast', `地との差が小さい（${k.toFixed(1)}:1、目安 ${big ? 3 : 4.5}）: ${label(it.text)}`, it.el);
  }

  // 2. はみ出し、重なり
  const hit = (a, b, pad) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > pad && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > pad;
  const outside = (r, b, pad) => r.left < b.left - pad || r.right > b.right + pad || r.top < b.top - pad || r.bottom > b.bottom + pad;
  for (const it of items) if (it.rects.some(r => outside(r, F, 0.5))) add('ERROR', 'canvas', `文字が図の外に出て切れる: ${label(it.text)}`, it.el);
  for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++)
    if (items[i].rects.some(a => items[j].rects.some(b => hit(a, b, 2))))
      add('ERROR', 'overlap', `文字が重なる: ${label(items[i].text)}と${label(items[j].text)}`, items[i].el, items[j].el);
  const boxed = e => { const cs = getComputedStyle(e); return rgba(cs.backgroundColor)[3] > 0.05 || ['Top', 'Right', 'Bottom', 'Left'].every(s => parseFloat(cs['border' + s + 'Width']) > 0 && cs['border' + s + 'Style'] !== 'none'); };
  for (const it of items) {
    if (isSvg(it.el)) continue;
    let box = it.el;
    while (box && box !== fig && !(getComputedStyle(box).display !== 'inline' && boxed(box))) box = box.parentElement;
    if (box && box !== fig && it.rects.some(r => outside(r, box.getBoundingClientRect(), 1))) add('ERROR', 'overflow', `文字が囲みからはみ出す: ${label(it.text)}`, it.el);
  }

  // 3. 線が文字を横切る（wires.js の線も、直接書いた SVG の線も）
  for (const p of fig.querySelectorAll(SHAPES)) {
    const cs = getComputedStyle(p);
    if (cs.stroke === 'none' || parseFloat(cs.strokeWidth) === 0 || cs.visibility === 'hidden' || p.closest('defs, marker, clipPath, mask, pattern') || !p.getTotalLength) continue;
    const m = p.getScreenCTM(), len = p.getTotalLength(); if (!m || !len) continue;
    if (rgba(cs.stroke)[3] * parseFloat(cs.strokeOpacity) * opacity(p) < 0.25) continue;
    const step = Math.max(2, len / 1500) , found = new Set();
    for (let d = 0; d <= len; d += step) {
      const q = p.getPointAtLength(d).matrixTransform(m);
      for (const it of items) {
        if (found.has(it) || !it.rects.some(r => q.x > r.left + 1 && q.x < r.right - 1 && q.y > r.top + 1 && q.y < r.bottom - 1)) continue;
        // 線より手前に不透明な地があれば、文字は線に触れて見えない
        const stack = document.elementsFromPoint(q.x, q.y), at = stack.indexOf(p);
        if (stack.slice(0, at < 0 ? 0 : at).some(e => { const c = paint(e); return c === 'unknown' || (c && c[3] > 0.95); })) continue;
        found.add(it);
        add('ERROR', 'line', `線が文字を横切る${p.dataset.from ? `（${p.dataset.from} → ${p.dataset.to}）` : ''}: ${label(it.text)}`, it.el, p);
      }
    }
    // wires.js の線が、つなぐ相手ではない要素を通り抜ける（id のある要素だけを見る）
    if (p.dataset.from) {
      const from = document.getElementById(p.dataset.from), to = document.getElementById(p.dataset.to), seen = new Set();
      for (let d = 0; d <= len; d += 3) {
        const q = p.getPointAtLength(d).matrixTransform(m);
        for (const n of fig.querySelectorAll('[id]')) {
          if (seen.has(n) || isSvg(n) || !boxed(n) || [from, to].some(t => t && (t === n || t.contains(n) || n.contains(t)))) continue;
          const r = n.getBoundingClientRect();
          if (q.x > r.left + 2 && q.x < r.right - 2 && q.y > r.top + 2 && q.y < r.bottom - 2) { seen.add(n); add('ERROR', 'line', `線が関係の無い要素を通る（${p.dataset.from} → ${p.dataset.to}）: ${label(n.textContent) || '#' + n.id}`, n, p); }
        }
      }
    }
  }

  // 4. 識別子の折り返し
  for (const it of items) {
    if (!/^[\w.\/:-]{6,}$/.test(it.text)) continue;
    if (new Set(it.rects.map(r => Math.round(r.top))).size > 1) add('ERROR', 'wrap', `識別子が途中で折り返す: ${label(it.text)}`, it.el);
  }

  // 5. 文字の量
  const total = items.reduce((a, it) => a + wlen(it.text), 0);
  if (total > 300) add('ERROR', 'density', `文字量 ${total.toFixed(0)} 字（上限 300、目安 150〜220。半角は 0.5 字）。小さくせず、載せる事実を減らして PR 本文へ移す`);
  else if (total > 230) add('WARN', 'density', `文字量 ${total.toFixed(0)} 字（目安 150〜220。半角は 0.5 字）。消せる語が残っていないか`);
  for (const it of items) {
    if (wlen(it.text) > 40) add('WARN', 'long', `1 か所に ${wlen(it.text).toFixed(0)} 字の文。形で見せるか本文へ移す: ${label(it.text)}`, it.el);
    if (/・/.test(it.text)) add('WARN', 'nakaguro', `日本語の並列に中黒を使わない（読点か " / "）: ${label(it.text)}`, it.el);
  }
  if (F.height > 720) add('WARN', 'tall', `高さ ${Math.round(F.height)}px。本文と一緒に見渡せない（目安 600px まで）。載せる物を減らすか、図を分ける`);

  // 6. 外部の資源
  for (const el of document.querySelectorAll('img[src^="http"], link[href^="http"], script[src^="http"]'))
    add('ERROR', 'external', `外部の資源を読まない: ${el.getAttribute('src') || el.getAttribute('href')}`);
  for (const s of document.querySelectorAll('style')) if (/(@import|url\()\s*["']?https?:/.test(s.textContent)) add('ERROR', 'external', 'CSS から外部の資源を読まない');

  // 目に入る語のまとまりの数。同じ行の中の断片（強調の span など）は 1 つに数える
  const blocks = new Set(items.map(it => { let e = it.el; while (e.parentElement && e !== fig && /^inline/.test(getComputedStyle(e).display) && !isSvg(e)) e = e.parentElement; return isSvg(e) ? (e.closest('text') || e) : e; }));
  if (blocks.size > 26) add('WARN', 'pieces', `語のまとまりが ${blocks.size} 個（目安 25 個まで）。読み手は 1 つずつ目で拾う`);
  finish({height: Math.ceil(F.height), chars: Math.round(total), blocks: blocks.size});
} catch (e) { figFail(e); } }, 50)).catch(figFail);
</script>
"""


def inspect(page: Path) -> dict:
    """検査用の写しを同じディレクトリに作って Chrome で開き、結果の JSON を返す。"""
    src = page.read_text()
    probe = page.with_name(f".figtool-{page.stem}.html")
    head, sep, tail = src.rpartition("</body>")
    probe.write_text(head + CHECK_JS + sep + tail if sep else src + CHECK_JS)
    try:
        # elementsFromPoint は表示範囲の中しか見ないので、縦を十分に取る
        dom = run_chrome([f"--window-size={FIG_WIDTH},4000", "--force-device-scale-factor=1", "--dump-dom", probe.as_uri()],
                         done=lambda p: "</html>" in p.read_text(errors="replace"))
    finally:
        probe.unlink(missing_ok=True)
    m = re.search(r'<pre id="figtool-result">(.*?)</pre>', dom, re.S)
    if not m:
        return {"issues": [["ERROR", "load", "Chrome から結果を取れなかった（HTML か script の誤り、canvas.css と wires.js の置き場所を確かめる）"]]}
    return json.loads(html.unescape(m.group(1)))


def report(page: Path, r: dict) -> tuple[str, int]:
    issues = sorted({f"{lvl} {kind}: {msg}" for lvl, kind, msg in r["issues"]})
    lines = [f"== {page}  (高さ {r.get('height', '?')}px、文字量 {r.get('chars', '?')} 字、語のまとまり {r.get('blocks', '?')} 個)", *("  " + i for i in issues)]
    if r.get("allowed"):
        lines.append(f"  ALLOW data-allow で外した指摘が {r['allowed']} 件")
    return "\n".join(lines), sum(i.startswith("ERROR") for i in issues)


def png_done(path: Path) -> bool:
    """末尾の IEND まで書かれたか。"""
    return path.exists() and path.stat().st_size > 100 and path.read_bytes()[-8:-4] == b"IEND"


def shoot(page: Path, out: Path, height: int, scale: float) -> None:
    out.unlink(missing_ok=True)
    run_chrome([f"--window-size={FIG_WIDTH},{height}", f"--force-device-scale-factor={scale}", f"--screenshot={out}", page.as_uri()],
               done=lambda _: png_done(out))


def shrink(src: Path, out: Path, width: int, page: Path, height: int) -> None:
    """レビュワーが見るのは添付した PNG を縮めたもの。sips があれば同じように縮め、無ければ Chrome で撮る。"""
    out.unlink(missing_ok=True)
    if src.exists() and shutil.which("sips"):
        subprocess.run(["sips", "--resampleWidth", str(width), str(src), "--out", str(out)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if not out.exists():
        shoot(page, out, height, width / FIG_WIDTH)


def process(page: Path, png: bool) -> tuple[str, int]:
    page = page.resolve()
    r = inspect(page)
    text, errors = report(page, r)
    if not png:
        return text, errors
    height = r.get("height") or 1200
    full, small, glance = (page.with_suffix(x) for x in (".png", ".gh.png", ".glance.png"))
    shoot(page, full, height, 2)
    shrink(full, small, GITHUB_WIDTH, page, height)
    # 見出しは主張そのものなので、隠さないと形が伝えているかを試せない
    bare, bare_png = page.with_name(f".figtool-{page.stem}-glance.html"), page.with_name(f".figtool-{page.stem}-glance.png")
    bare.write_text(page.read_text() + "<style>.fig h1 { visibility: hidden !important; }</style>")
    try:
        shoot(bare, bare_png, height, 2)
        shrink(bare_png, glance, GLANCE_WIDTH, bare, height)
    finally:
        bare.unlink(missing_ok=True)
        bare_png.unlink(missing_ok=True)
    for p in (full, small, glance):
        ok = p.exists()
        text += f"\n  {p}" if ok else f"\n  ERROR render: {p} を書けなかった"
        errors += not ok
    return text, errors


def cmd_new(dst: Path) -> int:
    if dst.exists():
        sys.exit(f"{dst} はすでにある（上書きしない）")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SKILL_DIR / "assets" / "template.html", dst)
    for name in ("canvas.css", "wires.js"):
        shutil.copy(SKILL_DIR / "assets" / name, dst.parent / name)
    print(dst)
    return 0


def main() -> int:
    if len(sys.argv) < 3 or sys.argv[1] not in ("new", "check", "render"):
        print(__doc__)
        return 2
    paths = [Path(a) for a in sys.argv[2:]]
    if sys.argv[1] == "new":
        return cmd_new(paths[0])
    for p in paths:
        if not p.exists():
            sys.exit(f"{p} が無い")
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(lambda p: process(p, sys.argv[1] == "render"), paths))
    for text, _ in results:
        print(text)
    errors = sum(n for _, n in results)
    print(f"\nERROR {errors} 件" if errors else "\nERROR 0 件。PNG を見て最終確認する")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
