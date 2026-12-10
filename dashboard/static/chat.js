/* AI Assistant add-on - adds an "AI Assistant" section to the dashboard.
   Self-contained: does not touch the existing dashboard code or state. */
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const main = $('.main'), nav = $('#nav'), page = $('#page');
  if (!main || !nav || !page) return;

  const ICON = '<svg viewBox="0 0 24 24"><path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9z"/><path d="M19 15l.8 1.9 1.9.8-1.9.8L19 20.4l-.8-1.9-1.9-.8 1.9-.8z"/></svg>';
  const SUGGEST = [
    'Which region generated the most power?',
    'Which stations have the highest negative generation variance?',
    'Compare Northern and Southern regions',
    'Why was actual generation lower than planned?',
    'Which units are out of service and why?',
    'What is the total installed capacity?'
  ];
  const history = [];
  let busy = false;

  /* ---------- helpers ---------- */
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const inline = s => esc(s)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, '$1<em>$2</em>');
  const isNum = t => /^[\s~≈<>+\-–−]*[\d,]+(\.\d+)?\s*(%|MW|MU|GW|days?|d)?\s*$/i.test(t);

  function md(src) {
    const lines = String(src).replace(/\r/g, '').split('\n');
    let out = '', i = 0, list = null;
    const close = () => { if (list) { out += `</${list}>`; list = null; } };
    const cells = l => l.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
    while (i < lines.length) {
      const l = lines[i];
      if (/^\s*\|.*\|\s*$/.test(l) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1])) {
        close();
        const head = cells(l); i += 2; const rows = [];
        while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(cells(lines[i++]));
        out += '<div class="ai-tw"><table><thead><tr>' + head.map(h => `<th>${inline(h)}</th>`).join('') + '</tr></thead><tbody>' +
          rows.map(r => '<tr>' + head.map((_, k) => { const v = r[k] == null ? '' : r[k]; return `<td${isNum(v) ? ' class="num"' : ''}>${inline(v)}</td>`; }).join('') + '</tr>').join('') +
          '</tbody></table></div>';
        continue;
      }
      let m;
      if ((m = l.match(/^\s*[-*•]\s+(.*)/))) { if (list !== 'ul') { close(); out += '<ul>'; list = 'ul'; } out += `<li>${inline(m[1])}</li>`; }
      else if ((m = l.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== 'ol') { close(); out += '<ol>'; list = 'ol'; } out += `<li>${inline(m[1])}</li>`; }
      else if ((m = l.match(/^#{1,6}\s+(.*)/))) { close(); out += `<h4>${inline(m[1])}</h4>`; }
      else if (!l.trim()) { close(); }
      else { close(); out += `<p>${inline(l)}</p>`; }
      i++;
    }
    close();
    return out;
  }

  /* ---------- build UI ---------- */
  const view = document.createElement('div');
  view.id = 'aiView';
  view.innerHTML = `
    <header class="top"><div class="top-title"><h1>AI Assistant</h1>
      <p>Ask questions about regions, states, stations, generation, capacity, outages and performance in plain English. Figures are calculated live from the CEA report data; AI Horde only words the result.</p></div>
      <div class="top-right"><span class="pill-live"><i></i><span id="aiPill">Checking AI…</span></span></div></header>
    <div class="ai-shell">
      <div class="ai-privacy" role="note"><strong>Privacy notice:</strong> Your question and relevant verified results may be sent to the external AI Horde service to phrase answers. For some unsupported questions, recent chat text may also be sent to help plan a data query. Do not enter personal or confidential information. AI Horde controls its own logging and retention. <a href="https://github.com/Arthi-git-source/indian-power-generation-intelligence/blob/main/docs/AI_PRIVACY.md" target="_blank" rel="noopener noreferrer">Details</a>.</div><div class="ai-banner" id="aiBanner"></div>
      <div class="ai-log" id="aiLog"></div>
      <div class="ai-bar">
        <div class="ai-row"><textarea class="ai-in" id="aiIn" rows="1" maxlength="2000" placeholder="Ask about the power data…  (Enter to send, Shift+Enter for a new line)"></textarea>
        <button class="ai-send" id="aiSend">Send</button></div>
        <div class="ai-meta"><span>Figures are computed from the loaded CEA daily report. See “How this was calculated” for the query used.</span><button class="ai-new" id="aiNew">New chat</button></div>
      </div>
    </div>`;
  main.appendChild(view);
  const log = $('#aiLog'), input = $('#aiIn'), sendBtn = $('#aiSend');

  function welcome() {
    log.innerHTML = `<div class="ai-welcome"><div class="ai-mark">${ICON}</div><h2>What would you like to know?</h2>
      <p>I look up the real figures for every answer, and I’ll tell you when something isn’t in the data. You can ask follow-ups.</p>
      <div class="ai-sugg">${SUGGEST.map(q => `<button data-q="${esc(q)}">${esc(q)}</button>`).join('')}</div></div>`;
  }
  function add(role, html, extra) {
    const w = log.querySelector('.ai-welcome'); if (w) w.remove();
    const d = document.createElement('div');
    d.className = 'ai-msg ' + role + (extra ? ' ' + extra : '');
    d.innerHTML = (role === 'user' ? '' : `<div class="ai-av">${ICON}</div>`) + `<div class="ai-bub">${html}</div>`;
    log.appendChild(d); log.scrollTop = log.scrollHeight;
    return d;
  }
  function trace(t) {
    if (!t || !t.length) return '';
    const items = t.map(s => {
      const a = s.args || {};
      let d = esc(s.tool);
      if (s.tool === 'query_data') {
        const f = (a.filters || []).map(x => `${x.column} ${x.op} ${JSON.stringify(x.value)}`).join(', ');
        d += ` — ${esc(a.dataset || '')}` + (f ? `, where ${esc(f)}` : '') + (a.group_by ? `, grouped by ${esc([].concat(a.group_by).join(', '))}` : '') +
          (s.rows != null ? ` → ${s.rows} matching rows` : '');
      } else if (s.tool === 'find_entities') d += ` — “${esc(a.text || '')}”`;
      if (s.error) d += ` <em>(error: ${esc(s.error)})</em>`;
      return `<li>${d}</li>`;
    }).join('');
    return `<details class="ai-how"><summary>How this was calculated (${t.length} step${t.length > 1 ? 's' : ''})</summary><ol>${items}</ol></details>`;
  }

  function llmNote(l) {
    if (!l || l.used || !l.status || l.status === 'not needed') return '';
    return `<p class="ai-llmnote"><em>Figures calculated from the data. AI Horde wording unavailable: ${esc(l.status)}</em></p>`;
  }

  /* ---------- chat flow ---------- */
  async function send(text) {
    text = (text || '').trim();
    if (!text || busy) return;
    busy = true; sendBtn.disabled = true; input.value = ''; autosize();
    add('user', esc(text));
    history.push({ role: 'user', content: text });
    const wait = add('bot', '<span class="ai-dots"><i></i><i></i><i></i></span>');
    try {
      const r = await fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ messages: history }) });
      let j = {}; try { j = await r.json(); } catch (e) { }
      if (!r.ok) {
        wait.classList.add('err'); $('.ai-bub', wait).innerHTML = md(j.message || ('Request failed (HTTP ' + r.status + ').'));
        history.pop();
      } else {
        $('.ai-bub', wait).innerHTML = md(j.answer || 'I did not get an answer back. Please try again.') + llmNote(j.llm) + trace(j.trace);
        history.push({ role: 'assistant', content: j.answer || '' });
      }
    } catch (e) {
      wait.classList.add('err'); $('.ai-bub', wait).innerHTML = md('Could not reach the dashboard server. Make sure the black Start_Dashboard window is still open.');
      history.pop();
    }
    busy = false; sendBtn.disabled = false; log.scrollTop = log.scrollHeight; input.focus();
  }
  function autosize() { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 140) + 'px'; }
  function banner() { const b = $('#aiBanner'); b.classList.remove('show'); b.innerHTML = ''; }
  async function status() {
    try {
      const j = await (await fetch('/api/chat/status')).json();
      $('#aiPill').textContent = 'AI Horde · ' + String(j.model || '').replace(/^koboldcpp\//, '');
    } catch (e) { $('#aiPill').textContent = 'AI unavailable'; }
    banner();
  }

  sendBtn.addEventListener('click', () => send(input.value));
  input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(input.value); } });
  input.addEventListener('input', autosize);
  $('#aiNew').addEventListener('click', () => { if (busy) return; history.length = 0; welcome(); input.focus(); });
  log.addEventListener('click', e => { const b = e.target.closest('[data-q]'); if (b) send(b.dataset.q); });
  welcome();

  /* ---------- navigation (adds one sidebar item; leaves the others alone) ---------- */
  const link = $('#aiNav');
  const active = () => location.hash === '#/assistant';
  function sync() {
    const on = active();
    main.classList.toggle('ai-on', on);
    link.classList.toggle('on', on);
    if (on) {
      nav.querySelectorAll('a').forEach(a => a.classList.remove('on'));
      document.title = 'AI Assistant · Indian Power Intelligence';
    }
  }
  new MutationObserver(() => { if (active() && nav.querySelector('a.on')) sync(); }).observe(nav, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
  window.addEventListener('hashchange', () => { sync(); if (active()) { status(); setTimeout(() => input.focus(), 50); } });
  sync(); status();
})();
