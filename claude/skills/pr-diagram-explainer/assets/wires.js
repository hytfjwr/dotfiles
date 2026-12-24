// 要素どうしを id で線でつなぐ補助。<script type="application/json" id="wires"> に配列で書く。
// 位置に意味のある線（時間軸、分岐の曲線、囲みなど）は、これを使わず SVG を直接書いてよい。
//   {"from": "a", "to": "b"}      a の id から b の id へ
//   "from_side" / "to_side"       "top" | "right" | "bottom" | "left"（省略時は位置関係から選ぶ）
//   "at" / "to_at"                0〜1。辺の上の位置（既定 0.5）。同じ辺に複数の線が付くときにずらす
//   "route"                       "elbow"（既定、直角に折る）| "straight" | "curve"
//   "radius"                      elbow の角の丸み（既定 0）
//   "offset"                      同じ向きの辺どうしをつなぐとき、外側へ回る距離（既定 40）
//   "gap"                         要素の手前で止める距離（既定 4）。"from_gap" は出る側（既定 0）
//   "color" / "width"             線の色（CSS の色。既定は .fig の --wire、無ければ #333）と太さ（既定 2.5）
//   "dash"                        true か "8 6" のような並び
//   "head" / "tail"               "arrow"（head の既定）| "open" | "dot" | "bar" | "none"（tail の既定）
//   "label" / "label_at"          線の上に置く短い語と、その位置 0〜1（既定 0.5）。"label_bg" はラベルの地の色（既定は .fig の背景）
//   "cross"                       true で線の途中に × を置く（通れない）。"cross_at" は位置 0〜1
// 描き終わると window.figReady が解決する。自分の script で描くときも、
//   window.figReady = Promise.resolve(window.figReady).then(draw) の形でつなぐ（figtool.py はこれを待つ）。
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const errors = (window.figErrors = window.figErrors || []);
  const el = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (parent) parent.appendChild(e);
    return e;
  };

  function side(r, s, at) {
    const t = at == null ? 0.5 : at;
    if (s === "top") return { x: r.left + r.width * t, y: r.top, nx: 0, ny: -1 };
    if (s === "bottom") return { x: r.left + r.width * t, y: r.bottom, nx: 0, ny: 1 };
    if (s === "left") return { x: r.left, y: r.top + r.height * t, nx: -1, ny: 0 };
    return { x: r.right, y: r.top + r.height * t, nx: 1, ny: 0 };
  }

  // 横に重なる区間があれば上下の辺、無ければ左右の辺でつなぐ
  function autoSides(a, b) {
    if (Math.min(a.right, b.right) - Math.max(a.left, b.left) <= 0) return b.left >= a.right ? ["right", "left"] : ["left", "right"];
    return b.top >= a.bottom ? ["bottom", "top"] : ["top", "bottom"];
  }

  function points(p, q, offset) {
    const out = [[p.x, p.y]], h1 = p.nx !== 0, h2 = q.nx !== 0;
    if (h1 && h2) {
      const mx = p.nx === q.nx ? (p.nx > 0 ? Math.max(p.x, q.x) : Math.min(p.x, q.x)) + p.nx * offset : (p.x + q.x) / 2;
      out.push([mx, p.y], [mx, q.y]);
    } else if (!h1 && !h2) {
      const my = p.ny === q.ny ? (p.ny > 0 ? Math.max(p.y, q.y) : Math.min(p.y, q.y)) + p.ny * offset : (p.y + q.y) / 2;
      out.push([p.x, my], [q.x, my]);
    } else out.push(h1 ? [q.x, p.y] : [p.x, q.y]);
    out.push([q.x, q.y]);
    return out.filter((a, i) => !i || Math.hypot(a[0] - out[i - 1][0], a[1] - out[i - 1][1]) > 0.5);
  }

  function rounded(pts, radius) {
    let d = `M${pts[0]}`;
    for (let i = 1; i < pts.length - 1; i++) {
      const [a, b, c] = [pts[i - 1], pts[i], pts[i + 1]];
      const la = Math.hypot(b[0] - a[0], b[1] - a[1]), lc = Math.hypot(c[0] - b[0], c[1] - b[1]);
      const r = Math.min(radius, la / 2, lc / 2);
      const p1 = [b[0] + ((a[0] - b[0]) / la) * r, b[1] + ((a[1] - b[1]) / la) * r];
      const p2 = [b[0] + ((c[0] - b[0]) / lc) * r, b[1] + ((c[1] - b[1]) / lc) * r];
      d += r > 0 ? ` L${p1} Q${b} ${p2}` : ` L${b}`;
    }
    return d + ` L${pts[pts.length - 1]}`;
  }

  function pathFor(p, q, w) {
    if (w.route === "straight") return `M${p.x},${p.y} L${q.x},${q.y}`;
    if (w.route === "curve") {
      const k = Math.max(30, Math.hypot(q.x - p.x, q.y - p.y) / 2.5);
      return `M${p.x},${p.y} C${p.x + p.nx * k},${p.y + p.ny * k} ${q.x + q.nx * k},${q.y + q.ny * k} ${q.x},${q.y}`;
    }
    return rounded(points(p, q, w.offset == null ? 40 : w.offset), w.radius || 0);
  }

  // 矢じりは線の太さに合わせ、先端が端点に来る
  function tip(svg, kind, at, from, color, width) {
    if (!kind || kind === "none") return;
    const a = (Math.atan2(at.y - from.y, at.x - from.x) * 180) / Math.PI, s = 6 + width * 2.2;
    const g = el("g", { transform: `translate(${at.x},${at.y}) rotate(${a})` }, svg);
    if (kind === "arrow") el("path", { d: `M0,0 L${-s},${-s * 0.55} L${-s},${s * 0.55} Z`, fill: color }, g);
    if (kind === "open") el("path", { d: `M${-s},${-s * 0.6} L0,0 L${-s},${s * 0.6}`, fill: "none", stroke: color, "stroke-width": width, "stroke-linejoin": "round", "stroke-linecap": "round" }, g);
    if (kind === "dot") el("circle", { cx: 0, cy: 0, r: width * 1.8, fill: color }, g);
    if (kind === "bar") el("path", { d: `M0,${-s * 0.7} L0,${s * 0.7}`, stroke: color, "stroke-width": width * 1.4 }, g);
  }

  function draw() {
    const spec = document.getElementById("wires"), fig = document.querySelector(".fig");
    if (!spec || !fig) return;
    const base = fig.getBoundingClientRect(), css = getComputedStyle(fig);
    const ground = css.backgroundColor === "rgba(0, 0, 0, 0)" ? getComputedStyle(document.body).backgroundColor : css.backgroundColor;
    const svg = el("svg", { class: "wires", width: base.width, height: base.height }, fig);
    const rel = e => {
      const r = e.getBoundingClientRect();
      return { left: r.left - base.left, top: r.top - base.top, right: r.right - base.left, bottom: r.bottom - base.top, width: r.width, height: r.height };
    };
    for (const w of JSON.parse(spec.textContent)) {
      const a = document.getElementById(w.from), b = document.getElementById(w.to);
      if (!a || !b) { errors.push(`線の id が無い: ${w.from} -> ${w.to}`); continue; }
      const ra = rel(a), rb = rel(b), [sa, sb] = autoSides(ra, rb);
      const color = w.color || css.getPropertyValue("--wire").trim() || "#333", width = w.width || 2.5;
      const p = side(ra, w.from_side || sa, w.at), q = side(rb, w.to_side || sb, w.to_at);
      const gap = w.gap == null ? 4 : w.gap, gap0 = w.from_gap || 0;
      p.x += p.nx * gap0; p.y += p.ny * gap0; q.x += q.nx * gap; q.y += q.ny * gap;
      const head = w.head || "arrow";
      // 塗りの矢じりの中に線の端が見えないよう、線だけ手前で止める
      const back = head === "arrow" ? 4 + width : 0;
      const q2 = { ...q, x: q.x + q.nx * back, y: q.y + q.ny * back };
      const path = el("path", { d: pathFor(p, w.route === "straight" ? q : q2, w), fill: "none", stroke: color, "stroke-width": width, class: "wire" }, svg);
      if (w.dash) path.setAttribute("stroke-dasharray", w.dash === true ? "8 6" : w.dash);
      path.dataset.from = w.from; path.dataset.to = w.to;
      const len = path.getTotalLength(), pt = t => path.getPointAtLength(len * t);
      tip(svg, head, q, w.route === "straight" ? p : { x: q.x + q.nx, y: q.y + q.ny }, color, width);
      tip(svg, w.tail, p, w.route === "straight" ? q : { x: p.x + p.nx, y: p.y + p.ny }, color, width);
      if (w.cross) {
        const c = pt(w.cross_at == null ? 0.5 : w.cross_at), g = el("g", { class: "wire-mark" }, svg);
        el("circle", { cx: c.x, cy: c.y, r: 13, fill: ground }, g);
        el("path", { d: `M${c.x - 7},${c.y - 7} L${c.x + 7},${c.y + 7} M${c.x + 7},${c.y - 7} L${c.x - 7},${c.y + 7}`, stroke: color, "stroke-width": width + 1.5, "stroke-linecap": "round" }, g);
      }
      if (w.label) {
        const c = pt(w.label_at == null ? 0.5 : w.label_at), t = document.createElement("div");
        t.className = "wire-label";
        t.textContent = w.label;
        Object.assign(t.style, { left: c.x + "px", top: c.y + "px", color, background: w.label_bg || ground });
        fig.appendChild(t);
      }
    }
  }

  window.figReady = Promise.resolve(window.figReady).then(() => document.fonts && document.fonts.ready).then(draw);
})();
