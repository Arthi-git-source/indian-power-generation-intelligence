/* Dependency-free chart helpers. Each returns an HTML/SVG string. Colours are CSS variables so
   charts follow the dark/light theme without re-rendering. */
(function (G) {
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (v, d = 0) => (v == null || isNaN(v)) ? '–' : Number(v).toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d });
  const compact = v => {
    if (v == null || isNaN(v)) return '–';
    const a = Math.abs(v);
    if (a >= 1e5) return num(v / 1e5, 1) + 'L';
    if (a >= 1e3) return num(v / 1e3, a >= 1e4 ? 0 : 1) + 'k';
    return num(v, a < 10 && v % 1 ? 1 : 0);
  };

  // tooltip payload: title + rows [[label,value,colour?]]
  function tip(title, rows) {
    let h = '<b>' + esc(title) + '</b>';
    (rows || []).forEach(r => {
      h += '<div class="tr"><span>' + (r[2] ? '<i class="sw" style="background:' + r[2] + '"></i>' : '') + esc(r[0]) + '</span><strong>' + esc(r[1]) + '</strong></div>';
    });
    return esc(h);
  }
  const attrs = (t, click) => (t ? ' data-tip="' + t + '"' : '') + (click ? ' data-click="' + esc(click) + '"' : '');

  function niceTicks(max, n = 4) {
    if (!(max > 0)) return { max: 1, ticks: [0, 1] };
    const raw = max / n, mag = Math.pow(10, Math.floor(Math.log10(raw))), norm = raw / mag;
    const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
    const top = Math.ceil(max / step - 1e-9) * step, ticks = [];
    for (let v = 0; v <= top + step * 1e-6; v += step) ticks.push(+v.toFixed(6));
    return { max: top, ticks };
  }

  const empty = msg => '<div class="chart-empty">' + esc(msg || 'No data for the current filters') + '</div>';

  /* ---------- Vertical grouped bars (SVG) ---------- */
  function vgroup(o) {
    const { cats, series, w, h = 260, fmt = compact, click, active, valueLabels, barColors } = o;
    if (!cats.length || !series.length) return empty();
    const m = { l: 46, r: 8, t: 16, b: 38 }, W = Math.max(w, 260), iw = W - m.l - m.r, ih = h - m.t - m.b;
    let max = 0; series.forEach(s => s.values.forEach(v => { if (v > max) max = v; }));
    const { max: top, ticks } = niceTicks(o.max || max, 4);
    const gw = iw / cats.length, pad = Math.min(gw * 0.22, 26), inner = gw - pad * 2, bw = Math.min(inner / series.length - 3, 44);
    const totalW = bw * series.length + 3 * (series.length - 1);
    let s = `<svg viewBox="0 0 ${W} ${h}" width="100%" height="${h}" role="img">`;
    ticks.forEach(t => {
      const y = m.t + ih - (t / top) * ih;
      s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" stroke="var(--line)" stroke-dasharray="${t ? '3 4' : ''}"/>`;
      s += `<text x="${m.l - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="var(--text3)">${fmt(t)}</text>`;
    });
    cats.forEach((c, i) => {
      const gx = m.l + i * gw + (gw - totalW) / 2;
      const isDim = active && active.length && !active.includes(c);
      series.forEach((se, j) => {
        const v = se.values[i] || 0, bh = Math.max((v / top) * ih, v > 0 ? 2 : 0), x = gx + j * (bw + 3), y = m.t + ih - bh;
        const col = barColors ? barColors[i] : se.color;
        const t = tip(c, se.tip ? se.tip(i) : [[se.name, fmt(v), col]]);
        s += `<rect class="vbar${isDim ? ' dim' : ''}" x="${x}" y="${y}" width="${bw}" height="${bh}" rx="4" fill="${col}"${attrs(t, click ? click + '|' + c : '')} style="animation-delay:${i * 50 + j * 30}ms"/>`;
        if (valueLabels && bw > 22) s += `<text x="${x + bw / 2}" y="${y - 6}" text-anchor="middle" font-size="11" font-weight="650" fill="var(--text2)">${fmt(v)}</text>`;
      });
      const parts = String(c).split(' ');
      const lab = parts.length > 1 && gw < 110 ? [parts[0], parts.slice(1).join(' ')] : [c];
      lab.forEach((p, k) => { s += `<text x="${m.l + i * gw + gw / 2}" y="${h - m.b + 17 + k * 13}" text-anchor="middle" font-size="11.5" font-weight="${isDim ? 500 : 600}" fill="var(--text2)">${esc(p)}</text>`; });
    });
    return s + '</svg>';
  }

  /* ---------- Donut + legend ---------- */
  function arcPath(cx, cy, r, a0, a1) {
    const p = a => [cx + r * Math.cos(a), cy + r * Math.sin(a)];
    const [x0, y0] = p(a0), [x1, y1] = p(a1), large = a1 - a0 > Math.PI ? 1 : 0;
    return `M${x0.toFixed(2)} ${y0.toFixed(2)} A${r} ${r} 0 ${large} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
  }
  function donut(o) {
    const { data, w, click, active, center, unit = '', fmt = compact } = o;
    const rows = data.filter(d => d.value > 0);
    const total = rows.reduce((a, d) => a + d.value, 0);
    if (!total) return empty();
    const size = Math.max(150, Math.min(w > 520 ? 210 : 190, w - 10)), cx = size / 2, r = size / 2 - 15, sw = 24;
    let a = -Math.PI / 2, arcs = '';
    rows.forEach((d, i) => {
      const frac = d.value / total, sweep = Math.min(frac * Math.PI * 2, Math.PI * 2 - 0.001), gap = rows.length > 1 ? Math.min(0.035, sweep * 0.3) : 0;
      const t = tip(d.label, [['Share', num(frac * 100, 1) + '%', d.color], [o.valueLabel || 'Value', fmt(d.value) + unit]]);
      const dim = active && active.length && !active.includes(d.key || d.label);
      arcs += `<path class="arc${dim ? ' dim' : ''}" d="${arcPath(cx, cx, r, a + gap / 2, a + sweep - gap / 2)}" stroke="${d.color}" stroke-width="${sw}" stroke-linecap="butt"${attrs(t, click ? click + '|' + (d.key || d.label) : '')} style="animation-delay:${i * 70}ms"/>`;
      a += sweep;
    });
    const svg = `<svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" role="img">${arcs}
      <text x="${cx}" y="${cx - 2}" text-anchor="middle" font-size="${size > 170 ? 25 : 21}" font-weight="700" fill="var(--text)">${esc(center ? center.big : fmt(total))}</text>
      <text x="${cx}" y="${cx + 17}" text-anchor="middle" font-size="11" font-weight="600" fill="var(--text3)" letter-spacing=".06em">${esc((center ? center.small : 'TOTAL').toUpperCase())}</text></svg>`;
    const legend = '<div class="dl">' + rows.map(d => {
      const dim = active && active.length && !active.includes(d.key || d.label);
      return `<div class="dl-row${dim ? ' dim' : ''}"${click ? ` data-click="${esc(click + '|' + (d.key || d.label))}"` : ''}><i style="background:${d.color}"></i><span>${esc(d.label)}</span><b>${fmt(d.value)}${unit}</b><em>${num(d.value / total * 100, 1)}%</em></div>`;
    }).join('') + '</div>';
    return `<div class="donut-wrap">${svg}${legend}</div>`;
  }

  /* ---------- Horizontal bar list (HTML) ---------- */
  function hbars(o) {
    const { rows, click, active } = o;
    if (!rows.length) return empty();
    const max = o.max || Math.max(...rows.map(r => Math.max(r.value, r.marker || 0)), 1e-9);
    return '<div class="hb">' + rows.map((r, i) => {
      const pct = Math.max(0, r.value / max * 100), dim = active && active.length && !active.includes(r.key || r.label);
      return `<div class="hb-row${dim ? ' dim' : ''}"${attrs(r.tip || '', click ? click + '|' + (r.key || r.label) : '')}>
        <div class="hb-label"><span class="n">${esc(r.label)}</span>${r.sub ? `<small>${esc(r.sub)}</small>` : ''}</div>
        <div class="hb-track"><div class="hb-fill" style="width:${pct}%;background:${r.color || 'var(--accent)'};animation-delay:${i * 40}ms"></div>${r.marker != null ? `<i class="hb-mark" style="left:${Math.min(100, r.marker / max * 100)}%"></i>` : ''}</div>
        <div class="hb-val">${r.display}</div></div>`;
    }).join('') + '</div>';
  }

  /* ---------- 100% stacked rows (HTML) ---------- */
  function stack(o) {
    const { rows, click, active, fmt = compact, valueLabel = 'Value' } = o;
    if (!rows.length) return empty();
    return rows.map(r => {
      const total = r.parts.reduce((a, p) => a + p.value, 0) || 1, dim = active && active.length && !active.includes(r.key || r.label);
      return `<div class="stack-row${dim ? ' dim' : ''}"${click ? ` data-click="${esc(click + '|' + (r.key || r.label))}"` : ''}>
        <div class="stack-l">${esc(r.label)}</div>
        <div class="stack-bar">${r.parts.filter(p => p.value > 0).map((p, i) => `<i style="width:${p.value / total * 100}%;background:${p.color};animation-delay:${i * 60}ms"${attrs(tip(r.label + ' · ' + p.name, [['Share', num(p.value / total * 100, 1) + '%', p.color], [valueLabel, fmt(p.value)]]))}></i>`).join('')}</div>
        <div class="stack-t">${fmt(total)}</div></div>`;
    }).join('');
  }

  /* ---------- Scatter (SVG) ---------- */
  function scatter(o) {
    const { points, w, h = 300, xLabel, yLabel, xFmt = compact, yFmt = v => num(v) + '%', click } = o;
    if (!points.length) return empty();
    const m = { l: 50, r: 14, t: 12, b: 42 }, W = Math.max(w, 280), iw = W - m.l - m.r, ih = h - m.t - m.b;
    const X = niceTicks(Math.max(...points.map(p => p.x)), 5), Y = niceTicks(Math.max(...points.map(p => p.y), 100), 5);
    let s = `<svg viewBox="0 0 ${W} ${h}" width="100%" height="${h}" role="img">`;
    Y.ticks.forEach(t => {
      const y = m.t + ih - t / Y.max * ih;
      s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" stroke="var(--line)" stroke-dasharray="${t ? '3 4' : ''}"/><text x="${m.l - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="var(--text3)">${yFmt(t)}</text>`;
    });
    X.ticks.forEach(t => {
      const x = m.l + t / X.max * iw;
      s += `<text x="${x}" y="${h - m.b + 17}" text-anchor="middle" font-size="11" fill="var(--text3)">${xFmt(t)}</text>`;
    });
    if (Y.max >= 100) { const y = m.t + ih - 100 / Y.max * ih; s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" stroke="var(--good)" stroke-width="1.2" stroke-dasharray="6 5" opacity=".7"/><text x="${W - m.r - 4}" y="${y - 6}" text-anchor="end" font-size="10.5" font-weight="650" fill="var(--good)">100% of capacity</text>`; }
    s += `<text x="${m.l + iw / 2}" y="${h - 4}" text-anchor="middle" font-size="11.5" font-weight="600" fill="var(--text2)">${esc(xLabel)}</text>`;
    s += `<text transform="translate(13 ${m.t + ih / 2}) rotate(-90)" text-anchor="middle" font-size="11.5" font-weight="600" fill="var(--text2)">${esc(yLabel)}</text>`;
    points.forEach(p => {
      const cx = m.l + p.x / X.max * iw, cy = m.t + ih - Math.min(p.y, Y.max) / Y.max * ih;
      s += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${p.r || 4.5}" fill="${p.color}" fill-opacity=".72" stroke="var(--card)" stroke-width="1.2"${attrs(p.tip, click ? click + '|' + p.key : '')} class="pt"/>`;
    });
    return s + '</svg>';
  }

  /* ---------- Heat grid (HTML) ---------- */
  function heat(o) {
    const { rows, cols, vals, fmt = compact, click, active, color = 'var(--accent)', tipFn } = o;
    if (!rows.length || !cols.length) return empty();
    let max = 0; rows.forEach(r => cols.forEach(c => { const v = vals[r.key + '|' + c.key]; if (v > max) max = v; }));
    let h = `<div class="heat" style="grid-template-columns:104px repeat(${cols.length},minmax(0,1fr))"><div></div>` + cols.map(c => `<div class="heat-h">${esc(c.label)}</div>`).join('');
    rows.forEach(r => {
      const dim = active && active.length && !active.includes(r.key);
      h += `<div class="heat-r${dim ? ' dim' : ''}"${click ? ` data-click="${esc(click + '|' + r.key)}"` : ''}>${esc(r.label)}</div>`;
      cols.forEach(c => {
        const v = vals[r.key + '|' + c.key], pct = v && max ? Math.max(6, v / max * 78) : 0;
        const t = tip(r.label + ' · ' + c.label, tipFn ? tipFn(r.key, c.key, v) : [[o.valueLabel || 'Value', v == null ? '–' : fmt(v)]]);
        h += `<div class="heat-c" style="background:${v ? `color-mix(in srgb,${color} ${pct}%,var(--card2))` : 'var(--card2)'};color:${pct > 48 ? '#fff' : 'var(--text)'};${v ? '' : 'color:var(--text3);'}"${attrs(t)}>${v == null || v === 0 ? '–' : fmt(v)}</div>`;
      });
    });
    return h + '</div>';
  }

  G.CH = { esc, num, compact, tip, niceTicks, vgroup, donut, hbars, stack, scatter, heat, empty };
})(window);
