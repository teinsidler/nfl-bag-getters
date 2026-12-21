// NBA page: one player's profile (tiles, salary and production by season, game log, contracts, dead money).
// Mirrors js/views/qb-detail.js.
(function () {
  const { P, MONEY, PERF } = BG;
  const mine = (id) => { const d = dash.data(id), q = P().player; return d.status === 'ok' && Array.isArray(d.data) && q ? d.data.filter((r) => r.pid === q) : null; };
  const inWin = (r) => { const p = P(); return r.season >= +p.from && r.season <= +p.to && BG.classOk(r.cls, p); };
  const ROLE = { starter: 'Starter', rotation: 'Rotation', bench: 'Bench', inactive: 'Didn’t play', dead: 'Dead money' };
  const DEAL = { rookie: 'Rookie', max: 'Max', veteran: 'Veteran', minimum: 'Minimum', unknown: 'No pay' };
  const per = (v, g, d = 1) => g ? BG.num(v / g, d) : '—';
  // Basketball-Reference award codes: winners (-1) and team selections; vote finishes below first are left out
  const WON = { MVP: 'MVP', DPOY: 'Defensive Player of the Year', ROY: 'Rookie of the Year', '6MOY': 'Sixth Man of the Year', MIP: 'Most Improved', CPOY: 'Clutch Player of the Year' };
  const TEAM = { NBA: 'All-NBA', DEF: 'All-Defensive', ROOK: 'All-Rookie' };
  const ORD = { 1: '1st', 2: '2nd', 3: '3rd' };
  const AWARD = (a) => {
    if (a === 'AS') return 'All-Star';
    let m = /^([A-Z0-9]+)-1$/.exec(a); if (m && WON[m[1]]) return WON[m[1]];
    m = /^(NBA|DEF|ROOK)(\d)$/.exec(a); if (m) return TEAM[m[1]] + ' ' + (ORD[m[2]] || m[2]) + ' team';
    return null;
  };

  // one row per season (a season split between teams adds up; the team shown is where he played most)
  const bySeason = () => {
    const rows = mine('seasons');
    if (!rows) return null;
    return d3.rollups(rows, (v) => {
      const o = { season: v[0].season, rows: v, teams: v.slice().sort((a, b) => (b.g || 0) - (a.g || 0) || (b.salary || 0) - (a.salary || 0)).map((r) => r.team) };
      for (const k of ['salary', 'cap_pct', 'g', 'gs', 'mp', 'pts', 'trb', 'ast', 'stl', 'blk', 'tov', 'fg3', 'ws', 'vorp', 'po_g', 'po_gs', 'po_mp', 'po_pts', 'po_trb', 'po_ast', 'po_stl', 'po_blk', 'po_tov', 'po_fg3', 'po_ws', 'po_vorp']) o[k] = d3.sum(v, (r) => r[k] || 0);
      o.cls = (v.find((r) => r.role !== 'dead') || v[0]).cls; o.paid = v.some((r) => r.paid); o.f = v[0].f;
      o.dead = d3.sum(v.filter((r) => r.role === 'dead'), (r) => r.salary || 0);
      o.roles = [...new Set(v.map((r) => r.role))];
      o.awards = v.map((r) => r.awards).filter(Boolean).join(',');
      o.title = v.some((r) => r.title); o.finals = v.some((r) => r.finals);
      return o;
    }, (r) => r.season).map(([, o]) => o).sort((a, b) => a.season - b.season);
  };
  const totals = () => { const L = dash.data('leaders'), q = P().player; return L.status === 'ok' && Array.isArray(L.data) ? L.data.find((r) => r.pid === q) || null : null; };

  dash.draw('pl-name', (el) => { const pl = BG.pl(P().player); el.textContent = pl ? pl.player : '—'; });
  dash.draw('pl-entry', (el) => {
    const r = BG.pl(P().player);
    if (!r) { el.textContent = '—'; return; }
    const w = BG.where(r.pid);
    el.replaceChildren(
      r.position ? r.position + ' · ' : '',
      BG.span(r.entry || 'Entry unknown', 'players', 'entry', w),
      r.college ? ' · ' + r.college : '',
      ' · Career earnings ', BG.span(BG.money(r.career_earnings), 'players', 'career_earnings', w)
    );
    if (r.all_star) el.append(' · ' + r.all_star + '× All-Star');
    if (r.current_team) el.append(' · Now with the ' + r.current_team + (r.current_contract ? ' (' + r.current_contract + ')' : ''));
  });

  dash.draw('pl-tiles', (el) => {
    const r = totals(), p = P();
    el.replaceChildren();
    if (!r) { const e = document.createElement('p'); e.className = 'bg-empty'; e.textContent = 'No paid seasons for this player in your selection. Widen the seasons or contract filter to see totals.'; el.append(e); return; }
    const w = BG.where(r.pid), g = r.g;
    const tiles = [
      ['Salary paid', BG.money(r.cash), 'cash'],
      ['In ' + BG.capYear + ' cap $', BG.money(r.cash_adj), 'cash_adj'],
      ['Share of the cap', BG.pct(r.cap_share), 'cap_share'],
      ['Dead money (after a waiver)', BG.money(r.dead), 'dead'],
      [PERF[p.perf].label + (p.part === 'reg' ? '' : ' (' + BG.PART[p.part] + ')'), BG.num(r.perf, BG.dec(p.perf)), 'perf'],
      [MONEY[p.money].short + ' per ' + PERF[p.perf].per, r.per_unit == null ? '—' : BG.unit(r.per_unit, p).split(' / ')[0], 'per_unit'],
      ['Win shares (reg / playoffs)', BG.num(r.ws, 1) + ' / ' + BG.num(r.po_ws, 1), 'ws'],
      ['VORP (reg / playoffs)', BG.num(r.vorp, 1) + ' / ' + BG.num(r.po_vorp, 1), 'vorp'],
      ['Points · rebounds · assists a game', g ? per(r.pts, g) + ' · ' + per(r.trb, g) + ' · ' + per(r.ast, g) : '—', 'pts'],
      ['Games (starts)', BG.num(r.g) + ' (' + BG.num(r.gs) + ')', 'g'],
      ['Seasons as a starter', BG.num(r.starter_seasons), 'starter_seasons'],
      ['Playoff games', r.po_g ? BG.num(r.po_g) : 'None', 'po_g'],
      ['Titles (won / Finals)', r.finals ? BG.num(r.titles) + ' / ' + BG.num(r.finals) : 'None', 'titles'],
      ['All-Star selections', r.all_star ? BG.num(r.all_star) : 'None', 'all_star']
    ];
    for (const [label, val, field] of tiles) {
      const d = document.createElement('div'); d.className = 'bg-tile';
      d.append(BG.span(label, null, null, null, 'bg-tile-label'), BG.span(val, 'leaders', field, w, 'bg-big'));
      el.append(d);
    }
  });

  dash.draw('pl-verdict', (el) => {
    const r = totals(), rate = BG.rate(), p = P();
    if (!r || !rate || r.per_unit == null || !rate.rate) { el.textContent = ''; return; }
    const ratio = r.per_unit / rate.rate, rows = BG.ranked() || [];
    const rank = BG.bagSort(rows, p).findIndex((x) => x.pid === r.pid);
    const word = BG.inv(p) ? (ratio >= 1 ? ratio.toFixed(1) + '× the league rate (fewer turnovers for the money)' : Math.round((1 - ratio) * 100) + '% below the league rate (more turnovers for the money)')
      : ratio >= 1 ? ratio.toFixed(1) + '× the league rate' : Math.round((1 - ratio) * 100) + '% below the league rate';
    el.textContent = `${r.player} cost ${BG.unit(r.per_unit, p)} in ${BG.range(p)}, ${word}` +
      (rank >= 0 ? `, ranking ${rank + 1} of ${rows.length} for bag getting.` : ' (not ranked: below the minutes minimum or outside the filters).');
  });

  // capMarks: shade the seasons where the salary cap rose 10%+, fell or stayed flat, labelled with the change
  function seasonChart(el, made, valueOf, fmt, colorOf, label, capMarks) {
    const { svg, tip } = made;
    svg.selectAll('*').remove();
    const rows = bySeason();
    if (!rows || !rows.length) { svg.attr('height', 30); return; }
    const W = el.clientWidth || 600, H = capMarks ? 192 : 180, m = { top: capMarks ? 20 : 8, right: 8, bottom: 22, left: 52 };
    svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', null).attr('aria-label', label);
    const x = d3.scaleBand().domain(rows.map((r) => r.season)).range([m.left, W - m.right]).padding(0.2);
    const vals = rows.map(valueOf).filter((v) => v != null);
    if (!vals.some((v) => v)) { svg.attr('height', 0); return; }
    const lo = Math.min(0, d3.min(vals) ?? 0), hi = Math.max(0, d3.max(vals) ?? 1);
    const y = d3.scaleLinear().domain([lo, hi || 1]).nice().range([H - m.bottom, m.top]);
    svg.append('g').attr('class', 'grid').selectAll('line').data(y.ticks(4)).join('line').attr('x1', m.left).attr('x2', W - m.right).attr('y1', y).attr('y2', y);
    svg.append('g').attr('class', 'axis').attr('transform', `translate(${m.left},0)`).call(d3.axisLeft(y).ticks(4).tickFormat(fmt));
    const every = Math.ceil(rows.length / Math.max(1, Math.floor((W - m.left) / 42)));
    svg.append('g').attr('class', 'axis').attr('transform', `translate(0,${y(0)})`).call(d3.axisBottom(x).tickValues(rows.map((r) => r.season).filter((v, i) => i % every === 0)).tickFormat((v) => "'" + String((+v + 1) % 100).padStart(2, '0')));
    if (capMarks) {
      const marks = rows.filter((r) => BG.isCapMove(BG.capRow(r.season)));
      const g = svg.append('g');
      g.selectAll('rect').data(marks).join('rect').attr('class', 'bg-capmark').attr('x', (r) => x(r.season) - x.step() * x.paddingInner() / 2).attr('width', x.step())
        .attr('y', m.top - 14).attr('height', H - m.bottom - m.top + 14);
      if (x.step() >= 24) g.selectAll('text').data(marks).join('text').attr('class', 'bg-capmark-lbl').attr('x', (r) => x(r.season) + x.bandwidth() / 2).attr('y', m.top - 4)
        .attr('text-anchor', 'middle').text((r) => BG.capChange(BG.capRow(r.season), 0));
    }
    const bw = Math.min(x.bandwidth(), 36);
    svg.append('g').selectAll('rect').data(rows.filter((r) => valueOf(r) != null)).join('rect')
      .attr('x', (r) => x(r.season) + (x.bandwidth() - bw) / 2).attr('width', bw)
      .attr('y', (r) => y(Math.max(0, valueOf(r)))).attr('height', (r) => Math.max(1, Math.abs(y(valueOf(r)) - y(0))))
      .attr('rx', 2).style('fill', colorOf).style('opacity', (r) => inWin(r) ? 1 : 0.3)
      .on('pointerenter pointermove', (event, r) => {
        tip.attr('hidden', null).html('');
        tip.append('b').text(BG.season(r.season) + ' · ' + r.teams.join(', '));
        tip.append('div').text(r.paid ? 'Salary ' + BG.money(r.salary) + ' (' + BG.pct(r.cap_pct) + ' of the cap) · ' + BG.DEAL_LABEL[r.cls] : 'No salary on record');
        if (r.dead) tip.append('div').text('Dead money ' + BG.money(r.dead) + ' (paid after a waiver)');
        if (capMarks) { const c = BG.capRow(r.season); if (c) tip.append('div').text(BG.capLine(c)); }
        tip.append('div').text(r.g ? BG.num(r.g) + ' games · ' + per(r.pts, r.g) + ' pts · ' + per(r.trb, r.g) + ' reb · ' + per(r.ast, r.g) + ' ast' : 'No games');
        tip.append('div').text(BG.num(r.ws, 1) + ' WS · ' + BG.num(r.vorp, 1) + ' VORP' + (r.po_g ? ' · playoffs ' + r.po_g + ' G, ' + BG.num(r.po_ws, 1) + ' WS' : '') + (r.title ? ' · won the title' : r.finals ? ' · reached the Finals' : ''));
        BG.tipAt(tip, el, event);
      }).on('pointerleave', () => tip.attr('hidden', true));
  }
  const mountChart = (el) => ({ svg: d3.select(el).append('svg').attr('role', 'img'), tip: d3.select(el).append('div').attr('class', 'bg-tip').attr('hidden', true) });
  const dealColor = (r) => 'var(' + BG.DEAL_VAR[r.cls] + ')';

  dash.draw('pl-money-note', (el) => {
    const M = (dash.data('meta').data || [])[0];
    el.textContent = 'Salary each season, colored by deal: sage a rookie deal, amber max-level pay (' + (M ? M.max_share : 22) + '%+ of the cap), slate a veteran deal, violet near-minimum pay. Shaded seasons are ones where the salary cap rose 10% or more, fell or stayed flat; the label gives the change. Seasons your filters leave out are faded.';
  });
  dash.draw('pl-money', { mount: mountChart, update: (el, made) => seasonChart(el, made, (r) => r.paid ? r.salary : null, (v) => BG.money(v).replace('.00', ''), dealColor, 'Salary by season', true) });
  dash.draw('pl-perf-title', (el) => { const p = P(); el.textContent = PERF[p.perf].label + ' by season' + (p.part === 'reg' ? '' : ' (' + BG.PART[p.part] + ')'); });
  dash.draw('pl-perf', { mount: mountChart, update: (el, made) => {
    const p = P(), v = (r) => BG.perfOf(r, p.perf, p.part);
    seasonChart(el, made, v, BG.tick, (r) => (!PERF[p.perf].inverse && v(r) < 0) ? 'var(--bg-accent)' : 'var(--cds-chart-muted, var(--color-fg-muted))', PERF[p.perf].label + ' by season');
  } });

  dash.draw('pl-seasons', (tb) => {
    const rows = mine('seasons');
    tb.replaceChildren();
    if (!rows) return;
    if (!rows.length) { const td = tb.insertRow().insertCell(); td.colSpan = 14; td.className = 'bg-empty'; td.textContent = 'No seasons on record.'; return; }
    rows.sort((a, b) => b.season - a.season || (b.g || 0) - (a.g || 0)).forEach((r) => {
      const tr = tb.insertRow(); tr.dataset.key = r.pid + ',' + r.season + ',' + r.code;
      if (!inWin(r)) tr.style.opacity = '0.55';
      const g = r.g || 0;
      const aw = (r.awards ? r.awards.split(',').map(AWARD).filter(Boolean) : []).concat(r.title ? ['Won the title'] : r.finals ? ['Reached the Finals'] : []);
      const cells = [
        [BG.season(r.season)], [r.team, 'bg-hide-sm'], [null], [r.salary ? BG.money(r.salary) : '—', 'num'], [r.cap_pct ? BG.pct(r.cap_pct) : '—', 'num bg-hide-sm'],
        [ROLE[r.role] || r.role, 'bg-hide-sm'], [g ? BG.num(g) + (r.gs ? ' (' + r.gs + ')' : '') : '0', 'num'], [per(r.mp, g), 'num bg-hide-sm'], [per(r.pts, g), 'num'],
        [per(r.trb, g), 'num bg-hide-sm'], [per(r.ast, g), 'num bg-hide-sm'], [g ? BG.num(r.ws, 1) : '—', 'num'], [g ? BG.num(r.vorp, 1) : '—', 'num bg-hide-sm'],
        [r.po_g ? r.po_g + ' G · ' + BG.num(r.po_ws, 1) + ' WS' : '—', 'num bg-hide-sm']
      ];
      cells.forEach(([t, cls], i) => {
        const td = tr.insertCell(); if (cls) td.className = cls;
        if (i === 2) { const c = document.createElement('span'); c.className = 'bg-chip ' + r.cls; c.textContent = DEAL[r.cls] || r.cls; td.append(c); }
        else td.textContent = t;
        if (i === 0 && aw.length) td.append(BG.span(aw.join(', '), null, null, null, 'bg-meta'));
        if (i === 5 && r.role === 'dead' && r.waived) td.title = 'Waived ' + r.waived;
      });
    });
  });

  dash.draw('pl-contracts', (tb) => {
    const rows = mine('contracts');
    tb.replaceChildren();
    if (!rows) return;
    if (!rows.length) { const td = tb.insertRow().insertCell(); td.colSpan = 7; td.className = 'bg-empty'; td.textContent = 'No contracts on record.'; return; }
    for (const c of rows.sort((a, b) => b.year_signed - a.year_signed)) {
      const tr = tb.insertRow(); tr.dataset.key = c.contract_id;
      const add = (t, cls) => { const td = tr.insertCell(); if (cls) td.className = cls; td.textContent = t; return td; };
      add(BG.season(c.year_signed));
      add(c.team || '—');
      const chip = document.createElement('span'); chip.className = 'bg-chip ' + (c.contract_type === 'Not on record' ? 'unknown' : c.contract_class); chip.textContent = c.contract_type + (c.status === 'Traded' ? ' (traded)' : c.status === 'Waived' ? ' (waived)' : '');
      const td = add(''); td.append(chip);
      if (c.status === 'Current') {
        const bits = [c.terms, c.future ? BG.money(c.future) + ' still to come over ' + c.future_seasons + ' season' + (c.future_seasons === 1 ? '' : 's') : '', c.options ? 'options: ' + c.options : ''].filter(Boolean);
        if (bits.length) td.append(BG.span(bits.join(' · '), null, null, null, 'bg-meta'));
      }
      add(c.seasons + (c.status === 'Current' ? ' so far' : ''), 'num bg-hide-sm');
      add(BG.money(c.apy), 'num'); add(BG.pct(c.apy_pct_of_cap), 'num bg-hide-sm'); add(BG.money(c.inflated_apy), 'num');
    }
  });

  dash.draw('pl-dead', (ul) => {
    const rows = mine('seasons');
    ul.replaceChildren();
    if (!rows) return;
    const dead = rows.filter((r) => r.role === 'dead' && r.salary).sort((a, b) => a.season - b.season);
    if (!dead.length) { const li = document.createElement('li'); li.className = 'bg-empty'; li.textContent = 'No dead money on record.'; ul.append(li); return; }
    const d = (s) => s ? new Date(s + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }) : '';
    for (const r of dead) {
      const li = document.createElement('li'), left = document.createElement('span');
      left.append(r.team + ' ' + BG.season(r.season), BG.span((r.waived ? 'waived ' + d(r.waived) : 'waived') + ' · ' + DEAL[r.cls].toLowerCase() + ' pay', null, null, null, 'bg-meta'));
      li.append(left, BG.span(BG.money(r.salary), 'seasons', 'salary', BG.where(r.pid) + '&season=' + r.season, 'num'));
      ul.append(li);
    }
    const li = document.createElement('li'); li.style.fontWeight = '600';
    li.append('Total', BG.span(BG.money(d3.sum(dead, (r) => r.salary)), null, null, null, 'num'));
    ul.append(li);
  });

  // ---- current season, game by game ----
  dash.draw('pl-games-title', (el) => {
    const g = mine('game_log'), M = (dash.data('meta').data || [])[0];
    const s = g && g.length ? g[0].season : M && M.current_season;
    el.textContent = s ? BG.season(s) + ' season, game by game' : 'This season, game by game';
  });
  dash.draw('pl-games', (tb) => {
    const rows = mine('game_log'), wrap = tb.closest('.bg-games');
    tb.replaceChildren();
    if (wrap) wrap.classList.toggle('is-empty', !rows || !rows.length);
    if (!rows || !rows.length) return;
    rows.sort((a, b) => a.date.localeCompare(b.date));
    const day = (s) => new Date(s + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
    rows.forEach((g, i) => {
      if (i > 0 && rows[i - 1].team !== g.team) {
        const tr = tb.insertRow(); tr.className = 'bg-move';
        const td = tr.insertCell(); td.colSpan = 11; td.textContent = 'Now with the ' + g.team + ' (from the ' + rows[i - 1].team + ')';
      }
      const tr = tb.insertRow(); tr.dataset.key = g.pid + ',' + g.date;
      const add = (t, c) => { const td = tr.insertCell(); td.textContent = t; if (c) td.className = c; return td; };
      add(day(g.date) + (g.season_type === 'POST' ? ' · playoffs' : g.season_type === 'PLAYIN' ? ' · play-in' : ''));
      add((g.home === false ? '@ ' : g.home === true ? 'vs ' : '') + (g.opponent || '—'));
      const res = g.outcome ? g.outcome + ' ' + g.points_for + '-' + g.points_against : '—';
      add(g.did_not_play ? res + ' · did not play' : g.started ? res : res + ' · bench', 'bg-res ' + (g.outcome === 'W' ? 'bg-res-w' : g.outcome === 'L' ? 'bg-res-l' : ''));
      if (g.did_not_play) { for (let k = 0; k < 8; k++) add('—', k < 4 ? 'num' : 'num bg-hide-sm'); return; }
      add(BG.num(g.minutes), 'num'); add(BG.num(g.pts), 'num'); add(BG.num(g.reb), 'num'); add(BG.num(g.ast), 'num');
      add(BG.num(g.fgm) + '-' + BG.num(g.fga), 'num bg-hide-sm');
      add(BG.num(g.fg3m) + '-' + BG.num(g.fg3a), 'num bg-hide-sm');
      add(BG.num(g.stl) + ' / ' + BG.num(g.blk), 'num bg-hide-sm');
      add(g.plus_minus == null ? '—' : (g.plus_minus > 0 ? '+' : '') + g.plus_minus, 'num bg-hide-sm');
    });
  });
})();
