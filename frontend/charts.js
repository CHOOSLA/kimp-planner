// 작은 SVG 차트 두 가지 — 외부 라이브러리 없이 그린다
//   lineChart(el, points, opts)  시계열 선 (빈 값은 끊어서 그림) · 띠(볼린저) · 기준선(RSI 30/70)
//   barChart(el, values, opts)   하루 24시간 막대 (분석가 Tool 의 시간대별 결과)
const SVGNS = "http://www.w3.org/2000/svg";

function svgEl(tag, attrs = {}) {
  const n = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
}

function niceTime(iso, span) {
  const d = new Date(iso);
  const p = (x) => String(x).padStart(2, "0");
  return span > 36 * 3600e3 ? `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}시` : `${p(d.getHours())}:${p(d.getMinutes())}`;
}

function fmt(v, digits) {
  if (v == null) return "-";
  const a = Math.abs(v);
  const d = digits ?? (a >= 1000 ? 0 : a >= 10 ? 1 : a >= 1 ? 2 : 4);
  return Number(v).toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d });
}

/**
 * points: [{t, ...}]  opts: {lines:[{key, cls, label}], band:{upper, lower}, refs:[{y, label}], unit, fixed:[min,max], digits}
 */
function lineChart(el, points, opts) {
  el.replaceChildren();
  const W = Math.max(el.clientWidth || 480, 240), H = el.clientHeight || 160;
  const pad = { l: 8, r: 64, t: 10, b: 20 };
  const keys = opts.lines.map((l) => l.key).concat(opts.band ? [opts.band.upper, opts.band.lower] : []);
  const ys = points.flatMap((p) => keys.map((k) => p[k])).filter((v) => v != null);
  if (!points.length || !ys.length) {
    el.append(Object.assign(document.createElement("div"), { className: "chart-empty", textContent: opts.empty || "표시할 값이 없습니다." }));
    return;
  }
  let [lo, hi] = opts.fixed || [Math.min(...ys), Math.max(...ys)];
  if (hi === lo) { hi += 1; lo -= 1; }
  const m = (hi - lo) * 0.08;
  if (!opts.fixed) { lo -= m; hi += m; }
  const X = (i) => pad.l + (i / Math.max(points.length - 1, 1)) * (W - pad.l - pad.r);
  const Y = (v) => pad.t + (1 - (v - lo) / (hi - lo)) * (H - pad.t - pad.b);
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": opts.label || "차트" });

  for (const r of (opts.refs || []).filter((r) => r.y > lo && r.y < hi)) {   // 범위 밖 기준선은 그리지 않는다
    svg.append(svgEl("line", { x1: pad.l, x2: W - pad.r, y1: Y(r.y), y2: Y(r.y), class: "ref" }));
    const t = svgEl("text", { x: W - pad.r + 4, y: Y(r.y) + 4, class: "axis" }); t.textContent = r.label ?? r.y; svg.append(t);
  }
  if (opts.band) {                                   // 볼린저 띠: 위 → 아래를 이어 면으로 칠한다
    const seg = points.map((p, i) => [i, p[opts.band.upper], p[opts.band.lower]]).filter(([, u, l]) => u != null && l != null);
    if (seg.length > 1) {
      const d = seg.map(([i, u], k) => `${k ? "L" : "M"}${X(i)},${Y(u)}`).join("") +
        seg.slice().reverse().map(([i, , l]) => `L${X(i)},${Y(l)}`).join("") + "Z";
      svg.append(svgEl("path", { d, class: "band" }));
    }
  }
  for (const line of opts.lines) {                   // 빈 값에서 선을 끊는다 (지어내지 않는다)
    let d = "", pen = false;
    points.forEach((p, i) => {
      const v = p[line.key];
      if (v == null) { pen = false; return; }
      d += `${pen ? "L" : "M"}${X(i)},${Y(v)}`; pen = true;
    });
    svg.append(svgEl("path", { d, class: `line ${line.cls || ""}` }));
    const last = [...points].reverse().find((p) => p[line.key] != null);
    if (last) {
      const i = points.lastIndexOf(last);
      svg.append(svgEl("circle", { cx: X(i), cy: Y(last[line.key]), r: 3, class: `dot ${line.cls || ""}` }));
      const t = svgEl("text", { x: W - pad.r + 4, y: Y(last[line.key]) + 4, class: `axis strong ${line.cls || ""}` });
      t.textContent = fmt(last[line.key], opts.digits) + (opts.unit || "");
      svg.append(t);
    }
  }
  if (!opts.fixed) {
    for (const v of [hi - m, lo + m]) {
      const t = svgEl("text", { x: W - pad.r + 4, y: Y(v) + 4, class: "axis" }); t.textContent = fmt(v, opts.digits); svg.append(t);
    }
  }
  const span = new Date(points.at(-1).t) - new Date(points[0].t);
  [0, Math.floor(points.length / 2), points.length - 1].forEach((i, k) => {
    const t = svgEl("text", { x: X(i), y: H - 4, class: "axis", "text-anchor": ["start", "middle", "end"][k] });
    t.textContent = niceTime(points[i].t, span); svg.append(t);
  });
  el.append(svg);
}

/** values: 24칸 (null 가능). opts: {highlight: Set(시), unit, digits, label} */
function barChart(el, values, opts = {}) {
  el.replaceChildren();
  const W = Math.max(el.clientWidth || 420, 240), H = 96, pad = { l: 4, r: 4, t: 14, b: 16 };
  const vs = values.filter((v) => v != null);
  if (!vs.length) return;
  // relative: 값이 모두 비슷할 때(김프 2.0~2.6%) 0 대신 최솟값 근처를 바닥으로 잡아 차이가 보이게 한다
  const spread = Math.max(...vs) - Math.min(...vs);
  const lo = opts.relative ? Math.min(...vs) - spread * 0.25 : Math.min(0, ...vs), hi = Math.max(...vs) || 1;
  const bw = (W - pad.l - pad.r) / values.length;
  const Y = (v) => pad.t + (1 - (v - lo) / (hi - lo || 1)) * (H - pad.t - pad.b);
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": opts.label || "시간대별 막대" });
  values.forEach((v, h) => {
    if (v == null) return;
    const y0 = Y(Math.max(0, lo)), y = Y(v);
    const r = svgEl("rect", { x: pad.l + h * bw + 1, width: Math.max(bw - 2, 1), y: Math.min(y, y0), height: Math.max(Math.abs(y0 - y), 1),
      class: `bar${opts.highlight?.has(h) ? " hi" : ""}` });
    const title = svgEl("title"); title.textContent = `${h}시: ${fmt(v, opts.digits ?? 2)}${opts.unit || ""}`; r.append(title);
    svg.append(r);
    if (h % 3 === 0) {
      const t = svgEl("text", { x: pad.l + h * bw + bw / 2, y: H - 3, class: "axis", "text-anchor": "middle" }); t.textContent = h; svg.append(t);
    }
  });
  el.append(svg);
}
