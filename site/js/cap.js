// The salary cap season by season, its big moves and what was paid around them. Used by both
// pages, shown in both views; each profile's salary chart marks the same moves (BG.isCapMove).
// A page sets BG.CAP in its core.js: how it names seasons and players, and which contracts
// count as new deals. Data: cap_history.json (one row per season; cap is null in a season
// with no cap, and change compares with the last season that had one, prev).
(function () {
  const { P } = BG;
  const JUMP = 10; // a rise of 10%+ in one season counts as a big move, as does a fall, a flat cap or no cap at all
  const TOP = '--dd-tradedfor', MID = '--dd-veteran';
  const C = () => BG.CAP;

  // cap rows by season
  let cmap = null, csrc = null;
  const all = () => { const d = dash.data('cap_history').data; return Array.isArray(d) ? d : null; };
  BG.capRow = (season) => {
    const d = all();
    if (!d) return null;
    if (csrc !== d) { csrc = d; cmap = new Map(d.map((r) => [r.season, r])); }
    return cmap.get(+season) || null;
  };
  BG.isCapMove = (c) => !!c && (c.cap == null || (c.change_pct != null && (c.change_pct >= JUMP || c.change_pct <= 0)));
  // "+34.5%", "−1.7%", "flat", "no cap"
  BG.capChange = (c, d = 1) => !c ? '—' : c.cap == null ? 'no cap' : c.change_pct == null ? '—' : c.change_pct === 0 ? 'flat'
    : (c.change_pct > 0 ? '+' : '−') + Math.abs(c.change_pct).toFixed(d) + '%';
  BG.capLine = (c) => {
    if (!c) return '';
    if (c.cap == null) return 'No salary cap';
    const prev = c.prev == null ? '' : C().label(c.prev);
    return 'Cap ' + BG.money(c.cap) + (c.change_pct == null ? '' : c.change_pct === 0 ? ', unchanged from ' + prev
      : ', ' + (c.change_pct > 0 ? 'up ' : 'down ') + Math.abs(c.change_pct).toFixed(1) + '% from ' + prev);
  };

  // the seasons shown: from the page's first season of stats to the current one
  const rows = () => {
    const d = all(), M = (dash.data('meta').data || [])[0];
    if (!d) return null;
    const first = M ? M.first_stats_season : 1999, last = M ? M.current_season : d3.max(d, (r) => r.season);
    return d.filter((r) => r.season >= first && r.season <= last);
  };
  // records since the cap began, for the big-moves list
  const records = () => {
    const d = (all() || []).filter((r) => r.change != null);
    if (!d.length) return {};
    const first = all()[0].season, best = (f) => d.reduce((a, r) => (f(r) > f(a) ? r : a));
    const out = {}, since = ' since the cap began in ' + C().label(first) + '.';
    const add = (r, t) => { out[r.season] = (out[r.season] ? out[r.season] + ' ' : '') + t + since; };
    add(best((r) => r.change), 'The biggest one-season rise in dollars');
    const pct = best((r) => r.change_pct);
    if (pct.season !== best((r) => r.change).season) add(pct, 'The biggest one-season rise in percent');
    const fall = best((r) => -r.change);
    if (fall.change < 0) add(fall, 'The biggest fall');
    return out;
  };
  const inWin = (r) => { const p = P(); return r.season >= +p.from && r.season <= +p.to; };
  const times = (a, b) => (a && b ? (b / a).toFixed(1) + '×' : '—');

  dash.draw('cap-note', (el) => {
    const shown = rows(), p = P(), T = C();
    if (!shown || !shown.length) { el.textContent = '—'; return; }
    const win = shown.filter(inWin).filter((r) => r.cap != null), a = win[0], b = win[win.length - 1];
    if (!a) { el.textContent = '—'; return; }
    const moves = shown.filter(inWin).filter(BG.isCapMove).length;
    let t = T.intro + ' ';
    if (a === b) t += T.label(a.season) + ': ' + BG.capLine(a) + '.';
    else {
      t += 'From ' + T.label(a.season) + ' to ' + T.label(b.season) + ' the cap went from ' + BG.money(a.cap) + ' to ' + BG.money(b.cap) + ' (' + times(a.cap, b.cap) + ')';
      if (a.top_salary && b.top_salary) t += (a.median && b.median ? ', ' : ' and ') + T.topWord + ' from ' + BG.money(a.top_salary) + ' to ' + BG.money(b.top_salary) + ' (' + times(a.top_salary, b.top_salary) + ')';
      if (a.median && b.median) t += ' and the median from ' + BG.money(a.median) + ' to ' + BG.money(b.median) + ' (' + times(a.median, b.median) + ')';
      t += '. Labels mark the ' + (moves === 1 ? 'season' : moves + ' seasons') + ' where the cap rose ' + JUMP + '% or more, fell or stayed flat' + (shown.some((r) => r.cap == null) ? ' (or there was none)' : '') + '.';
    }
    el.textContent = t + (+p.from > shown[0].season || +p.to < shown[shown.length - 1].season ? ' Seasons outside your filters are faded.' : '');
  });

  dash.draw('cap-legend', (el) => {
    const T = C(), item = (style, t, cls) => { const s = document.createElement('span'); const i = document.createElement('i'); i.className = cls || ''; Object.assign(i.style, style); s.append(i, t); return s; };
    el.replaceChildren(
      item({ background: 'var(--color-fg-muted)', opacity: 0.3, borderRadius: '2px' }, 'Salary cap'),
      item({ borderTopColor: 'var(' + TOP + ')', borderTopStyle: 'solid' }, T.topLabel, 'sw-line'),
      ...(T.median ? [item({ borderTopColor: 'var(' + MID + ')' }, 'Median salary', 'sw-line')] : []));
  });

  dash.draw('capchart', {
    mount: (el) => ({ svg: d3.select(el).append('svg').attr('role', 'img'), tip: d3.select(el).append('div').attr('class', 'bg-tip').attr('hidden', true) }),
    update: (el, { svg, tip }) => {
      const data = rows(), T = C();
      svg.selectAll('*').remove();
      if (!data || !data.length) { svg.attr('height', 40); return; }
      const W = el.clientWidth - 32 || 600, narrow = W < 520, H = narrow ? 240 : 300;
      const m = { top: 22, right: narrow ? 8 : 92, bottom: 24, left: 50 };
      svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', null)
        .attr('aria-label', 'Salary cap by season, ' + T.label(data[0].season) + ' to ' + T.label(data[data.length - 1].season) + ', with the ' + T.topLabel.toLowerCase() + (T.median ? ' and the median salary' : ''));
      const x = d3.scaleBand().domain(data.map((r) => r.season)).range([m.left, W - m.right]).paddingInner(0.18).paddingOuter(0.1);
      const y = d3.scaleLinear().domain([0, d3.max(data, (r) => Math.max(r.cap || 0, r.top_salary || 0))]).nice().range([H - m.bottom, m.top]);
      svg.append('g').attr('class', 'grid').selectAll('line').data(y.ticks(5)).join('line').attr('x1', m.left).attr('x2', W - m.right).attr('y1', y).attr('y2', y);
      svg.append('g').attr('class', 'axis').attr('transform', `translate(${m.left},0)`).call(d3.axisLeft(y).ticks(5).tickFormat((v) => (v ? '$' + v / 1e6 + 'M' : '$0')));
      const every = Math.ceil(data.length / Math.max(1, Math.floor((W - m.left - m.right) / 40)));
      svg.append('g').attr('class', 'axis').attr('transform', `translate(0,${H - m.bottom})`)
        .call(d3.axisBottom(x).tickValues(data.map((r) => r.season).filter((v, i) => i % every === 0)).tickFormat(T.tick));
      const cx = (r) => x(r.season) + x.bandwidth() / 2, fade = (r) => (inWin(r) ? 1 : 0.35);

      // the cap: one bar a season, stronger where it made a big move
      const capped = data.filter((r) => r.cap != null);
      svg.append('g').selectAll('rect').data(capped).join('rect')
        .attr('x', (r) => x(r.season)).attr('width', x.bandwidth()).attr('rx', 2)
        .attr('y', (r) => y(r.cap)).attr('height', (r) => Math.max(1, y(0) - y(r.cap)))
        .style('fill', 'var(--color-fg-muted)').style('fill-opacity', (r) => (BG.isCapMove(r) ? 0.5 : 0.22)).style('opacity', fade);
      svg.append('g').selectAll('text').data(data.filter((r) => BG.isCapMove(r) && (x.step() >= 30 || r.cap == null || r.change_pct >= 20 || r.change_pct < 0))).join('text')
        .attr('class', 'lbl').attr('x', cx).attr('y', (r) => (r.cap == null ? y(0) - 5 : y(r.cap) - 5)).attr('text-anchor', 'middle').style('font-size', '10px').style('opacity', fade)
        .text((r) => BG.capChange(r, 0));

      // the highest (and median) pay
      const line = (k, color, dash_, dots, name) => {
        const pts = data.filter((r) => r[k] != null);
        if (pts.length < 2) return;
        svg.append('path').datum(pts).attr('fill', 'none').style('stroke', 'var(' + color + ')').attr('stroke-width', 2).attr('stroke-linejoin', 'round')
          .attr('stroke-dasharray', dash_ || null).attr('d', d3.line().x(cx).y((r) => y(r[k])));
        if (dots) svg.append('g').selectAll('circle').data(pts).join('circle').attr('cx', cx).attr('cy', (r) => y(r[k])).attr('r', 2.5)
          .style('fill', 'var(' + color + ')').style('stroke', 'var(--color-bg)').attr('stroke-width', 1).style('opacity', fade);
        const end = pts[pts.length - 1];
        if (!narrow) svg.append('text').attr('class', 'lbl').attr('x', cx(end) + 8).attr('y', y(end[k]) + 4).style('font-size', '11px').text(name + ' ' + BG.money(end[k]));
      };
      line('top_salary', TOP, null, true, 'Highest');
      if (T.median) line('median', MID, '5 3', false, 'Median');

      // hover: the whole season column
      const hi = svg.append('rect').attr('y', m.top).attr('height', H - m.bottom - m.top).attr('width', x.step())
        .style('fill', 'var(--color-fg)').style('opacity', 0).attr('pointer-events', 'none');
      svg.append('g').selectAll('rect').data(data).join('rect').attr('x', (r) => x(r.season) - (x.step() - x.bandwidth()) / 2).attr('width', x.step())
        .attr('y', m.top).attr('height', H - m.bottom - m.top).style('fill', 'transparent')
        .on('pointerenter pointermove', (event, r) => {
          hi.attr('x', x(r.season) - (x.step() - x.bandwidth()) / 2).style('opacity', 0.05);
          tip.attr('hidden', null).html('');
          tip.append('b').text(T.label(r.season));
          tip.append('div').text(BG.capLine(r));
          if (r.top_salary) tip.append('div').text(T.topLabel + ': ' + BG.money(r.top_salary) + (r.top_player ? ' (' + r.top_player + (r.cap ? ', ' + BG.pct(100 * r.top_salary / r.cap) + ' of the cap' : '') + ')' : ''));
          if (r.median) tip.append('div').text('Median salary: ' + BG.money(r.median) + ' across ' + BG.num(r.paid) + ' paid players');
          if (r.max_n != null) tip.append('div').text(BG.num(r.max_n) + ' paid at max level (' + T.maxShare() + '%+ of the cap)');
          if (r.note) tip.append('div').attr('class', 'bg-tip-note').text(r.note);
          BG.tipAt(tip, el, event);
        }).on('pointerleave', () => { hi.style('opacity', 0); tip.attr('hidden', true); });
    }
  });

  // the big moves, oldest first, each with the biggest deals that started that season
  dash.draw('cap-moves', (ul) => {
    const data = rows(), K = dash.data('contracts').data, T = C(), rec = records();
    ul.replaceChildren();
    if (!data) return;
    const moves = data.filter((r) => inWin(r) && (BG.isCapMove(r) || r.note || rec[r.season]));
    if (!moves.length) { const li = document.createElement('li'); li.className = 'bg-empty'; li.textContent = 'The cap made no big move in these seasons.'; ul.append(li); return; }
    const deals = d3.group(Array.isArray(K) ? K.filter((c) => c.apy && T.newDeal(c)) : [], T.first);
    for (const r of moves) {
      const li = document.createElement('li'), left = document.createElement('div'), right = document.createElement('span');
      const head = document.createElement('div'), b = document.createElement('b');
      b.textContent = T.label(r.season);
      head.append(b, ' · ' + (r.cap == null ? 'No salary cap' : 'Cap ' + BG.money(r.cap) + (r.prev == null ? '' : (r.change ? ', ' + (r.change > 0 ? '+' : '−') + BG.money(Math.abs(r.change)) + ' from ' : ', the same as ') + T.label(r.prev))));
      left.append(head);
      const text = [r.note, rec[r.season]].filter(Boolean).join(' ');
      if (text) { const n = document.createElement('div'); n.className = 'bg-sub'; n.textContent = text; left.append(n); }
      const seen = new Set(), top = (deals.get(r.season) || []).slice().sort((a, c) => c.apy - a.apy).filter((c) => !seen.has(T.pid(c)) && seen.add(T.pid(c))).slice(0, 3);
      if (top.length) {
        const d = document.createElement('div'); d.className = 'bg-sub';
        d.append(T.dealsWord + ': ');
        top.forEach((c, i) => {
          const btn = document.createElement('button'); btn.type = 'button'; btn.className = 'bg-link bg-qblink'; btn.textContent = c.player; btn.onclick = () => BG.open(T.pid(c));
          d.append(i ? ', ' : '', btn, ' ' + BG.money(c.apy) + ' a year' + (c.apy_pct_of_cap && r.cap != null ? ' (' + BG.pct(c.apy_pct_of_cap) + ' of the cap)' : ''));
        });
        left.append(d);
      }
      right.className = 'num bg-capmove ' + (r.change_pct > 0 ? 'up' : 'down');
      right.textContent = BG.capChange(r);
      li.append(left, right);
      ul.append(li);
    }
  });

  // every season, as a table: the chart's table view
  dash.draw('cap-table', (tb) => {
    const data = rows(), T = C();
    tb.replaceChildren();
    if (!data) return;
    for (const r of data.slice().reverse()) {
      const tr = tb.insertRow();
      if (!inWin(r)) tr.className = 'bg-faded';
      const add = (t, cls) => { const td = tr.insertCell(); td.textContent = t; if (cls) td.className = cls; };
      add(T.label(r.season)); add(r.cap == null ? 'None' : BG.money(r.cap), 'num'); add(BG.capChange(r), 'num');
      add(r.top_salary ? BG.money(r.top_salary) : '—', 'num'); add(r.top_player || '—', 'bg-hide-sm');
      if (T.median) { add(r.median ? BG.money(r.median) : '—', 'num'); add(r.max_n == null ? '—' : BG.num(r.max_n), 'num bg-hide-sm'); }
    }
  });
})();
