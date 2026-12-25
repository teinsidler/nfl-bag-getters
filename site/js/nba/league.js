// NBA page, Players view: lede, tiles, leaderboard, scatter, dead money, playoffs, contracts. Mirrors js/views/league.js.
(function () {
  const { P, MONEY, PERF } = BG;
  const modeText = { all: 'all contracts', veteran: 'no rookie deals', rookie: 'rookie deals only' };
  const POS = { G: 'guards', F: 'forwards', C: 'centers' };
  const span2 = (r) => BG.span2(r.first, r.last);
  const word = (p, n) => (n === 1 && PERF[p.perf].one ? PERF[p.perf].one : PERF[p.perf].word);
  const partTxt = (p) => p.part === 'reg' ? '' : ' (' + BG.PART[p.part] + ')';
  const nameLink = (r) => {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'bg-link'; b.onclick = () => BG.open(r.pid);
    b.append(BG.span(r.player, 'leaders', 'player', BG.where(r.pid), 'bg-qblink'));
    return b;
  };
  const emptyRow = (tb, n, text) => { const td = tb.insertRow().insertCell(); td.colSpan = n; td.className = 'bg-empty'; td.textContent = text; };
  const label = (r) => span2(r) + ' · ' + BG.teamLabel(r.pid, r.team);

  dash.draw('lede', (el) => {
    const rows = BG.ranked(), p = P();
    if (!rows) { el.textContent = '—'; return; }
    if (!rows.length) { el.textContent = 'No player meets these filters. Try a lower minimum or a wider range of seasons.'; return; }
    const most = BG.bagSort(rows, p)[0], rate = BG.rate();
    el.replaceChildren(
      'Across ', BG.range(p), ' (', modeText[p.mode], p.pos !== 'any' ? ', ' + POS[p.pos] : '', '), ',
      nameLink(most),
      BG.inv(p) ? ' turned it over the most for the money: ' : ' got the biggest bag: ',
      BG.span(BG.unit(most.per_unit, p), 'leaders', 'per_unit', BG.where(most.pid)),
      ', against a league rate of ',
      BG.span(rate ? BG.unit(rate.rate, p) : '—', 'league', 'rate'),
      '.'
    );
  });

  const pickOne = (pick) => { const rows = BG.ranked(), p = P(); if (!rows || !rows.length) return null; const s = BG.bagSort(rows, p); return pick === 'top' ? s[0] : s[s.length - 1]; };
  const tile = (pick) => (el) => { const r = pickOne(pick); if (!r) { el.textContent = '—'; return; } el.replaceChildren(nameLink(r)); };
  const tileNote = (pick) => (el) => {
    const r = pickOne(pick), p = P();
    if (!r) { el.textContent = '—'; return; }
    el.replaceChildren(BG.span(BG.unit(r.per_unit, p), 'leaders', 'per_unit', BG.where(r.pid)), ' · ',
      BG.span(BG.fmtMoney(r.money), 'leaders', 'money', BG.where(r.pid)), ' for ',
      BG.span(BG.num(r.perf, BG.dec(p.perf)), 'leaders', 'perf', BG.where(r.pid)), ' ' + word(p, r.perf) + partTxt(p));
  };
  dash.draw('tile-top', tile('top')); dash.draw('tile-top-note', tileNote('top'));
  dash.draw('tile-low', tile('low')); dash.draw('tile-low-note', tileNote('low'));
  dash.draw('tile-rate', (el) => { const r = BG.rate(), p = P(); BG.tween(el, r ? r.rate : null, (v) => BG.unit(v, p), p.money + '|' + p.perf + '|' + p.part); });
  dash.draw('tile-rate-note', (el) => { const p = P(); el.textContent = MONEY[p.money].label + ' ÷ ' + PERF[p.perf].word + partTxt(p) + ', ' + BG.range(p); });
  dash.draw('part-note', (el) => { const p = P(); el.textContent = 'Counting ' + PERF[p.perf].word + ' from the ' + BG.PART[p.part] + '. Pay is the whole season either way.'; });
  dash.draw('tile-n', (el) => { const r = BG.rate(); BG.tween(el, r ? r.players : null, (v) => (v == null ? '—' : BG.num(Math.round(v))), 'players'); });
  const TITLE = { finals: 'played in the Finals', won: 'won a title', won2: 'won 2+ titles', none: 'never played in the Finals' };
  dash.draw('tile-n-note', (el) => {
    const p = P();
    el.textContent = [+p.minmp ? BG.num(+p.minmp) + '+ minutes' : '', +p.minstart ? p.minstart + '+ seasons as a starter' : '', TITLE[p.title] || '', POS[p.pos] || '', modeText[p.mode]].filter(Boolean).join(', ');
  });

  dash.draw('board-title', (el) => {
    const p = P(), inv = BG.inv(p), bag = p.sort !== 'least';
    el.textContent = (bag ? 'Biggest bag getters: ' : 'Best bargains: ') + ((bag !== inv) ? 'most ' : 'least ') + MONEY[p.money].label.toLowerCase() + ' per ' + PERF[p.perf].per +
      (inv ? (bag ? ' (most turnovers for the money)' : ' (fewest turnovers for the money)') : '');
  });
  dash.draw('th-money', (el) => { el.textContent = MONEY[P().money].short; });
  dash.draw('th-perf', (el) => { el.textContent = PERF[P().perf].short; });
  dash.draw('th-unit', (el) => { el.textContent = 'Per ' + PERF[P().perf].per; });

  dash.draw('board', BG.flipDraw((tb) => {
    const rows = BG.ranked(), p = P(), L = dash.data('leaders');
    tb.replaceChildren();
    if (L.status === 'error') { emptyRow(tb, 6, 'The pay data didn’t load, so the ranking can’t be shown.'); return; }
    if (!rows) return;
    const rate = BG.rate(), top = rows.slice(0, 25), max = d3.max(top, (r) => r.per_unit) || 1;
    if (!top.length) { emptyRow(tb, 6, 'No player meets these filters.'); return; }
    top.forEach((r, i) => {
      const tr = tb.insertRow(); BG.rowLink(tr, r.pid);
      const c0 = tr.insertCell(); c0.className = 'bg-rank'; c0.textContent = i + 1;
      const c1 = tr.insertCell(); c1.className = 'bg-name'; c1.append(BG.span(r.player, null, null, null, 'bg-qblink'), BG.span(label(r), null, null, null, 'bg-meta'));
      const c2 = tr.insertCell(); c2.className = 'num'; c2.textContent = BG.fmtMoney(r.money);
      const c3 = tr.insertCell(); c3.className = 'num'; c3.textContent = BG.num(r.perf, BG.dec(p.perf));
      const c4 = tr.insertCell(); c4.className = 'num'; c4.textContent = BG.unit(r.per_unit, p).split(' / ')[0];
      if (rate && rate.rate > 0) {
        const comparison = document.createElement('small');
        comparison.className = 'bg-mobile-rate';
        comparison.textContent = (r.per_unit / rate.rate).toFixed(2) + '× avg';
        c4.append(comparison);
      }
      const c5 = tr.insertCell(); c5.className = 'bg-barcell bg-hide-sm';
      if (rate) { const tk = document.createElement('i'); tk.className = 'bg-rate-tick'; tk.style.left = Math.min(100, rate.rate / max * 100) + '%'; c5.append(tk); }
      const bar = document.createElement('div'); bar.className = 'bg-bar' + (rate && !BG.isBag(r, rate, p) ? ' good' : '');
      bar.style.width = Math.max(2, r.per_unit / max * 100) + '%'; c5.append(bar);
    });
  }));

  // paid, but production at or under the floor (no ranking per unit)
  const floorTxt = (p) => { const f = PERF[p.perf].floor; return f ? 'under ' + BG.num(f, 1) : 'zero'; };
  dash.draw('zero-title', (el) => { el.textContent = BG.inv(P()) ? 'Paid, with no turnovers' : 'Paid, with almost nothing to show for it'; });
  dash.draw('zero-note', (el) => {
    const p = P();
    if (BG.inv(p)) { el.textContent = 'Players paid during ' + BG.range(p) + ' with no turnovers' + partTxt(p) + ', so pay per turnover can’t be computed. Ignores the minutes minimum.'; return; }
    el.textContent = 'Players paid during ' + BG.range(p) + ' whose ' + PERF[p.perf].word + partTxt(p) + ' came to ' + floorTxt(p) + (PERF[p.perf].floor ? ' (or less)' : '') +
      (p.part === 'post' ? ', among those who played in the playoffs' : '') + ', so they aren’t ranked per unit. Ignores the minutes minimum.';
  });
  dash.draw('zero', (ul) => {
    const L = dash.data('leaders'), p = P();
    ul.replaceChildren();
    if (L.status !== 'ok' || !Array.isArray(L.data)) return;
    const rows = L.data.filter((r) => r.eligible && r.money > 0 && r.per_unit == null && (p.part !== 'post' || r.po_g > 0)).sort((a, b) => b.money - a.money).slice(0, 8);
    if (!rows.length) { const li = document.createElement('li'); li.className = 'bg-empty'; li.textContent = 'Nobody in this selection.'; ul.append(li); return; }
    for (const r of rows) {
      const li = document.createElement('li'), left = document.createElement('span');
      left.append(nameLink(r), BG.span(BG.teamLabel(r.pid, r.team) + ' · ' + r.seasons + (r.seasons === 1 ? ' season' : ' seasons') + ' · ' + BG.num(r.g) + ' games · ' + BG.num(r.perf, BG.dec(p.perf)) + ' ' + PERF[p.perf].word, null, null, null, 'bg-meta'));
      li.append(left, BG.span(BG.fmtMoney(r.money), 'leaders', 'money', BG.where(r.pid), 'num'));
      ul.append(li);
    }
  });

  // ---- scatter ----
  dash.draw('scatter-note', (el) => {
    el.textContent = BG.inv(P())
      ? 'Each dot is a player. The dashed line is the league rate: dots above it turned the ball over more than the league rate for their pay. The five furthest above are labeled.'
      : 'Each dot is a player. The dashed line is the league rate: dots below it delivered less than the league rate for their pay. The five furthest below are labeled.';
  });
  dash.draw('scatter-legend', (el) => {
    const inv = BG.inv(P()), item = (cls, t) => { const s = document.createElement('span'); const i = document.createElement('i'); i.className = cls; s.append(i, t); return s; };
    el.replaceChildren(item('sw-bag', (inv ? 'Above' : 'Below') + ' the league rate (bag getter)'), item('sw-val', (inv ? 'Below' : 'Above') + ' it (bargain)'), item('sw-line', 'League rate'));
  });
  dash.draw('scatter-title', (el) => { const p = P(); el.textContent = MONEY[p.money].label + ' vs ' + PERF[p.perf].word + partTxt(p); });
  dash.draw('scatter', {
    mount: (el) => ({ svg: d3.select(el).append('svg').attr('role', 'img'), tip: d3.select(el).append('div').attr('class', 'bg-tip').attr('hidden', true) }),
    update: (el, { svg, tip }) => {
      const rows = BG.ranked(), rate = BG.rate(), p = P();
      svg.selectAll('*').remove();
      if (!rows || !rows.length || !rate) { svg.attr('height', 40); return; }
      const W = el.clientWidth - 2 * 16 || 600, H = Math.max(280, Math.min(460, W * 0.62));
      const pctM = MONEY[p.money].pct;
      const fx = (v) => pctM ? BG.pct(v, 0) : (v === 0 ? '$0' : v >= 1e9 ? '$' + d3.format('~g')(v / 1e9) + 'B' : '$' + d3.format('~g')(v / 1e6) + 'M');
      const xMax = d3.max(rows, (r) => r.money), yMax = d3.max(rows, (r) => r.perf);
      const x0 = d3.scaleLinear().domain([0, xMax * 1.05]).nice(), y0 = d3.scaleLinear().domain([0, yMax * 1.08]).nice();
      svg.attr('viewBox', null);
      const tmp = svg.append('g').attr('class', 'axis');
      const yt = y0.ticks(5).map((t) => { const n = tmp.append('text').text(BG.tick(t)); const w = n.node().getComputedTextLength(); n.remove(); return w; });
      tmp.remove();
      const m = { top: 10, right: 14, bottom: 34, left: Math.ceil(d3.max(yt) || 30) + 12 };
      svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', null).attr('aria-label', `Scatter of ${rows.length} players, ${MONEY[p.money].label} against ${PERF[p.perf].label}`);
      const x = x0.range([m.left, W - m.right]), y = y0.range([H - m.bottom, m.top]);
      svg.append('g').attr('class', 'grid').selectAll('line').data(y.ticks(5)).join('line').attr('x1', m.left).attr('x2', W - m.right).attr('y1', y).attr('y2', y);
      svg.append('g').attr('class', 'axis').attr('transform', `translate(0,${H - m.bottom})`).call(d3.axisBottom(x).ticks(Math.max(2, Math.floor(W / 110))).tickFormat(fx));
      svg.append('g').attr('class', 'axis').attr('transform', `translate(${m.left},0)`).call(d3.axisLeft(y).ticks(5).tickFormat(BG.tick));
      svg.append('text').attr('class', 'lbl').attr('x', W - m.right).attr('y', H - 4).attr('text-anchor', 'end').style('fill', 'var(--color-fg-muted)').text(MONEY[p.money].label + ' →');
      const scale = PERF[p.perf].scale, slope = (v) => v / rate.rate * scale;
      const xEnd = Math.min(x.domain()[1], rate.rate * y.domain()[1] / scale);
      const unit = [p.money, p.perf, p.part].join('|'), size = W + 'x' + H, D = BG.dur(450);
      const resized = el.__unit === unit && el.__size !== size;
      const prev = el.__unit === unit && !resized ? el.__pos : null;
      const line = svg.append('line').attr('x1', x(0)).attr('y1', y(0)).attr('x2', x(xEnd)).attr('y2', y(slope(xEnd)))
        .style('stroke', 'var(--color-fg-muted)').style('stroke-dasharray', '5 4').style('stroke-width', 1.5);
      if (D && prev && prev.line) line.attr('x2', prev.line[0]).attr('y2', prev.line[1]).transition().duration(D).ease(BG.EASE).attr('x2', x(xEnd)).attr('y2', y(slope(xEnd)));
      svg.append('text').attr('class', 'lbl').attr('x', m.left + 4).attr('y', m.top + 10).style('fill', 'var(--color-fg-muted)').text('↑ ' + PERF[p.perf].label);
      const bag = (r) => BG.isBag(r, rate, p);
      const small = rows.length > 400 ? 3 : W < 500 ? 4 : 5;
      const dots = svg.append('g').selectAll('circle').data(rows, (r) => r.pid).join('circle')
        .attr('cx', (r) => x(r.money)).attr('cy', (r) => y(Math.max(0, r.perf))).attr('r', small)
        .style('fill', (r) => bag(r) ? 'var(--bg-accent)' : 'var(--color-fg-muted)').style('fill-opacity', (r) => bag(r) ? 0.8 : 0.22)
        .style('stroke', (r) => bag(r) ? 'var(--bg-accent)' : 'var(--color-fg-muted)').style('stroke-width', 0.8).style('cursor', 'pointer');
      const at = (r) => [x(r.money), y(Math.max(0, r.perf))];
      if (D && prev) {
        dots.filter((r) => prev.has(r.pid)).attr('cx', (r) => prev.get(r.pid)[0]).attr('cy', (r) => prev.get(r.pid)[1])
          .transition().duration(D).ease(BG.EASE).attr('cx', (r) => at(r)[0]).attr('cy', (r) => at(r)[1]);
        dots.filter((r) => !prev.has(r.pid)).style('opacity', 0).transition().delay(D * 0.4).duration(D * 0.6).style('opacity', 1);
      } else if (D && !resized) {
        dots.style('opacity', 0).transition().duration(260).style('opacity', 1);
      }
      el.__unit = unit; el.__size = size;
      el.__pos = new Map(rows.map((r) => [r.pid, at(r)]));
      el.__pos.line = [x(xEnd), y(slope(xEnd))];
      const short = rows.filter(bag).map((r) => ({ r, gap: BG.inv(p) ? r.perf - slope(r.money) : slope(r.money) - r.perf })).sort((a, b) => b.gap - a.gap).slice(0, W < 500 ? 3 : 5);
      const placed = [];
      for (const { r } of short) {
        let ly = y(Math.max(0, r.perf)) - 8;
        while (placed.some((q) => Math.abs(q - ly) < 13)) ly -= 13;
        placed.push(ly);
        const anchor = x(r.money) > W * 0.7 ? 'end' : 'start';
        const t = svg.append('text').attr('class', 'lbl bg-qblink-svg').attr('x', x(r.money) + (anchor === 'end' ? -7 : 7)).attr('y', ly).attr('text-anchor', anchor)
          .style('paint-order', 'stroke').style('stroke', 'var(--color-panel)').style('stroke-width', 3).style('stroke-linejoin', 'round')
          .attr('tabindex', 0).attr('role', 'link').attr('aria-label', 'Open ' + r.player + ' breakdown')
          .on('click', () => BG.open(r.pid))
          .on('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); BG.open(r.pid); } });
        BG.svgName(t, r.player);
      }
      const show = (event, r) => {
        tip.attr('hidden', null).html('');
        tip.append('b').text(r.player);
        tip.append('div').text(label(r));
        tip.append('div').text(MONEY[p.money].short + ': ' + BG.fmtMoney(r.money));
        tip.append('div').text(PERF[p.perf].short + ': ' + BG.num(r.perf, BG.dec(p.perf)));
        tip.append('div').text(BG.unit(r.per_unit, p));
        tip.append('div').style('color', 'var(--color-fg-muted)').text('Tap for breakdown ›');
        BG.tipAt(tip, el, event);
      };
      dots.on('pointerenter pointermove', show).on('pointerleave', () => tip.attr('hidden', true)).on('click', (e, r) => BG.open(r.pid));
    }
  });

  // ---- dead money chart ----
  dash.draw('deadchart', {
    mount: (el) => ({ svg: d3.select(el).append('svg').attr('role', 'img'), tip: d3.select(el).append('div').attr('class', 'bg-tip').attr('hidden', true) }),
    update: (el, { svg, tip }) => {
      const L = dash.data('leaders'), p = P();
      svg.selectAll('*').remove();
      el.querySelectorAll('.bg-empty').forEach((n) => n.remove());
      if (L.status !== 'ok' || !Array.isArray(L.data)) { svg.attr('height', 40); return; }
      const rows = L.data.filter((r) => r.eligible && r.dead > 0).sort((a, b) => b.dead - a.dead).slice(0, (el.clientWidth || 600) < 532 ? 8 : 12);
      if (!rows.length) { svg.attr('height', 0); const e = document.createElement('p'); e.className = 'bg-empty'; e.textContent = 'No dead money in this selection.'; el.append(e); return; }
      const W = el.clientWidth - 32 || 600, rowH = 30, labelW = Math.min(150, W * 0.36), valW = W < 500 ? 70 : 170;
      const H = rows.length * rowH + 24;
      svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', null).attr('aria-label', `Top ${rows.length} players by dead money`);
      const x = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.dead)]).range([labelW, W - valW]);
      const g = svg.append('g').selectAll('g').data(rows).join('g').attr('class', 'bg-qrow').attr('transform', (r, i) => `translate(0,${i * rowH + 4})`).style('cursor', 'pointer')
        .on('click', (e, r) => BG.open(r.pid));
      g.append('text').attr('class', 'lbl bg-qblink-svg').attr('x', labelW - 8).attr('y', 15).attr('text-anchor', 'end')
        .each(function (r) { const t = BG.svgName(d3.select(this), r.player); if (this.getComputedTextLength() > labelW - 8) BG.svgName(t, r.player.replace(/^(\S)\S*\s+/, '$1. ')); });
      g.append('rect').attr('x', labelW).attr('y', 4).attr('height', 16).attr('rx', 2).attr('width', (r) => Math.max(2, x(r.dead) - labelW))
        .style('fill', (r, i) => i ? 'color-mix(in srgb, var(--bg-accent) 22%, transparent)' : 'var(--bg-accent)').style('stroke', 'var(--bg-accent)').style('stroke-width', 1);
      g.append('text').attr('class', 'lbl').attr('x', (r) => x(r.dead) + 6).attr('y', 15)
        .text((r) => BG.money(r.dead) + (W < 500 ? '' : ' · ' + BG.num(r.perf, BG.dec(p.perf)) + ' ' + PERF[p.perf].word));
      const D = BG.dur(450), prev = el.__W === W ? el.__bars : null;
      if (D && prev) {
        const old = (r) => prev.get(r.pid), rank = new Map(rows.map((r, i) => [r.pid, i]));
        g.filter((r) => old(r)).attr('transform', (r) => `translate(0,${old(r).y})`)
          .transition().duration(D).ease(BG.EASE).attr('transform', (r) => `translate(0,${rank.get(r.pid) * rowH + 4})`);
        g.filter((r) => old(r)).select('rect').attr('width', (r) => old(r).w).transition().duration(D).ease(BG.EASE).attr('width', (r) => Math.max(2, x(r.dead) - labelW));
        g.filter((r) => old(r)).select('text:last-of-type').attr('x', (r) => old(r).w + labelW + 6).transition().duration(D).ease(BG.EASE).attr('x', (r) => x(r.dead) + 6);
        g.filter((r) => !old(r)).style('opacity', 0).transition().delay(D * 0.4).duration(D * 0.6).style('opacity', 1);
      }
      el.__W = W;
      el.__bars = new Map(rows.map((r, i) => [r.pid, { y: i * rowH + 4, w: Math.max(2, x(r.dead) - labelW) }]));
      g.on('pointerenter pointermove', (event, r) => {
        tip.attr('hidden', null).html('');
        tip.append('b').text(r.player);
        tip.append('div').text('Dead money: ' + BG.money(r.dead));
        tip.append('div').text(PERF[p.perf].short + ' in these seasons: ' + BG.num(r.perf, BG.dec(p.perf)));
        if (r.perf > 0) tip.append('div').text('Dead money per ' + PERF[p.perf].per + ': ' + BG.money(r.dead / (r.perf / PERF[p.perf].scale)));
        BG.tipAt(tip, el, event);
      }).on('pointerleave', () => tip.attr('hidden', true));
    }
  });

  // ---- player picker ----
  dash.draw('pick', (sel) => {
    const pl = dash.data('players');
    const rows = pl.status === 'ok' && Array.isArray(pl.data) ? pl.data.filter((r) => r.has_pay).sort((a, b) => a.player.localeCompare(b.player)) : [];
    sel.replaceChildren(new Option(rows.length ? 'Choose a player' : 'Loading…', ''), ...rows.map((r) => new Option(r.player + ' (' + BG.span2(r.first, r.last) + ')', r.pid)));
    sel.value = P().player || '';
    sel.onchange = () => { if (sel.value) BG.open(sel.value); else dash.setParams({ player: '' }); };
  });

  // ---- playoffs ----
  dash.draw('po-th-money', (el) => { el.textContent = MONEY[P().money].short; });
  dash.draw('po-note', (el) => {
    const L = dash.data('leaders'), p = P();
    if (L.status !== 'ok' || !Array.isArray(L.data)) { el.textContent = '—'; return; }
    const rows = L.data.filter((r) => r.eligible && r.po_g > 0);
    el.textContent = BG.num(rows.length) + ' players in your selection played in the playoffs during ' + BG.range(p) + ', for ' + BG.num(d3.sum(rows, (r) => r.po_ws), 1) +
      ' playoff win shares combined. Money is the whole seasons they were paid, so "per playoff win share" shows how much of a season’s pay each postseason win share cost. Ignores the minutes minimum.';
  });
  dash.draw('po-table', BG.flipDraw((tb) => {
    const L = dash.data('leaders'), p = P();
    tb.replaceChildren();
    if (L.status !== 'ok' || !Array.isArray(L.data)) return;
    const key = p.posort;
    const rows = L.data.filter((r) => r.eligible && r.po_g > 0 && (key !== 'per_po_ws' || r.per_po_ws != null) && (key !== 'titles' || r.titles > 0))
      .sort((a, b) => (b[key] ?? -Infinity) - (a[key] ?? -Infinity) || b.po_ws - a.po_ws).slice(0, 25);
    if (!rows.length) { emptyRow(tb, 8, key === 'titles' ? 'No titles in this selection.' : 'No playoff games in this selection.'); return; }
    rows.forEach((r, i) => {
      const tr = tb.insertRow(); BG.rowLink(tr, r.pid);
      const add = (t, cls) => { const td = tr.insertCell(); if (cls) td.className = cls; td.textContent = t; return td; };
      add(i + 1, 'bg-rank');
      add('', 'bg-name').append(BG.span(r.player, null, null, null, 'bg-qblink'), BG.span(BG.teamLabel(r.pid, r.team) + ' · ' + span2(r), null, null, null, 'bg-meta'));
      add(BG.fmtMoney(r.money), 'num');
      add(BG.num(r.po_g), 'num');
      add(BG.num(r.po_ws, 1), 'num');
      add(BG.num(r.po_pts), 'num bg-hide-sm');
      add(r.per_po_ws == null ? 'Under 0.5 WS' : BG.fmtMoney(r.per_po_ws), 'num');
      add(r.titles ? BG.num(r.titles) + (r.finals > r.titles ? ' of ' + r.finals + ' Finals' : '') : r.finals ? '0 of ' + r.finals + ' Finals' : '—', 'num bg-hide-sm');
    });
  }));

  // ---- contracts table ----
  dash.draw('ctable', (tb) => {
    const C = dash.data('contracts'), p = P();
    tb.replaceChildren();
    if (C.status === 'error') { emptyRow(tb, 7, 'The contract data didn’t load.'); return; }
    if (C.status !== 'ok') return;
    const key = p.csort;
    const posOk = (c) => p.pos === 'any' || ((BG.pl(c.pid) || {}).pos === p.pos);
    const rows = C.data.filter((c) => c.year_signed >= +p.from && c.year_signed <= +p.to && BG.classOk(c.contract_class, p) && c.contract_type !== 'Not on record' && posOk(c) && c[key] != null)
      .sort((a, b) => b[key] - a[key]).slice(0, 25);
    if (!rows.length) { emptyRow(tb, 7, 'No contracts started in these seasons.'); return; }
    rows.forEach((c, i) => {
      const tr = tb.insertRow(); BG.rowLink(tr, c.pid); tr.dataset.key = c.contract_id;
      const add = (t, cls) => { const td = tr.insertCell(); if (cls) td.className = cls; td.textContent = t; return td; };
      add(i + 1, 'bg-rank');
      const seasons = c.seasons + ' season' + (c.seasons === 1 ? '' : 's') + (c.status === 'Current' ? ' so far' : '');
      const meta = [c.team, c.contract_type, BG.span2(c.first, c.last) + ', ' + seasons, c.status === 'Current' && c.terms ? c.terms : ''];
      if (key === 'inflated_total') meta.push('Total ' + BG.money(c.inflated_total) + ' (' + BG.capYear + ' $)');
      add('', 'bg-name').append(BG.span(c.player, null, null, null, 'bg-qblink'), BG.span(meta.filter(Boolean).join(' · '), null, null, null, 'bg-meta'));
      add(BG.season(c.year_signed), 'num bg-hide-sm');
      add(BG.money(c.apy), 'num bg-hide-sm');
      add(BG.pct(c.apy_pct_of_cap), 'num');
      add(BG.money(c.inflated_apy), 'num');
      add(BG.money(c.amount_earned), 'num bg-hide-sm');
    });
  });
})();
