// NBA page: the salary cap season by season, its big moves and what the league paid around them.
// Shown in both views; the player profile's salary chart marks the same moves (BG.capMoves).
(function () {
  const { P } = BG;
  const JUMP = 10; // a rise of 10%+ in one season counts as a big move, as does a fall or a flat cap
  const RISE = '--dd-tradedfor', MID = '--dd-veteran';
  const ROOKIE = new Set(['Rookie scale', 'Two-way', 'Drafted (2nd round)']);

  // cap rows by season, from cap_history.json
  let cmap = null, csrc = null;
  BG.capRow = (season) => {
    const d = dash.data('cap_history').data;
    if (!Array.isArray(d)) return null;
    if (csrc !== d) { csrc = d; cmap = new Map(d.map((r) => [r.season, r])); }
    return cmap.get(+season) || null;
  };
  BG.isCapMove = (c) => !!c && c.change_pct != null && (c.change_pct >= JUMP || c.change_pct <= 0);
  // "+34.5%", "-1.7%", "flat"
  BG.capChange = (c, d = 1) => c == null || c.change_pct == null ? '—' : c.change_pct === 0 ? 'flat' : (c.change_pct > 0 ? '+' : '−') + Math.abs(c.change_pct).toFixed(d) + '%';
  BG.capLine = (c) => {
    if (!c) return '';
    const prev = BG.season(c.season - 1);
    return 'Cap ' + BG.money(c.cap) + (c.change_pct == null ? '' : c.change_pct === 0 ? ', unchanged from ' + prev : ', ' + (c.change_pct > 0 ? 'up ' : 'down ') + Math.abs(c.change_pct).toFixed(1) + '% from ' + prev);
  };

  const rows = () => {
    const d = dash.data('cap_history').data, M = (dash.data('meta').data || [])[0];
    if (!Array.isArray(d)) return null;
    const first = M ? M.first_season : 1999, last = M ? M.current_season : d3.max(d, (r) => r.season);
    return d.filter((r) => r.season >= first && r.season <= last);
  };
  const inWin = (r) => { const p = P(); return r.season >= +p.from && r.season <= +p.to; };
  const times = (a, b) => (a && b ? (b / a).toFixed(1) + '×' : '—');

  dash.draw('cap-note', (el) => {
    const all = rows(), p = P();
    if (!all || !all.length) { el.textContent = '—'; return; }
    const win = all.filter(inWin), a = win[0], b = win[win.length - 1];
    if (!a) { el.textContent = '—'; return; }
    const moves = win.filter(BG.isCapMove).length;
    let t = 'The salary cap each season (bars), beside the most any player was paid and the median salary (lines). ';
    if (a === b) t += BG.season(a.season) + ': ' + BG.capLine(a) + '.';
    else {
      t += 'From ' + BG.season(a.season) + ' to ' + BG.season(b.season) + ' the cap went from ' + BG.money(a.cap) + ' to ' + BG.money(b.cap) + ' (' + times(a.cap, b.cap) + ')';
      if (a.top_salary && b.top_salary) t += ', the top salary from ' + BG.money(a.top_salary) + ' to ' + BG.money(b.top_salary) + ' (' + times(a.top_salary, b.top_salary) + ')';
      if (a.median && b.median) t += ' and the median from ' + BG.money(a.median) + ' to ' + BG.money(b.median) + ' (' + times(a.median, b.median) + ')';
      t += '. Labels mark the ' + (moves === 1 ? 'season' : moves + ' seasons') + ' where the cap rose ' + JUMP + '% or more, fell or stayed flat.';
    }
    el.textContent = t + (+p.from > all[0].season || +p.to < all[all.length - 1].season ? ' Seasons outside your filters are faded.' : '');
  });

  dash.draw('cap-legend', (el) => {
    const item = (style, t, cls) => { const s = document.createElement('span'); const i = document.createElement('i'); i.className = cls || ''; Object.assign(i.style, style); s.append(i, t); return s; };
    el.replaceChildren(
      item({ background: 'var(--color-fg-muted)', opacity: 0.3, borderRadius: '2px' }, 'Salary cap'),
      item({ borderTopColor: 'var(' + RISE + ')', borderTopStyle: 'solid' }, 'Highest salary', 'sw-line'),
      item({ borderTopColor: 'var(' + MID + ')' }, 'Median salary', 'sw-line'));
  });

  dash.draw('capchart', {
    mount: (el) => ({ svg: d3.select(el).append('svg').attr('role', 'img'), tip: d3.select(el).append('div').attr('class', 'bg-tip').attr('hidden', true) }),
    update: (el, { svg, tip }) => {
      const data = rows(), M = (dash.data('meta').data || [])[0];
      svg.selectAll('*').remove();
      if (!data || !data.length) { svg.attr('height', 40); return; }
      const W = el.clientWidth - 32 || 600, narrow = W < 520, H = narrow ? 240 : 300;
      const m = { top: 22, right: narrow ? 8 : 92, bottom: 24, left: 50 };
      svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', null)
        .attr('aria-label', 'Salary cap by season, ' + BG.season(data[0].season) + ' to ' + BG.season(data[data.length - 1].season) + ', with the highest and median salary');
      const x = d3.scaleBand().domain(data.map((r) => r.season)).range([m.left, W - m.right]).paddingInner(0.18).paddingOuter(0.1);
      const y = d3.scaleLinear().domain([0, d3.max(data, (r) => Math.max(r.cap, r.top_salary || 0))]).nice().range([H - m.bottom, m.top]);
      svg.append('g').attr('class', 'grid').selectAll('line').data(y.ticks(5)).join('line').attr('x1', m.left).attr('x2', W - m.right).attr('y1', y).attr('y2', y);
      svg.append('g').attr('class', 'axis').attr('transform', `translate(${m.left},0)`).call(d3.axisLeft(y).ticks(5).tickFormat((v) => (v ? '$' + v / 1e6 + 'M' : '$0')));
      const every = Math.ceil(data.length / Math.max(1, Math.floor((W - m.left - m.right) / 40)));
      svg.append('g').attr('class', 'axis').attr('transform', `translate(0,${H - m.bottom})`)
        .call(d3.axisBottom(x).tickValues(data.map((r) => r.season).filter((v, i) => i % every === 0)).tickFormat((v) => "'" + String((+v + 1) % 100).padStart(2, '0')));
      const cx = (r) => x(r.season) + x.bandwidth() / 2, fade = (r) => (inWin(r) ? 1 : 0.35);

      // the cap: one bar a season, stronger where it made a big move
      svg.append('g').selectAll('rect').data(data).join('rect')
        .attr('x', (r) => x(r.season)).attr('width', x.bandwidth()).attr('rx', 2)
        .attr('y', (r) => y(r.cap)).attr('height', (r) => Math.max(1, y(0) - y(r.cap)))
        .style('fill', 'var(--color-fg-muted)').style('fill-opacity', (r) => (BG.isCapMove(r) ? 0.5 : 0.22)).style('opacity', fade);
      svg.append('g').selectAll('text').data(data.filter((r) => BG.isCapMove(r) && (x.step() >= 30 || r.change_pct >= 20 || r.change_pct < 0))).join('text')
        .attr('class', 'lbl').attr('x', cx).attr('y', (r) => y(r.cap) - 5).attr('text-anchor', 'middle').style('font-size', '10px').style('opacity', fade)
        .text((r) => BG.capChange(r, 0));

      // the highest and the median salary
      const line = (k, color, dash_, dots) => {
        const pts = data.filter((r) => r[k] != null);
        if (pts.length < 2) return;
        svg.append('path').datum(pts).attr('fill', 'none').style('stroke', 'var(' + color + ')').attr('stroke-width', 2).attr('stroke-linejoin', 'round')
          .attr('stroke-dasharray', dash_ || null).attr('d', d3.line().x(cx).y((r) => y(r[k])));
        if (dots) svg.append('g').selectAll('circle').data(pts).join('circle').attr('cx', cx).attr('cy', (r) => y(r[k])).attr('r', 2.5)
          .style('fill', 'var(' + color + ')').style('stroke', 'var(--color-bg)').attr('stroke-width', 1).style('opacity', fade);
        const end = pts[pts.length - 1];
        if (!narrow) svg.append('text').attr('class', 'lbl').attr('x', cx(end) + 8).attr('y', y(end[k]) + 4).style('font-size', '11px')
          .text((k === 'top_salary' ? 'Highest ' : 'Median ') + BG.money(end[k]));
      };
      line('top_salary', RISE, null, true);
      line('median', MID, '5 3', false);

      // hover: the whole season column
      const hi = svg.append('rect').attr('y', m.top).attr('height', H - m.bottom - m.top).attr('width', x.step())
        .style('fill', 'var(--color-fg)').style('opacity', 0).attr('pointer-events', 'none');
      svg.append('g').selectAll('rect').data(data).join('rect').attr('x', (r) => x(r.season) - (x.step() - x.bandwidth()) / 2).attr('width', x.step())
        .attr('y', m.top).attr('height', H - m.bottom - m.top).style('fill', 'transparent')
        .on('pointerenter pointermove', (event, r) => {
          hi.attr('x', x(r.season) - (x.step() - x.bandwidth()) / 2).style('opacity', 0.05);
          tip.attr('hidden', null).html('');
          tip.append('b').text(BG.season(r.season));
          tip.append('div').text(BG.capLine(r));
          if (r.top_salary) tip.append('div').text('Highest salary: ' + BG.money(r.top_salary) + (r.top_player ? ' (' + r.top_player + ', ' + BG.pct(100 * r.top_salary / r.cap) + ' of the cap)' : ''));
          if (r.median) tip.append('div').text('Median salary: ' + BG.money(r.median) + ' across ' + BG.num(r.paid) + ' paid players');
          if (r.max_n != null) tip.append('div').text(BG.num(r.max_n) + ' paid at max level (' + (M ? M.max_share : 22) + '%+ of the cap)');
          if (r.note) tip.append('div').attr('class', 'bg-tip-note').text(r.note);
          BG.tipAt(tip, el, event);
        }).on('pointerleave', () => { hi.style('opacity', 0); tip.attr('hidden', true); });
    }
  });

  // the big moves, oldest first, each with the biggest deals that started that season
  dash.draw('cap-moves', (ul) => {
    const data = rows(), C = dash.data('contracts').data;
    ul.replaceChildren();
    if (!data) return;
    const moves = data.filter((r) => inWin(r) && (BG.isCapMove(r) || r.note));
    if (!moves.length) { const li = document.createElement('li'); li.className = 'bg-empty'; li.textContent = 'The cap made no big move in these seasons.'; ul.append(li); return; }
    const deals = d3.group(Array.isArray(C) ? C.filter((c) => c.apy && !ROOKIE.has(c.contract_type)) : [], (c) => c.first);
    for (const r of moves) {
      const li = document.createElement('li'), left = document.createElement('div'), right = document.createElement('span');
      const head = document.createElement('div'), b = document.createElement('b');
      b.textContent = BG.season(r.season);
      head.append(b, ' · Cap ' + BG.money(r.cap) + (r.change ? ', ' + (r.change > 0 ? '+' : '−') + BG.money(Math.abs(r.change)) + ' from ' : ', the same as ') + BG.season(r.season - 1));
      left.append(head);
      if (r.note) { const n = document.createElement('div'); n.className = 'bg-sub'; n.textContent = r.note; left.append(n); }
      const top = (deals.get(r.season) || []).slice().sort((a, c) => c.apy - a.apy).slice(0, 3);
      if (top.length) {
        const d = document.createElement('div'); d.className = 'bg-sub';
        d.append('Biggest deals starting that season: ');
        top.forEach((c, i) => {
          const btn = document.createElement('button'); btn.type = 'button'; btn.className = 'bg-link bg-qblink'; btn.textContent = c.player; btn.onclick = () => BG.open(c.pid);
          d.append(i ? ', ' : '', btn, ' ' + BG.money(c.apy) + ' a year (' + BG.pct(c.apy_pct_of_cap) + ' of the cap)');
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
    const data = rows();
    tb.replaceChildren();
    if (!data) return;
    for (const r of data.slice().reverse()) {
      const tr = tb.insertRow();
      if (!inWin(r)) tr.className = 'bg-faded';
      const add = (t, cls) => { const td = tr.insertCell(); td.textContent = t; if (cls) td.className = cls; };
      add(BG.season(r.season)); add(BG.money(r.cap), 'num'); add(BG.capChange(r), 'num');
      add(r.top_salary ? BG.money(r.top_salary) : '—', 'num'); add(r.top_player || '—', 'bg-hide-sm');
      add(r.median ? BG.money(r.median) : '—', 'num'); add(r.max_n == null ? '—' : BG.num(r.max_n), 'num bg-hide-sm');
    }
  });
})();
