/* Indian Power Intelligence — dashboard application */
(function () {
  const { esc, num, compact, tip, vgroup, donut, hbars, stack, scatter, heat, empty } = CH;
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];

  const REGIONS = ['Northern', 'Southern', 'Western', 'Eastern', 'North Eastern'];
  const RCOL = { 'Northern': 'var(--r-north)', 'Southern': 'var(--r-south)', 'Western': 'var(--r-west)', 'Eastern': 'var(--r-east)', 'North Eastern': 'var(--r-ne)' };
  const FUELS = ['Thermal', 'Gas (GT)', 'Hydro', 'Nuclear', 'Diesel (DG)', 'Unclassified'];
  const FCOL = { 'Thermal': 'var(--f-thermal)', 'Gas (GT)': 'var(--f-gas)', 'Hydro': 'var(--f-hydro)', 'Nuclear': 'var(--f-nuclear)', 'Diesel (DG)': 'var(--f-diesel)', 'Unclassified': 'var(--f-other)' };
  const SECTORS = ['Central Sector', 'State Sector', 'Private Sector'];
  const TCOL = { 'Planned': 'var(--accent)', 'Forced': 'var(--bad)', 'Reserve': 'var(--r-ne)', 'Fuel': 'var(--warn)' };
  const CAUSE_ORDER = ['Planned maintenance', 'Boiler & auxiliaries', 'Turbine', 'Electrical & generator', 'Reserve / low demand', 'Fuel supply', 'Other plant issues'];
  const CAUSE_TYPE = { 'Planned maintenance': 'Planned', 'Reserve / low demand': 'Reserve', 'Fuel supply': 'Fuel' };
  const causeType = c => CAUSE_TYPE[c] || 'Forced';
  const SCOL = { 'Running': 'var(--good)', 'Out of service': 'var(--bad)', 'Idle': 'var(--warn)' };
  const MUTED = '#64748B';

  const ICON = {
    overview: '<path d="M3 3h7v9H3z"/><path d="M14 3h7v5h-7z"/><path d="M14 12h7v9h-7z"/><path d="M3 16h7v5H3z"/>',
    regional: '<path d="M9 3 3 5.5v15L9 18l6 3 6-2.5v-15L15 6z"/><path d="M9 3v15"/><path d="M15 6v15"/>',
    outages: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    units: '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>',
    bolt: '<path d="M13 2 3 14h9l-1 8 10-12h-9z"/>',
    target: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    layers: '<path d="M4 20h16"/><path d="M6 20V9l6-5 6 5v11"/><path d="M10 20v-5h4v5"/>',
    pulse: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    flame: '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.4-.5-2-1-3-1.1-2.1-.2-4 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.2.4-2.3 1-3a2.5 2.5 0 0 0 2.5 2.5z"/>',
    clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    check: '<path d="M20 6 9 17l-5-5"/>',
    cpu: '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 1v4M15 1v4M9 19v4M15 19v4M1 9h4M1 15h4M19 9h4M19 15h4"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    reset: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
    down: '<path d="M12 3v12"/><path d="m7 11 5 5 5-5"/><path d="M5 21h14"/>',
    moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    trend: '<path d="m3 17 6-6 4 4 8-8"/><path d="M14 7h7v7"/>'
  };
  const ic = n => `<svg viewBox="0 0 24 24">${ICON[n]}</svg>`;

  const PAGES = {
    overview: { title: 'National Overview', sub: 'Generation performance, capacity availability and fuel mix across the monitored Indian power system.', icon: 'overview', label: 'Overview' },
    regional: { title: 'Regional Analysis', sub: 'Compare the five grid regions and drill down to states: generation, programme achievement and outages.', icon: 'regional', label: 'Regional' },
    outages: { title: 'Outage Analysis', sub: 'Capacity under outage, causes, duration and expected return to service.', icon: 'outages', label: 'Outages' },
    units: { title: 'Unit Analysis', sub: 'Thermal and nuclear unit-level performance: utilisation, status and underperformance.', icon: 'units', label: 'Units' }
  };

  const S = { data: null, page: 'overview', f: { region: [], fuel: [], sector: [], state: '' }, cause: null, unitStatus: 'All', outLevel: 'All', heatMetric: 'gen', tbl: {} };
  let slots = [], TB = {};

  /* ---------- helpers ---------- */
  const sum = (a, k) => a.reduce((t, r) => t + (+(typeof k === 'function' ? k(r) : r[k]) || 0), 0);
  const groupBy = (a, f) => { const m = new Map(); a.forEach(r => { const k = f(r); if (!m.has(k)) m.set(k, []); m.get(k).push(r); }); return m; };
  const pct = (a, b) => b > 0 ? a / b * 100 : null;
  const fdate = s => { if (!s) return '–'; const d = new Date(s.length <= 10 ? s + 'T00:00:00' : s.replace(' ', 'T')); return isNaN(d) ? s : d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }); };
  function agg(rows) {
    const cap = sum(rows, 'capacity_mw'), act = sum(rows, 'act'), prog = sum(rows, 'prog'), out = sum(rows, 'out_mw'), fa = sum(rows, 'fy_act'), fp = sum(rows, 'fy_prog');
    return { n: rows.length, cap, act, prog, out, fa, fp, ach: pct(act, prog), fyAch: pct(fa, fp), outPct: pct(out, cap), util: cap > 0 ? act / (cap * 0.024) * 100 : null, gap: act - prog };
  }
  const loc = r => r.state && r.state !== 'Not reported' ? r.state : r.region + ' region';
  const dur = d => d == null ? '–' : d >= 730 ? num(d / 365, 1) + ' yrs' : d < 1 ? '< 1 d' : num(d, 0) + (Math.round(d) === 1 ? ' day' : ' days');
  const cls = v => v == null ? 'flat' : v >= 99.5 ? 'up' : v >= 90 ? 'flat' : 'down';
  const delta = (v, d = 1) => v == null ? '' : `<span class="delta ${v > 0.05 ? 'up' : v < -0.05 ? 'down' : 'flat'}">${v > 0 ? '▲' : v < 0 ? '▼' : '•'} ${num(Math.abs(v), d)}%</span>`;
  const achColor = v => v == null ? MUTED : v >= 100 ? 'var(--good)' : v >= 90 ? 'var(--warn)' : 'var(--bad)';

  /* ---------- data preparation ---------- */
  function prepare(d) {
    const fix = (r, kind) => {
      r.util = r.capacity_mw > 0 ? r.act / (r.capacity_mw * 0.024) * 100 : null;
      r.ach = r.prog > 0 ? r.act / r.prog * 100 : null;
      r.out_pct = r.capacity_mw > 0 ? r.out_mw / r.capacity_mw * 100 : null;
      r.name = r.station + (r.unit != null ? ' · Unit ' + r.unit : '');
      if (kind === 'unit') r.status = (r.capacity_mw > 0 && r.out_mw >= r.capacity_mw * 0.999) ? 'Out of service' : (r.act > 0 ? 'Running' : 'Idle');
    };
    d.stations.forEach(r => fix(r)); d.outages.forEach(r => fix(r)); d.units.forEach((r, i) => { r.id = i; fix(r, 'unit'); });
    d.outages.forEach((r, i) => r.id = i);
    S.data = d;
  }

  /* ---------- filtering ---------- */
  function pass(r, skip) {
    const f = S.f;
    if (skip !== 'region' && f.region.length && !f.region.includes(r.region)) return false;
    if (skip !== 'fuel' && f.fuel.length && !f.fuel.includes(r.fuel)) return false;
    if (skip !== 'sector' && f.sector.length && !f.sector.includes(r.sector)) return false;
    if (skip !== 'state' && f.state && r.state !== f.state) return false;
    return true;
  }
  const RS = skip => S.data.stations.filter(r => pass(r, skip));
  const RU = skip => S.data.units.filter(r => pass(r, skip));
  const RO = skip => S.data.outages.filter(r => pass(r, skip));
  const anyFilter = () => S.f.region.length || S.f.fuel.length || S.f.sector.length || S.f.state;

  /* ---------- chart slots ---------- */
  function slot(id, fn, minH) { slots.push({ id, fn }); return `<div class="chart" id="ch-${id}"${minH ? ` style="min-height:${minH}px"` : ''}></div>`; }
  function drawSlots() { slots.forEach(s => { const el = $('#ch-' + s.id); if (el) el.innerHTML = s.fn(el.clientWidth || 400); }); }

  /* ---------- UI blocks ---------- */
  function kpi(o) {
    const dec = o.dec == null ? 0 : o.dec;
    return `<div class="kpi" style="--kc:${o.color || 'var(--accent)'}">
      <div class="kpi-top"><span class="kpi-l">${o.label}</span><span class="kpi-ic">${ic(o.icon)}</span></div>
      <div class="kpi-v"><span data-v="${o.value == null ? '' : o.value}" data-d="${dec}">${o.value == null ? '–' : num(o.value, dec)}</span><small>${o.unit || ''}</small></div>
      <div class="kpi-s">${o.sub || ''}</div>
      ${o.bar != null ? `<div class="kpi-bar"><i style="width:${Math.max(0, Math.min(100, o.bar))}%"></i></div>` : ''}</div>`;
  }
  const card = (cls, title, sub, body, right) => `<section class="card ${cls}"><div class="card-h"><div><h3>${title}</h3>${sub ? `<div class="sub">${sub}</div>` : ''}</div>${right || ''}</div>${body}</section>`;
  const seg = (key, opts, cur) => `<div class="seg">${opts.map(o => `<button class="${o[0] === cur ? 'on' : ''}" data-click="set|${key}:${o[0]}">${o[1]}</button>`).join('')}</div>`;
  const legend = items => `<div class="legend">${items.map(i => `<span><i style="background:${i[1]}"></i>${i[0]}</span>`).join('')}</div>`;
  const dot = c => `<span class="dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${c};margin-right:7px"></span>`;
  const mini = (v, color) => `<span class="mini"><i style="width:${Math.min(100, Math.max(0, v || 0))}%;background:${color}"></i></span>`;
  const emptyPage = (msg) => `<div class="card"><div class="empty"><h3>No records match the current filters</h3><div>${msg || 'Try removing a filter to widen the selection.'}</div><button class="btn primary" data-click="reset|1">${ic('reset')} Reset all filters</button></div></div>`;

  /* ---------- tables ---------- */
  function tableShell(id, spec, tools) {
    TB[id] = spec;
    if (!S.tbl[id]) S.tbl[id] = { sort: spec.sort, page: 0, q: '' };
    const st = S.tbl[id];
    return `<div class="tbl-h card-h"><div><h3>${spec.title}</h3><div class="sub" id="tsub-${id}"></div></div>
      <div class="tbl-tools">${tools || ''}<label class="search">${ic('search')}<input type="search" placeholder="Search…" value="${esc(st.q)}" data-search="${id}" aria-label="Search table"></label>
      <button class="btn" data-act="csv|${id}">${ic('down')} Export CSV</button></div></div><div id="tb-${id}"></div>`;
  }
  function tableRows(id) {
    const spec = TB[id], st = S.tbl[id];
    let rows = spec.rows();
    const q = st.q.trim().toLowerCase();
    if (q) rows = rows.filter(r => spec.search.some(k => String(r[k] == null ? '' : r[k]).toLowerCase().includes(q)));
    const col = spec.cols.find(c => c.k === st.sort.k) || spec.cols[0], dir = st.sort.dir === 'asc' ? 1 : -1;
    const val = r => col.val ? col.val(r) : r[col.k];
    rows = rows.slice().sort((a, b) => {
      const x = val(a), y = val(b);
      if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1;
      return (typeof x === 'string' ? x.localeCompare(y) : x - y) * dir;
    });
    return rows;
  }
  function drawTable(id) {
    const spec = TB[id], st = S.tbl[id], el = $('#tb-' + id); if (!el) return;
    const rows = tableRows(id), ps = spec.pageSize || 10, pages = Math.max(1, Math.ceil(rows.length / ps));
    st.page = Math.min(st.page, pages - 1);
    const view = rows.slice(st.page * ps, st.page * ps + ps);
    const th = spec.cols.map(c => `<th class="${c.r ? 'r ' : ''}${st.sort.k === c.k ? 'sorted' : ''}" data-sort="${id}|${c.k}">${c.label}<span class="ar">${st.sort.k === c.k ? (st.sort.dir === 'asc' ? '▲' : '▼') : ''}</span></th>`).join('');
    const body = view.length ? view.map(r => `<tr${spec.onRow ? ` class="click" data-row="${id}|${esc(spec.key(r))}"` : ''}${spec.hl && spec.hl(r) ? ' style="background:var(--accent-soft)"' : ''}>${spec.cols.map(c => `<td class="${c.r ? 'r ' : ''}${c.wrap ? 'wrap ' : ''}">${c.html(r)}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${spec.cols.length}"><div class="empty" style="padding:30px">No rows match.</div></td></tr>`;
    let pg = '';
    const mk = (p, l, dis, on) => `<button ${dis ? 'disabled' : ''} class="${on ? 'on' : ''}" data-pg="${id}|${p}">${l}</button>`;
    pg += mk(st.page - 1, '‹', st.page === 0);
    const win = []; for (let p = 0; p < pages; p++) if (p === 0 || p === pages - 1 || Math.abs(p - st.page) <= 1) win.push(p);
    let last = -1; win.forEach(p => { if (p - last > 1) pg += '<span style="color:var(--text3)">…</span>'; pg += mk(p, p + 1, false, p === st.page); last = p; });
    pg += mk(st.page + 1, '›', st.page >= pages - 1);
    el.innerHTML = `<div class="tbl-wrap"><table class="t"><thead><tr>${th}</tr></thead><tbody>${body}</tbody></table></div>
      <div class="tbl-foot"><span>Showing <b>${rows.length ? st.page * ps + 1 : 0}–${Math.min(rows.length, st.page * ps + ps)}</b> of <b>${num(rows.length)}</b> records</span><div class="pager">${pages > 1 ? pg : ''}</div></div>`;
    const sub = $('#tsub-' + id); if (sub && spec.sub) sub.textContent = spec.sub(rows);
  }
  function exportCSV(id) {
    const spec = TB[id], rows = tableRows(id);
    const q = v => { v = v == null ? '' : (typeof v === 'number' ? String(Math.round(v * 100) / 100) : String(v)); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
    const csv = [spec.cols.map(c => q(c.label)).join(',')].concat(rows.map(r => spec.cols.map(c => q(c.csv ? c.csv(r) : (c.val ? c.val(r) : r[c.k]))).join(','))).join('\r\n');
    const url = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a'); a.href = url; a.download = (spec.file || id) + '_' + S.data.meta.report_date + '.csv'; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1500);
    toast(`Exported ${num(rows.length)} rows to CSV`);
  }

  /* ---------- PAGE: Overview ---------- */
  function pageOverview() {
    const st = RS();
    if (!st.length) return emptyPage();
    const a = agg(st), unitsN = RU().length;
    const thermal = st.filter(r => r.coal_days != null);
    const low = thermal.filter(r => r.coal_days <= 7);
    let h = '<div class="kpis">';
    h += kpi({ label: 'Generation today', value: a.act, unit: 'MU', icon: 'bolt', color: 'var(--accent)', sub: `${delta(pct(a.gap, a.prog))} vs programme` });
    h += kpi({ label: 'Achievement', value: a.ach, dec: 1, unit: '%', icon: 'target', color: achColor(a.ach), bar: a.ach, sub: `FY-to-date ${num(a.fyAch, 1)}%` });
    h += kpi({ label: 'Capacity', value: a.cap / 1000, dec: 1, unit: 'GW', icon: 'layers', color: 'var(--accent2)', sub: `${num(st.length)} stations · ${num(unitsN)} units` });
    h += kpi({ label: 'Under outage', value: a.out / 1000, dec: 1, unit: 'GW', icon: 'outages', color: 'var(--bad)', bar: a.outPct, sub: `${num(a.outPct, 1)}% of capacity` });
    h += kpi({ label: 'Utilisation', value: a.util, dec: 1, unit: '%', icon: 'pulse', color: 'var(--r-ne)', bar: a.util, sub: 'of 24 h capacity' });
    h += kpi({ label: 'Low coal stock', value: low.length, unit: 'stations', icon: 'flame', color: 'var(--warn)', sub: thermal.length ? `≤ 7 days · of ${thermal.length} reporting` : 'No coal data in selection' });
    h += '</div><div class="grid">';

    // fuel mix
    h += card('s4', 'Generation by fuel', 'Today’s actual generation · click a slice to filter',
      slot('fuel', w => {
        const all = RS('fuel'), g = groupBy(all, r => r.fuel);
        return donut({ w, click: 'fuel', active: S.f.fuel, unit: ' MU', valueLabel: 'Generation', center: { big: num(sum(all, 'act'), 0), small: 'MU today' },
          data: FUELS.filter(f => g.has(f)).map(f => ({ label: f, key: f, value: sum(g.get(f), 'act'), color: FCOL[f] })) });
      }));

    // region programme vs actual
    h += card('s8', 'Programme vs actual by region', 'Daily generation in MU · click a region to filter',
      slot('reg', w => {
        const g = groupBy(RS('region'), r => r.region), cats = REGIONS.filter(r => g.has(r));
        return vgroup({ w, h: 290, cats, click: 'region', active: S.f.region, fmt: compact, valueLabels: true,
          series: [{ name: 'Programme', color: MUTED, values: cats.map(c => sum(g.get(c), 'prog')) }, { name: 'Actual', color: 'var(--accent)', values: cats.map(c => sum(g.get(c), 'act')) }] });
      }), legend([['Programme', MUTED], ['Actual', 'var(--accent)']]));

    // top stations
    const top = st.slice().sort((x, y) => y.act - x.act).slice(0, 10);
    h += card('s6', 'Top 10 stations by generation', 'Bar = actual MU · marker = day programme',
      slot('top', () => hbars({ rows: top.map(r => ({ label: r.name, sub: `${loc(r)}`, value: r.act, marker: r.prog, color: FCOL[r.fuel], display: `${num(r.act, 1)}<small>MU</small>`,
        tip: tip(r.name, [['Actual', num(r.act, 1) + ' MU', FCOL[r.fuel]], ['Programme', num(r.prog, 1) + ' MU'], ['Achievement', num(r.ach, 1) + '%'], ['Capacity', num(r.capacity_mw) + ' MW'], ['Utilisation', num(r.util, 1) + '%']]) })) })),
      legend(FUELS.filter(f => top.some(r => r.fuel === f)).map(f => [f, FCOL[f]])));

    // shortfalls
    const sh = st.filter(r => r.act - r.prog < 0).sort((x, y) => (x.act - x.prog) - (y.act - y.prog)).slice(0, 10);
    h += card('s6', 'Largest shortfalls vs programme', 'Stations furthest below their daily programme',
      slot('short', () => hbars({ rows: sh.map(r => ({ label: r.name, sub: `${loc(r)} · ${r.fuel}`, value: r.prog - r.act, color: 'var(--bad)', display: `−${num(r.prog - r.act, 1)}<small>MU</small>`,
        tip: tip(r.name, [['Shortfall', num(r.prog - r.act, 1) + ' MU'], ['Actual', num(r.act, 1) + ' MU'], ['Programme', num(r.prog, 1) + ' MU'], ['Capacity under outage', num(r.out_mw) + ' MW']]) })) })));

    // annual baseline
    const an = S.data.annual;
    h += card('s7', `National annual baseline · FY ${an[0].financial_year}`, 'Programme achievement by source — official CEA annual figures (not affected by filters)',
      slot('annual', () => hbars({ max: 112, rows: an.map(r => ({ label: r.category, sub: `${num(r.actual_mu / 1000, 1)} of ${num(r.program_mu / 1000, 1)} BU · growth ${r.growth_pct > 0 ? '+' : ''}${num(r.growth_pct, 1)}%`, value: r.achievement_pct, marker: 100, color: achColor(r.achievement_pct), display: `${num(r.achievement_pct, 1)}<small>%</small>`,
        tip: tip(r.category, [['Actual', num(r.actual_mu) + ' MU'], ['Programme', num(r.program_mu) + ' MU'], ['Share of generation', num(r.generation_share_pct, 1) + '%'], ['YoY growth', num(r.growth_pct, 2) + '%']]) })) })),
      '<span class="tag accent">Annual</span>') .replace('</section>', '<div class="note">BU = billion units (1 BU = 1,000 MU). Marker shows 100% of programme.</div></section>');

    // coal stock
    h += card('s5', 'Coal stock position', 'Thermal stations by days of coal stock',
      slot('coal', w => {
        if (!thermal.length) return empty('No coal stock data in the current selection');
        const b = [['0–3d', 0, 3, 'var(--bad)'], ['4–7d', 3, 7, 'var(--warn)'], ['8–15d', 7, 15, 'var(--accent)'], ['16–30d', 15, 30, 'var(--accent2)'], ['>30d', 30, 1e9, 'var(--good)']];
        const vals = b.map(x => thermal.filter(r => r.coal_days > x[1] - (x[1] === 0 ? 1 : 0) && r.coal_days <= x[2]).length);
        return vgroup({ w, h: 250, cats: b.map(x => x[0]), series: [{ name: 'Stations', values: vals, color: 'var(--accent)' }], barColors: b.map(x => x[3]), valueLabels: true, fmt: v => num(v) });
      }));
    return h + '</div>' + foot('Today’s figures come from the CEA daily generation report. <b>Utilisation</b> = actual generation ÷ (monitored capacity × 24 h). Stations under 25 MW are outside CEA’s monitoring scope. Coal stock is reported for thermal stations only.');
  }

  /* ---------- PAGE: Regional ---------- */
  function pageRegional() {
    const base = RS('region');
    if (!RS().length) return emptyPage();
    const g = groupBy(base, r => r.region), totalAct = sum(base, 'act');
    let h = '<div class="rcards">';
    REGIONS.filter(r => g.has(r)).forEach(r => {
      const a = agg(g.get(r)), on = S.f.region.includes(r), dim = S.f.region.length && !on;
      h += `<button class="rcard${on ? ' on' : ''}${dim ? ' dim' : ''}" style="--rc:${RCOL[r]}" data-click="region|${r}" aria-pressed="${on}">
        <div class="rc-n">${r}<span>${num(a.n)} stations</span></div>
        <div class="rc-v">${num(a.act)}<small>MU</small></div>
        <div class="rc-share"><i style="width:${pct(a.act, totalAct)}%"></i></div>
        <div class="rc-m"><span>Share <b>${num(pct(a.act, totalAct), 1)}%</b></span><span>Achv. <b>${num(a.ach, 0)}%</b></span><span>Outage <b>${num(a.outPct, 0)}%</b></span></div></button>`;
    });
    h += '</div><div class="grid">';
    h += card('s6', 'Capacity vs capacity under outage', 'Monitored capacity and outage in GW · click to filter',
      slot('capout', w => { const cats = REGIONS.filter(r => g.has(r));
        return vgroup({ w, h: 290, cats, click: 'region', active: S.f.region, fmt: v => num(v, v < 10 ? 1 : 0), valueLabels: true,
          series: [{ name: 'Monitored capacity (GW)', color: 'var(--accent2)', values: cats.map(c => sum(g.get(c), 'capacity_mw') / 1000) }, { name: 'Under outage (GW)', color: 'var(--bad)', values: cats.map(c => sum(g.get(c), 'out_mw') / 1000), tip: i => [['Under outage', num(sum(g.get(cats[i]), 'out_mw') / 1000, 1) + ' GW (' + num(pct(sum(g.get(cats[i]), 'out_mw'), sum(g.get(cats[i]), 'capacity_mw')), 1) + '%)', 'var(--bad)']] }] }); }),
      legend([['Monitored capacity', 'var(--accent2)'], ['Under outage', 'var(--bad)']]));
    h += card('s6', 'Fuel mix by region', 'Share of today’s generation',
      slot('mix', () => { const fuels = FUELS.filter(f => base.some(r => r.fuel === f && r.act > 0));
        return stack({ click: 'region', active: S.f.region, valueLabel: 'Generation (MU)', fmt: v => num(v), rows: REGIONS.filter(r => g.has(r)).map(r => ({ label: r, parts: fuels.map(f => ({ name: f, color: FCOL[f], value: sum(g.get(r).filter(x => x.fuel === f), 'act') })) })) }); }),
      legend(FUELS.filter(f => base.some(r => r.fuel === f && r.act > 0)).map(f => [f, FCOL[f]])));

    const metrics = { gen: ['Generation (MU)', v => num(v), 'var(--accent)'], util: ['Utilisation (%)', v => num(v, 0) + '%', 'var(--accent2)'], out: ['Outage (% of capacity)', v => num(v, 0) + '%', 'var(--bad)'] };
    h += card('s5', 'Region × fuel heatmap', metrics[S.heatMetric][0],
      slot('heat', () => {
        const fuels = FUELS.filter(f => base.some(r => r.fuel === f)), vals = {};
        REGIONS.forEach(r => fuels.forEach(f => { const rows = base.filter(x => x.region === r && x.fuel === f); if (!rows.length) return; const a = agg(rows); vals[r + '|' + f] = S.heatMetric === 'gen' ? a.act : S.heatMetric === 'util' ? a.util : a.outPct; }));
        return heat({ rows: REGIONS.filter(r => g.has(r)).map(r => ({ key: r, label: r })), cols: fuels.map(f => ({ key: f, label: ({ 'Gas (GT)': 'Gas', 'Diesel (DG)': 'Diesel', 'Unclassified': 'Other' })[f] || f })), vals, fmt: metrics[S.heatMetric][1], click: 'region', active: S.f.region, color: metrics[S.heatMetric][2], valueLabel: metrics[S.heatMetric][0],
          tipFn: (r, f) => { const rows = base.filter(x => x.region === r && x.fuel === f); if (!rows.length) return [['No stations', '–']]; const a = agg(rows); return [['Stations', num(a.n)], ['Generation', num(a.act) + ' MU'], ['Utilisation', num(a.util, 1) + '%'], ['Outage', num(a.outPct, 1) + '%']]; } });
      }, 260), seg('heatMetric', [['gen', 'Generation'], ['util', 'Utilisation'], ['out', 'Outage']], S.heatMetric));

    const sb = RS('state'), sg = groupBy(sb, r => r.state);
    const states = [...sg.entries()].map(([s, rows]) => ({ s, rows, a: agg(rows), region: rows[0].region })).sort((x, y) => y.a.act - x.a.act);
    const named = states.filter(x => x.s !== 'Not reported'), unk = states.find(x => x.s === 'Not reported');
    h += card('s7', 'Top states by generation', 'Bar = actual MU · marker = programme · click to drill down',
      slot('states', () => hbars({ click: 'state', active: S.f.state ? [S.f.state] : [], rows: named.slice(0, 9).map(x => ({ key: x.s, label: x.s, sub: `${x.region} · ${x.a.n} stations`, value: x.a.act, marker: x.a.prog, color: RCOL[x.region], display: `${num(x.a.act)}<small>MU</small>`,
        tip: tip(x.s, [['Actual', num(x.a.act) + ' MU', RCOL[x.region]], ['Programme', num(x.a.prog) + ' MU'], ['Achievement', num(x.a.ach, 1) + '%'], ['Capacity', num(x.a.cap) + ' MW'], ['Under outage', num(x.a.out) + ' MW']]) })) })),
      legend(REGIONS.filter(r => named.slice(0, 9).some(x => x.region === r)).map(r => [r, RCOL[r]])));
    if (unk) h = h.replace(/<\/section>$/, `<div class="note">Excludes ${num(unk.a.n)} stations (${num(unk.a.act)} MU) whose state is not given in the source report — they remain in the table below.</div></section>`);

    h += '<section class="card s12">' + tableShell('states', {
      title: 'State performance', pageSize: 10, sort: { k: 'act', dir: 'desc' }, search: ['s', 'region'], key: r => r.s, rows: () => states, hl: r => S.f.state === r.s, file: 'state_performance',
      sub: rows => `${rows.length} states · click a row to filter the whole dashboard`,
      onRow: key => act('state', key),
      cols: [
        { k: 's', label: 'State', html: r => r.s === 'Not reported' ? '<span class="muted">Not reported</span>' : `<span class="strong">${esc(r.s)}</span>`, val: r => r.s },
        { k: 'region', label: 'Region', html: r => dot(RCOL[r.region]) + esc(r.region), val: r => r.region },
        { k: 'n', label: 'Stations', r: 1, html: r => num(r.a.n), val: r => r.a.n },
        { k: 'cap', label: 'Capacity MW', r: 1, html: r => num(r.a.cap), val: r => r.a.cap },
        { k: 'act', label: 'Actual MU', r: 1, html: r => `<span class="strong">${num(r.a.act, 1)}</span>`, val: r => r.a.act },
        { k: 'prog', label: 'Programme MU', r: 1, html: r => num(r.a.prog, 1), val: r => r.a.prog },
        { k: 'ach', label: 'Achievement', r: 1, html: r => mini(r.a.ach, achColor(r.a.ach)) + num(r.a.ach, 1) + '%', val: r => r.a.ach },
        { k: 'out', label: 'Outage MW', r: 1, html: r => num(r.a.out), val: r => r.a.out },
        { k: 'op', label: 'Outage %', r: 1, html: r => mini(r.a.outPct, 'var(--bad)') + num(r.a.outPct, 1) + '%', val: r => r.a.outPct }
      ].map(c => Object.assign({ csv: c.csv || (r => c.val(r)) }, c))
    }) + '</section></div>';
    return h + foot('Region cards and charts keep every region visible so you can compare; selected regions are highlighted. The state table ignores the state filter for the same reason.');
  }

  /* ---------- PAGE: Outages ---------- */
  function pageOutages() {
    const st = RS();
    if (!st.length) return emptyPage();
    const a = agg(st), OS = st.filter(r => r.out_mw > 0);
    const allU = RO().filter(r => r.level === 'UNIT' && r.out_mw > 0 && r.cause);
    const OU = allU.filter(r => !S.cause || r.cause === S.cause);
    const uMW = sum(OU, 'out_mw'), forced = sum(OU.filter(r => r.cause_type === 'Forced'), 'out_mw');
    const longU = OU.filter(r => r.days_out > 30);
    let h = '';
    if (S.cause) h += `<div class="foot-note" style="margin:0 0 16px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;border-style:solid;border-color:var(--accent)"><span>Cause filter active: <b>${esc(S.cause)}</b> — applies to unit-level cause analysis and the event register.</span><button class="btn" data-click="cause|${esc(S.cause)}">${ic('x')} Clear cause</button></div>`;
    h += '<div class="kpis">';
    h += kpi({ label: 'Under outage', value: a.out / 1000, dec: 1, unit: 'GW', icon: 'outages', color: 'var(--bad)', bar: a.outPct, sub: `${num(a.outPct, 1)}% of ${num(a.cap / 1000, 1)} GW` });
    h += kpi({ label: 'Stations affected', value: OS.length, icon: 'layers', color: 'var(--warn)', bar: pct(OS.length, st.length), sub: `${num(pct(OS.length, st.length), 0)}% of ${num(st.length)} stations` });
    h += kpi({ label: 'Units with cause', value: OU.length, icon: 'cpu', color: 'var(--accent)', sub: `${num(uMW / 1000, 1)} GW · thermal & nuclear` });
    h += kpi({ label: 'Forced share', value: pct(forced, uMW), dec: 0, unit: '%', icon: 'pulse', color: 'var(--r-east)', bar: pct(forced, uMW), sub: `${num(forced / 1000, 1)} GW from equipment faults` });
    h += kpi({ label: 'Out > 30 days', value: longU.length, unit: 'units', icon: 'clock', color: 'var(--r-ne)', sub: `${num(sum(longU, 'out_mw') / 1000, 1)} GW long-duration` });
    const dated = OU.filter(r => r.days_to_sync != null);
    h += kpi({ label: 'No return date', value: pct(OU.length - dated.length, OU.length), dec: 0, unit: '%', icon: 'check', color: 'var(--good)', bar: pct(OU.length - dated.length, OU.length), sub: `${dated.length} of ${OU.length} units give an expected sync` });
    h += '</div><div class="grid">';

    const cg = groupBy(allU, r => r.cause);
    h += card('s6', 'Outage capacity by cause', 'Unit-level outages with a reported cause (MW) · click to cross-filter',
      slot('cause', () => hbars({ click: 'cause', active: S.cause ? [S.cause] : [], rows: CAUSE_ORDER.filter(c => cg.has(c)).map(c => ({ key: c, label: c, sub: `${cg.get(c).length} units · ${causeType(c)}`, value: sum(cg.get(c), 'out_mw'), color: TCOL[causeType(c)], display: `${num(sum(cg.get(c), 'out_mw'))}<small>MW</small>`,
        tip: tip(c, [['Units', num(cg.get(c).length)], ['Capacity out', num(sum(cg.get(c), 'out_mw')) + ' MW'], ['Avg. days out', num(sum(cg.get(c), 'days_out') / cg.get(c).length, 0)], ['Type', causeType(c), TCOL[causeType(c)]]]) })).sort((x, y) => y.value - x.value) })),
      legend(Object.keys(TCOL).map(k => [k, TCOL[k]])));

    const rg = groupBy(RS('region'), r => r.region);
    h += card('s6', 'Outage rate by region', 'Capacity under outage as % of monitored capacity',
      slot('rate', w => { const cats = REGIONS.filter(r => rg.has(r)); const vals = cats.map(c => pct(sum(rg.get(c), 'out_mw'), sum(rg.get(c), 'capacity_mw')) || 0);
        return vgroup({ w, h: 270, cats, click: 'region', active: S.f.region, valueLabels: true, fmt: v => num(v, 0) + '%', barColors: cats.map(c => RCOL[c]),
          series: [{ name: 'Outage rate', color: 'var(--bad)', values: vals, tip: i => [['Outage rate', num(vals[i], 1) + '%', RCOL[cats[i]]], ['Under outage', num(sum(rg.get(cats[i]), 'out_mw')) + ' MW']] }] }); }));

    const tg = groupBy(OU, r => causeType(r.cause));
    h += card('s4', 'Planned vs forced', 'Share of unit outage capacity',
      slot('type', w => donut({ w, unit: ' MW', valueLabel: 'Capacity out', center: { big: num(uMW / 1000, 1), small: 'GW out' }, data: ['Planned', 'Forced', 'Reserve', 'Fuel'].filter(k => tg.has(k)).map(k => ({ label: k, value: sum(tg.get(k), 'out_mw'), color: TCOL[k] })) })));

    const bucket = (rows, fn, defs) => defs.map(d => rows.filter(r => fn(r, d)));
    const dBk = [['< 1 d', 0, 1, 'var(--good)'], ['1–7 d', 1, 7, 'var(--accent2)'], ['8–30 d', 7, 30, 'var(--accent)'], ['31–90 d', 30, 90, 'var(--warn)'], ['> 90 d', 90, 1e9, 'var(--bad)']];
    h += card('s4', 'Outage duration', 'Capacity out (GW) by time since outage began',
      slot('dur', w => { const b = bucket(OU, (r, d) => r.days_out != null && r.days_out >= d[1] && r.days_out < d[2], dBk);
        return vgroup({ w, h: 230, cats: dBk.map(d => d[0]), barColors: dBk.map(d => d[3]), valueLabels: true, fmt: v => num(v, 1), series: [{ name: 'Capacity out (GW)', color: 'var(--accent)', values: b.map(x => sum(x, 'out_mw') / 1000), tip: i => [['Units', num(b[i].length)], ['Capacity out', num(sum(b[i], 'out_mw')) + ' MW']] }] }); }));

    const rBk = [['Overdue', null, 'var(--bad)', r => r.days_to_sync != null && r.days_to_sync < 0], ['≤ 7 d', null, 'var(--good)', r => r.days_to_sync != null && r.days_to_sync >= 0 && r.days_to_sync <= 7], ['8–30 d', null, 'var(--accent)', r => r.days_to_sync > 7 && r.days_to_sync <= 30], ['> 30 d', null, 'var(--warn)', r => r.days_to_sync > 30], ['No date', null, 'var(--f-other)', r => r.days_to_sync == null]];
    h += card('s4', 'Expected return to service', 'Capacity out (GW) · most outages report no sync date',
      slot('ret', w => { const b = rBk.map(d => OU.filter(d[3]));
        return vgroup({ w, h: 230, cats: rBk.map(d => d[0]), barColors: rBk.map(d => d[2]), valueLabels: true, fmt: v => num(v, 1), series: [{ name: 'Capacity out (GW)', color: 'var(--accent)', values: b.map(x => sum(x, 'out_mw') / 1000), tip: i => [['Units', num(b[i].length)], ['Capacity out', num(sum(b[i], 'out_mw')) + ' MW']] }] }); }));

    const top = OS.slice().sort((x, y) => y.out_mw - x.out_mw).slice(0, 10);
    h += card('s5', 'Largest outages (station level)', 'Capacity under outage, MW',
      slot('topout', () => hbars({ rows: top.map(r => ({ label: r.station, sub: `${loc(r)} · ${num(r.out_pct, 0)}% out`, value: r.out_mw, color: FCOL[r.fuel], display: `${num(r.out_mw)}<small>MW</small>`,
        tip: tip(r.station, [['Under outage', num(r.out_mw) + ' MW', FCOL[r.fuel]], ['Capacity', num(r.capacity_mw) + ' MW'], ['Fuel', r.fuel], ['Region', r.region], ['Sector', r.sector]]) })) })),
      legend(FUELS.filter(f => top.some(r => r.fuel === f)).map(f => [f, FCOL[f]])));
    const lng = OU.slice().sort((x, y) => y.days_out - x.days_out).slice(0, 10);
    h += card('s7', 'Longest-running unit outages', 'Days since outage began · colour = cause type',
      slot('longout', () => hbars({ rows: lng.map(r => ({ label: r.name, sub: `${r.cause} · ${num(r.out_mw)} MW`, value: r.days_out, color: TCOL[causeType(r.cause)], display: `${dur(r.days_out)}`,
        tip: tip(r.name, [['Out since', fdate(r.outage_date_iso)], ['Days out', dur(r.days_out)], ['Capacity', num(r.out_mw) + ' MW'], ['Cause', r.remarks || r.cause], ['Expected sync', r.exp_sync_iso ? fdate(r.exp_sync_iso) : 'Not stated']]) })) })));

    h += '<section class="card s12">' + tableShell('outages', {
      title: 'Outage event register', pageSize: 10, sort: { k: 'out_mw', dir: 'desc' }, search: ['station', 'state', 'remarks', 'cause', 'region', 'fuel'], key: r => r.id, file: 'outage_events',
      rows: () => RO().filter(r => (S.outLevel === 'All' || r.level === S.outLevel.toUpperCase()) && (!S.cause || r.cause === S.cause)),
      sub: rows => `${num(rows.length)} records · station rows carry totals, unit rows carry cause and dates`,
      cols: [
        { k: 'station', label: 'Station / unit', html: r => `<span class="strong">${esc(r.name)}</span>`, val: r => r.name },
        { k: 'level', label: 'Level', html: r => `<span class="badge ${r.level === 'UNIT' ? 'info' : ''}">${r.level === 'UNIT' ? 'Unit' : 'Station'}</span>`, val: r => r.level },
        { k: 'region', label: 'Region', html: r => dot(RCOL[r.region]) + esc(r.region) },
        { k: 'state', label: 'State', html: r => r.state === 'Not reported' ? '<span class="muted">Not reported</span>' : esc(r.state) },
        { k: 'fuel', label: 'Fuel', html: r => dot(FCOL[r.fuel]) + esc(r.fuel) },
        { k: 'capacity_mw', label: 'Capacity MW', r: 1, html: r => num(r.capacity_mw) },
        { k: 'out_mw', label: 'Out MW', r: 1, html: r => `<span class="strong">${num(r.out_mw)}</span>` },
        { k: 'out_pct', label: '% out', r: 1, html: r => mini(r.out_pct, 'var(--bad)') + num(r.out_pct, 0) + '%' },
        { k: 'outage_date_iso', label: 'Out since', html: r => r.outage_date_iso ? fdate(r.outage_date_iso) : '<span class="muted">–</span>' },
        { k: 'days_out', label: 'Days out', r: 1, html: r => r.days_out == null ? '<span class="muted">–</span>' : num(r.days_out, 0) },
        { k: 'exp_sync_iso', label: 'Expected sync', html: r => r.exp_sync_iso ? fdate(r.exp_sync_iso) : '<span class="muted">–</span>' },
        { k: 'cause', label: 'Cause', html: r => r.cause ? `<span class="badge" style="color:${TCOL[causeType(r.cause)]}"><i></i>${esc(r.cause)}</span>` : '<span class="muted">–</span>', val: r => r.cause },
        { k: 'remarks', label: 'Reported remark', wrap: 1, html: r => r.remarks ? esc(r.remarks) : '<span class="muted">–</span>' }
      ].map(c => Object.assign({ csv: c.csv || (r => c.val ? c.val(r) : r[c.k]) }, c)), onRow: null
    }, seg('outLevel', [['All', 'All'], ['Station', 'Station'], ['Unit', 'Unit']], S.outLevel)) + '</section></div>';
    return h + foot('<b>Capacity under outage</b> uses station-level rows (the complete total, no double counting). <b>Cause, duration and return-date analysis</b> uses unit-level rows, which are the only rows that carry remarks. Cause groups are derived from the reported remark text: planned = overhaul/maintenance, reserve = reserve shutdown/low schedule, fuel = fuel supply; everything else is treated as a forced equipment fault. Expected sync dates earlier than the report date are counted as “past expected sync”.');
  }

  /* ---------- PAGE: Units ---------- */
  function pageUnits() {
    const all = RU();
    if (!all.length) return emptyPage('Unit-level records cover <b>thermal and nuclear units</b> only. Hydro, gas and diesel stations are reported at station level — clear the fuel filter to see units.');
    const U = S.unitStatus === 'All' ? all : all.filter(r => r.status === S.unitStatus);
    const a = agg(all), run = all.filter(r => r.status === 'Running'), out = all.filter(r => r.status === 'Out of service'), idle = all.filter(r => r.status === 'Idle');
    const under = run.filter(r => r.prog >= 1 && r.ach < 80);
    let h = '<div class="kpis">';
    h += kpi({ label: 'Units tracked', value: all.length, icon: 'cpu', color: 'var(--accent)', sub: `${num(a.cap / 1000, 1)} GW monitored capacity` });
    h += kpi({ label: 'Running units', value: run.length, icon: 'check', color: 'var(--good)', bar: pct(run.length, all.length), sub: `${num(pct(run.length, all.length), 0)}% of units generating` });
    h += kpi({ label: 'Out of service', value: out.length, icon: 'outages', color: 'var(--bad)', sub: `${num(sum(out, 'out_mw') / 1000, 1)} GW fully out · ${idle.length} idle` });
    h += kpi({ label: 'Generation today', value: a.act, unit: 'MU', icon: 'bolt', color: 'var(--r-ne)', sub: `${delta(pct(a.gap, a.prog))} vs programme` });
    h += kpi({ label: 'Average utilisation', value: a.util, dec: 1, unit: '%', icon: 'pulse', color: 'var(--accent2)', bar: a.util, sub: 'Capacity-weighted, all units' });
    h += kpi({ label: 'Below 80% of programme', value: under.length, unit: 'units', icon: 'trend', color: 'var(--warn)', sub: 'Running units short of today’s schedule' });
    h += '</div>';
    h += `<div class="foot-note" style="margin:0 0 18px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;border-style:solid"><span>Charts and table below show <b>${num(U.length)}</b> of ${num(all.length)} units — filter by status:</span>${seg('unitStatus', [['All', 'All'], ['Running', 'Running'], ['Out of service', 'Out of service'], ['Idle', 'Idle']], S.unitStatus)}</div><div class="grid">`;
    if (!U.length) return h + `</div>${emptyPage('No units have this status in the current selection.')}`;

    h += card('s7', 'Capacity vs utilisation', 'Each dot is a unit · hover for detail, click to open the unit profile',
      slot('scatter', w => scatter({ w, h: 320, xLabel: 'Unit capacity (MW)', yLabel: 'Utilisation (% of 24 h capacity)', click: 'unit', points: U.map(r => ({ x: r.capacity_mw, y: r.util || 0, color: SCOL[r.status], key: r.id,
        tip: tip(r.name, [['Status', r.status, SCOL[r.status]], ['Capacity', num(r.capacity_mw) + ' MW'], ['Utilisation', num(r.util, 1) + '%'], ['Actual / programme', num(r.act, 1) + ' / ' + num(r.prog, 1) + ' MU']]) })) })),
      legend(Object.keys(SCOL).map(k => [k, SCOL[k]])));

    const ub = [['Idle (0%)', r => !(r.util > 0), 'var(--f-other)'], ['1–25%', r => r.util > 0 && r.util <= 25, 'var(--bad)'], ['26–50%', r => r.util > 25 && r.util <= 50, 'var(--warn)'], ['51–75%', r => r.util > 50 && r.util <= 75, 'var(--accent)'], ['76–90%', r => r.util > 75 && r.util <= 90, 'var(--accent2)'], ['> 90%', r => r.util > 90, 'var(--good)']];
    h += card('s5', 'Utilisation distribution', 'Number of units by daily utilisation band',
      slot('uhist', w => vgroup({ w, h: 320, cats: ub.map(b => b[0]), barColors: ub.map(b => b[2]), valueLabels: true, fmt: v => num(v), series: [{ name: 'Units', color: 'var(--accent)', values: ub.map(b => U.filter(b[1]).length) }] })));

    const topU = U.slice().sort((x, y) => y.act - x.act).slice(0, 10);
    h += card('s4 keep', 'Top 10 units by generation', 'Actual MU today · click to open',
      slot('utop', () => hbars({ click: 'unit', rows: topU.map(r => ({ key: r.id, label: r.name, sub: `${loc(r)} · ${num(r.capacity_mw)} MW`, value: r.act, marker: r.prog, color: FCOL[r.fuel], display: `${num(r.act, 1)}<small>MU</small>` })) })));
    const bot = U.filter(r => r.status === 'Running' && r.prog >= 1).sort((x, y) => x.ach - y.ach).slice(0, 10);
    h += card('s4 keep', 'Biggest underperformers', 'Running units, lowest % of programme · click to open',
      slot('ubot', () => hbars({ click: 'unit', max: 100, rows: bot.map(r => ({ key: r.id, label: r.name, sub: `${num(r.act, 1)} of ${num(r.prog, 1)} MU`, value: r.ach, color: achColor(r.ach), display: `${num(r.ach, 0)}<small>%</small>` })) })));
    const cb = [['< 250 MW', r => r.capacity_mw < 250, 'var(--accent2)'], ['250–499', r => r.capacity_mw >= 250 && r.capacity_mw < 500, 'var(--accent)'], ['500–599', r => r.capacity_mw >= 500 && r.capacity_mw < 600, 'var(--r-ne)'], ['600–799', r => r.capacity_mw >= 600 && r.capacity_mw < 800, 'var(--r-east)'], ['800 MW +', r => r.capacity_mw >= 800, 'var(--warn)']];
    h += card('s4', 'Unit size classes', 'Units by installed capacity',
      slot('ucls', w => donut({ w, unit: ' units', valueLabel: 'Units', fmt: v => num(v), center: { big: num(U.length), small: 'units' }, data: cb.map(b => ({ label: b[0], value: U.filter(b[1]).length, color: b[2] })) })));

    h += '<section class="card s12">' + tableShell('units', {
      title: 'Unit register', pageSize: 12, sort: { k: 'act', dir: 'desc' }, search: ['name', 'state', 'region', 'sector', 'status', 'fuel'], key: r => r.id, file: 'unit_register',
      rows: () => U, sub: rows => `${num(rows.length)} units · click a row for the unit profile`, onRow: true,
      cols: [
        { k: 'name', label: 'Unit', html: r => `<span class="strong">${esc(r.name)}</span>`, val: r => r.name },
        { k: 'status', label: 'Status', html: r => `<span class="badge" style="color:${SCOL[r.status]}"><i></i>${r.status}</span>` },
        { k: 'region', label: 'Region', html: r => dot(RCOL[r.region]) + esc(r.region) },
        { k: 'state', label: 'State', html: r => r.state === 'Not reported' ? '<span class="muted">Not reported</span>' : esc(r.state) },
        { k: 'sector', label: 'Sector', html: r => esc(r.sector) },
        { k: 'fuel', label: 'Fuel', html: r => dot(FCOL[r.fuel]) + esc(r.fuel) },
        { k: 'capacity_mw', label: 'Capacity MW', r: 1, html: r => num(r.capacity_mw) },
        { k: 'act', label: 'Actual MU', r: 1, html: r => `<span class="strong">${num(r.act, 2)}</span>` },
        { k: 'prog', label: 'Programme MU', r: 1, html: r => num(r.prog, 2) },
        { k: 'ach', label: 'Achievement', r: 1, html: r => r.ach == null ? '<span class="muted">–</span>' : mini(r.ach, achColor(r.ach)) + num(r.ach, 0) + '%' },
        { k: 'util', label: 'Utilisation', r: 1, html: r => r.util == null ? '<span class="muted">–</span>' : mini(r.util, 'var(--accent2)') + num(r.util, 0) + '%' },
        { k: 'out_mw', label: 'Out MW', r: 1, html: r => num(r.out_mw) }
      ].map(c => Object.assign({ csv: c.csv || (r => c.val ? c.val(r) : r[c.k]) }, c))
    }) + '</section></div>';
    return h + foot('Unit rows come from the CEA unit-level report and cover thermal and nuclear units. <b>Status</b>: Out of service = reported outage equals unit capacity; Idle = zero generation with no reported outage (e.g. reserve shutdown); Running = generating today. <b>Utilisation</b> = actual ÷ (capacity × 24 h) and can exceed 100% when units run above rated output.');
  }
  const foot = t => `<div class="foot-note">${t}</div>`;

  /* ---------- drawer: unit profile ---------- */
  function openUnit(id) {
    const u = S.data.units[+id]; if (!u) return;
    const sib = S.data.units.filter(r => r.station === u.station && r.state === u.state);
    const dr = $('#drawer');
    const row = (l, v, small) => `<div class="dr-k"><span>${l}</span><b>${v}${small ? `<small>${small}</small>` : ''}</b></div>`;
    const bar = (l, a, b, c) => { const none = !(b > 0); return `<div style="margin-bottom:14px"><div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:6px"><span style="color:var(--text2)">${l}</span><b>${num(a, 1)} / ${num(b, 1)} MU${none ? ' <small style="color:var(--text3);font-weight:500">no programme</small>' : ''}</b></div><div class="hb-track"><div class="hb-fill" style="width:${none ? (a > 0 ? 100 : 0) : Math.min(100, pct(a, b) || 0)}%;background:${none ? MUTED : c}"></div></div></div>`; };
    let alert = '';
    if (u.status === 'Out of service') alert = `<div class="dr-alert"><b>Out of service</b> — ${esc(u.remarks || 'no reason reported')}.${u.outage_date_iso ? ` Out since ${fdate(u.outage_date_iso)}${u.days_out != null ? ' (' + (u.days_out < 1 ? 'less than a day' : dur(u.days_out)) + ')' : ''}.` : ''}${u.exp_sync_iso ? ` Expected sync ${fdate(u.exp_sync_iso)}.` : ''}</div>`;
    else if (u.out_mw > 0) alert = `<div class="dr-alert"><b>Partial outage</b> — ${num(u.out_mw)} MW of ${num(u.capacity_mw)} MW reported out.</div>`;
    else if (u.status === 'Idle') alert = `<div class="dr-alert"><b>Idle</b> — no generation today and no outage capacity reported${u.remarks ? ' (' + esc(u.remarks) + ')' : ''}.</div>`;
    else alert = `<div class="dr-alert ok"><b>Running</b> — generating at ${num(u.util, 0)}% of its 24-hour capacity.${u.remarks ? ' Last reported remark: ' + esc(u.remarks) + '.' : ''}</div>`;
    dr.innerHTML = `<div class="dr-h"><div><h2>${esc(u.name)}</h2><p>${esc(u.state)} · ${esc(u.region)} · ${esc(u.sector)}</p></div><button class="x" data-act="close" aria-label="Close">${ic('x')}</button></div>
      ${alert}
      <div class="dr-grid">${row('Capacity', num(u.capacity_mw), 'MW')}${row('Fuel', esc(u.fuel))}${row('Achievement', u.ach == null ? '–' : num(u.ach, 1), u.ach == null ? '' : '%')}${row('Utilisation', u.util == null ? '–' : num(u.util, 1), u.util == null ? '' : '%')}</div>
      <div class="dr-sec"><h4>Generation</h4>${bar('Today', u.act, u.prog, achColor(u.ach))}${bar('Financial year to date', u.fy_act, u.fy_prog, achColor(pct(u.fy_act, u.fy_prog)))}</div>
      <div class="dr-sec"><h4>${esc(u.station)} · all units (${sib.length})</h4>${sib.map(s => `<div class="sib ${s.id === u.id ? 'cur' : ''}" data-click="unit|${s.id}" style="cursor:pointer"><span><b>Unit ${s.unit}</b> · ${num(s.capacity_mw)} MW</span><span class="badge" style="color:${SCOL[s.status]}"><i></i>${s.status}</span></div>`).join('')}</div>`;
    dr.classList.add('show'); $('#drawerBg').classList.add('show'); dr.setAttribute('aria-hidden', 'false'); dr.scrollTop = 0;
  }
  function closeDrawer() { $('#drawer').classList.remove('show'); $('#drawerBg').classList.remove('show'); $('#drawer').setAttribute('aria-hidden', 'true'); }

  /* ---------- filters ---------- */
  function renderFilters() {
    const f = S.f, chips = (key, list, col) => list.map(v => `<button class="chip ${f[key].includes(v) ? 'on' : ''}" data-click="${key}|${v}" aria-pressed="${f[key].includes(v)}">${col ? `<span class="dot" style="background:${col[v]}"></span>` : ''}${v}</button>`).join('');
    const states = [...new Set(S.data.stations.filter(r => !f.region.length || f.region.includes(r.region)).map(r => r.state))].sort();
    const fuels = FUELS.filter(x => S.data.stations.some(r => r.fuel === x) && (x !== 'Unclassified' && x !== 'Diesel (DG)'));
    const nRows = RS().length, total = S.data.stations.length;
    $('#filters').innerHTML = `
      <div class="fg"><label>Region</label>${chips('region', REGIONS, RCOL)}</div>
      <div class="fg"><label>Fuel</label>${chips('fuel', fuels, FCOL)}</div>
      <div class="fg"><label>Sector</label>${chips('sector', SECTORS)}</div>
      <div class="fg"><label>State</label><select class="sel ${f.state ? 'on' : ''}" id="stateSel" aria-label="State"><option value="">All states</option>${states.map(s => `<option ${s === f.state ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select></div>
      <div class="f-end"><span class="f-count"><b>${num(nRows)}</b> of ${num(total)} stations</span><button class="btn" data-click="reset|1" ${anyFilter() ? '' : 'disabled'}>${ic('reset')} Reset</button></div>`;
  }

  /* ---------- actions ---------- */
  const toggle = (arr, v) => { const i = arr.indexOf(v); i >= 0 ? arr.splice(i, 1) : arr.push(v); };
  function act(type, val) {
    if (type === 'region' || type === 'fuel' || type === 'sector') {
      toggle(S.f[type], val);
      if (S.f.state) { const ok = S.data.stations.some(r => r.state === S.f.state && (!S.f.region.length || S.f.region.includes(r.region))); if (!ok) S.f.state = ''; }
    } else if (type === 'state') S.f.state = S.f.state === val ? '' : val;
    else if (type === 'cause') S.cause = S.cause === val ? null : val;
    else if (type === 'reset') { S.f = { region: [], fuel: [], sector: [], state: '' }; S.cause = null; }
    else if (type === 'set') { const [k, v] = val.split(':'); S[k] = v; }
    else if (type === 'unit') { openUnit(val); return; }
    update();
  }
  function update(keepPage) {
    const y = window.scrollY;
    Object.values(S.tbl).forEach(t => t.page = 0);
    renderFilters(); renderPage();
    window.scrollTo(0, y);
  }

  /* ---------- page rendering ---------- */
  function renderPage() {
    slots = []; TB = {};
    const meta = PAGES[S.page];
    $('#pgTitle').textContent = meta.title; $('#pgSub').textContent = meta.sub;
    document.title = meta.title + ' · Indian Power Intelligence';
    const html = { overview: pageOverview, regional: pageRegional, outages: pageOutages, units: pageUnits }[S.page]();
    const el = $('#page'); el.innerHTML = html;
    el.style.animation = 'none'; el.offsetHeight; el.style.animation = '';
    drawSlots(); Object.keys(TB).forEach(drawTable); countUp();
    $$('#nav a').forEach(a => a.classList.toggle('on', a.dataset.page === S.page));
  }
  function countUp() {
    $$('.kpi-v [data-v]').forEach(el => {
      const to = parseFloat(el.dataset.v), d = +el.dataset.d; if (isNaN(to)) return;
      const t0 = performance.now(), dur = 650;
      const step = t => { const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3); el.textContent = num(to * e, d); if (k < 1) requestAnimationFrame(step); else el.textContent = num(to, d); };
      requestAnimationFrame(step);
    });
  }
  function route() {
    const p = (location.hash || '#/overview').replace('#/', '');
    S.page = PAGES[p] ? p : 'overview'; closeDrawer(); renderPage(); window.scrollTo(0, 0);
  }

  /* ---------- tooltip / toast / events ---------- */
  const tipEl = $('#tip');
  document.addEventListener('mouseover', e => { const t = e.target.closest('[data-tip]'); if (t) { tipEl.innerHTML = t.dataset.tip; tipEl.classList.add('show'); } else tipEl.classList.remove('show'); });
  document.addEventListener('mousemove', e => {
    if (!tipEl.classList.contains('show')) return;
    const r = tipEl.getBoundingClientRect(); let x = e.clientX + 16, y = e.clientY + 16;
    if (x + r.width > innerWidth - 8) x = e.clientX - r.width - 16; if (y + r.height > innerHeight - 8) y = e.clientY - r.height - 16;
    tipEl.style.left = Math.max(8, x) + 'px'; tipEl.style.top = Math.max(8, y) + 'px';
  });
  document.addEventListener('mouseleave', () => tipEl.classList.remove('show'));
  let toastT; function toast(m) { const t = $('#toast'); t.textContent = m; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 2200); }

  document.addEventListener('click', e => {
    const c = e.target.closest('[data-click]');
    if (c) { tipEl.classList.remove('show'); const s = c.dataset.click, i = s.indexOf('|'); act(s.slice(0, i), s.slice(i + 1)); return; }
    const so = e.target.closest('[data-sort]');
    if (so) { const [id, k] = so.dataset.sort.split('|'), st = S.tbl[id]; st.sort = { k, dir: st.sort.k === k && st.sort.dir === 'desc' ? 'asc' : 'desc' }; drawTable(id); return; }
    const pg = e.target.closest('[data-pg]');
    if (pg) { const [id, p] = pg.dataset.pg.split('|'); S.tbl[id].page = +p; drawTable(id); return; }
    const row = e.target.closest('[data-row]');
    if (row) { const i = row.dataset.row.indexOf('|'), id = row.dataset.row.slice(0, i), key = row.dataset.row.slice(i + 1); const spec = TB[id]; if (typeof spec.onRow === 'function') spec.onRow(key); else openUnit(key); return; }
    const a = e.target.closest('[data-act]');
    if (a) { const [t, v] = a.dataset.act.split('|'); if (t === 'csv') exportCSV(v); if (t === 'close') closeDrawer(); }
  });
  document.addEventListener('input', e => { const s = e.target.closest('[data-search]'); if (s) { const id = s.dataset.search; S.tbl[id].q = s.value; S.tbl[id].page = 0; drawTable(id); } });
  document.addEventListener('change', e => { if (e.target.id === 'stateSel') { S.f.state = e.target.value; update(); } });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDrawer(); });
  $('#drawerBg').addEventListener('click', closeDrawer);
  let rt; window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(drawSlots, 140); });
  window.addEventListener('hashchange', route);

  /* ---------- boot ---------- */
  function boot(d) {
    prepare(d);
    $('#nav').innerHTML = Object.entries(PAGES).map(([k, p]) => `<a href="#/${k}" data-page="${k}">${ic(p.icon)}<span>${p.label}</span></a>`).join('');
    const setTheme = () => { $('#themeBtn').innerHTML = `<span class="ic-dark">${ic('sun')}</span><span class="ic-light">${ic('moon')}</span><em>${document.documentElement.dataset.theme === 'dark' ? 'Light mode' : 'Dark mode'}</em>`; };
    $('#themeBtn').addEventListener('click', () => { const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = t; try { localStorage.setItem('ipi-theme', t); } catch (e) { } setTheme(); });
    setTheme();
    const m = d.meta;
    $('#reportPill').textContent = 'Report date · ' + fdate(m.report_date);
    $('#prov').innerHTML = `<b>CEA / NPP daily report</b><br>${fdate(m.report_date)} · ${num(d.stations.length)} stations · ${num(d.units.length)} units${m.checked_at_utc ? '<br>Fetched ' + fdate(m.checked_at_utc.slice(0, 10)) : ''}`;
    renderFilters(); route();
  }
  fetch('/api/data').then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then(boot).catch(err => {
    $('#page').innerHTML = `<div class="card"><div class="empty"><h3>Could not load the data</h3><div>${esc(err.message)} — make sure the server is running and the files in <code>data/processed</code> exist.</div></div></div>`;
  });
})();
