// NBA page, Teams view: where a franchise's payroll went (deal type -> role -> player), and every team's split.
// Mirrors js/views/teams.js.
(function () {
  const { P, MONEY } = BG;
  const ROLES = [['starter', 'Starter'], ['rotation', 'Rotation player'], ['bench', 'Bench (played)'], ['inactive', 'Didn’t play'], ['dead', 'Dead money: waived']];
  const ARRIVALS = [['homegrown', 'Drafted here'], ['signed', 'Signed (free agent, 10-day, two-way, claim)'], ['traded', 'Traded for'], ['unknown', 'Arrival unknown']];
  const DEALS = BG.DEALS;
  const ROLE_LABEL = Object.fromEntries(ROLES), ARR_LABEL = Object.fromEntries(ARRIVALS), DEAL_LABEL = BG.DEAL_LABEL;
  const ROLE_VAR = { starter: '--dd-starter', rotation: '--dd-spot', bench: '--dd-backup', inactive: '--dd-inactive', dead: '--dd-dead' };
  const ARR_VAR = { homegrown: '--dd-home', signed: '--dd-signed', traded: '--dd-tradedfor', unknown: '--dd-unknown' };
  const isDead = (role) => role === 'dead';
  // dead money keeps its accent in every color mode; other money takes the chosen category's color
  const colorOf = (mode, key) => 'var(' + (isDead(key) ? ROLE_VAR.dead : mode === 'deal' ? BG.DEAL_VAR[key] : mode === 'arrival' ? ARR_VAR[key] : ROLE_VAR[key]) + ')';
  const ckOf = (mode, r) => isDead(r.role) ? r.role : mode === 'deal' ? r.cls : mode === 'arrival' ? (r.arrival || 'unknown') : r.role;
  const CK_ORDER = [...ROLES, ...DEALS, ...ARRIVALS].map(([k]) => k);
  const ROLE_KEYS = ROLES.map(([k]) => k);
  const valueOf = (p) => (s) => Math.max(0, { cash: s.salary, cash_adj: (s.salary || 0) * (s.f || 1), cap_share: s.cap_pct, dead: s.role === 'dead' ? s.salary : 0 }[p.money] || 0);
  const round = (p, v) => p.money === 'cap_share' ? Math.round(v * 100) / 100 : Math.round(v);
  const windowOf = (M) => Object.assign({}, window.DASH_CONFIG.defaults, { from: M.first_stats_season, to: M.last_complete_season }, dash.params());

  dash.calc('team_totals', {
    title: 'Payroll by team',
    description: 'Each franchise’s payroll on record over the seasons and contracts picked, split by the role it paid for, with the team’s record.',
    inputs: ['seasons', 'team_seasons', 'meta'],
    params: ['mode', 'money', 'from', 'to'],
    fn: (seasons, teamSeasons, meta) => {
      const p = windowOf(meta[0]), from = +p.from, to = +p.to, sv = valueOf(p);
      const by = new Map();
      const get = (t) => { if (!by.has(t)) { const o = { franchise: t, total: 0, wins: 0, losses: 0, po_wins: 0, po_losses: 0, titles: 0, finals: 0, seasons: 0 }; for (const k of ROLE_KEYS) o[k] = 0; by.set(t, o); } return by.get(t); };
      for (const s of seasons) {
        if (!s.franchise || !s.salary || s.season < from || s.season > to || !BG.classOk(s.cls, p)) continue;
        const v = sv(s), r = get(s.franchise);
        r[s.role] = (r[s.role] || 0) + v; r.total += v;
      }
      for (const t of teamSeasons) {
        if (t.season < from || t.season > to) continue;
        const r = get(t.franchise);
        r.wins += t.wins; r.losses += t.losses; r.po_wins += t.po_wins; r.po_losses += t.po_losses; r.seasons += 1;
        if (t.champion) r.titles += 1; if (t.finals) r.finals += 1;
      }
      return [...by.values()].map((r) => { for (const k of ['total', ...ROLE_KEYS]) r[k] = round(p, r[k]); return r; });
    }
  });

  // one row per player × role × deal × arrival for the chosen team (the top-spending team when none is picked)
  dash.calc('team_flows', {
    title: 'Payroll flows for one team',
    description: 'For the team picked: money by player, the role it paid for (starter, rotation, bench, dead money) and the deal type, over the seasons and contracts picked.',
    inputs: ['seasons', 'meta', 'players'],
    params: ['mode', 'money', 'from', 'to', 'team'],
    fn: (seasons, meta) => {
      const p = windowOf(meta[0]), from = +p.from, to = +p.to, sv = valueOf(p);
      const inS = seasons.filter((s) => s.franchise && s.season >= from && s.season <= to && BG.classOk(s.cls, p));
      let team = p.team;
      if (!team) {
        const tot = new Map();
        for (const s of inS) tot.set(s.franchise, (tot.get(s.franchise) || 0) + sv(s));
        team = [...tot.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] || '';
      }
      // games and win shares for the team in these seasons, paid or not (a traded player's pay can sit with one team)
      const onTeam = new Map();
      for (const s of inS) {
        if (s.franchise !== team) continue;
        const o = onTeam.get(s.pid) || { g: 0, gs: 0, ws: 0, po_g: 0, po_ws: 0 };
        o.g += s.g || 0; o.gs += s.gs || 0; o.ws += s.ws || 0; o.po_g += s.po_g || 0; o.po_ws += s.po_ws || 0;
        onTeam.set(s.pid, o);
      }
      const by = new Map();
      for (const s of inS) {
        if (s.franchise !== team || !s.salary) continue;
        const arrival = isDead(s.role) ? 'gone' : (s.arrival || 'unknown');
        const id = s.pid + '|' + s.role + '|' + s.cls + '|' + arrival;
        if (!by.has(id)) {
          const pl = BG.pl(s.pid) || {};
          by.set(id, { flow_id: id, franchise: team, pid: s.pid, player: pl.player || s.pid, role: s.role, cls: s.cls, arrival, money: 0, seasons: 0, years: [], teams: [] });
        }
        const r = by.get(id);
        r.money += sv(s); r.seasons += 1; r.years.push(s.season);
        if (!r.teams.includes(s.team)) r.teams.push(s.team);
      }
      return [...by.values()].filter((r) => r.money > 0).map((r) => {
        r.money = round(p, r.money);
        const ys = [...new Set(r.years)].sort(); r.first = ys[0]; r.last = ys[ys.length - 1]; delete r.years;
        Object.assign(r, { team_g: 0, team_gs: 0, team_ws: 0, team_po_g: 0, team_po_ws: 0 });
        const o = onTeam.get(r.pid); if (o) Object.assign(r, { team_g: o.g, team_gs: o.gs, team_ws: Math.round(o.ws * 10) / 10, team_po_g: o.po_g, team_po_ws: Math.round(o.po_ws * 10) / 10 });
        r.teams = r.teams.join(', ');
        return r;
      });
    }
  });

  const flows = () => { const d = dash.data('team_flows'); return d.status === 'ok' && Array.isArray(d.data) ? d.data : null; };
  const totals = () => { const d = dash.data('team_totals'); return d.status === 'ok' && Array.isArray(d.data) ? d.data : null; };
  const curTeam = () => { const f = flows(); return P().team || (f && f[0] ? f[0].franchise : ''); };
  const fm = (v) => BG.fmtMoney(v);
  const short = (n, narrow) => narrow && n.length > 15 ? n.split(' ')[0][0] + '. ' + n.split(' ').slice(1).join(' ') : n;
  const teamNames = (franchise) => {
    const T = dash.data('team_seasons'), p = P();
    if (T.status !== 'ok') return [];
    return [...new Set(T.data.filter((t) => t.franchise === franchise && t.season >= +p.from && t.season <= +p.to).sort((a, b) => a.season - b.season).map((t) => t.team))];
  };

  dash.draw('team-pick', (sel) => {
    const t = totals();
    const names = t ? t.map((r) => r.franchise).sort() : [];
    sel.replaceChildren(...(names.length ? names.map((n) => new Option(n, n)) : [new Option('Loading…', '')]));
    sel.value = curTeam();
    sel.onchange = () => dash.setParams({ team: sel.value });
  });
  dash.draw('team-title', (el) => { const p = P(), t = curTeam(); el.textContent = t ? t + ': where the payroll went, ' + BG.range(p) : '—'; });
  dash.draw('team-th-money', (el) => { el.textContent = MONEY[P().money].short; });
  dash.draw('team-lede', (el) => {
    const f = flows(), p = P();
    if (!f) { el.textContent = '—'; return; }
    if (!f.length) { el.textContent = 'No salary on record for this team in these seasons and contracts.'; return; }
    const n = new Set(f.map((r) => r.pid)).size, names = teamNames(curTeam()).filter((x) => x !== curTeam());
    el.textContent = MONEY[p.money].label + ' to ' + n + ' player' + (n === 1 ? '' : 's') + ', traced from the deal type, through the role the money paid for, to each player. Band widths are to scale; the smallest shares fold into “Other players”.' +
      (names.length ? ' Includes seasons as the ' + names.join(' and ') + '.' : '') + ' Pick one season by setting both season boxes to the same year.';
  });

  dash.draw('team-tiles', (el) => {
    const f = flows(), t = totals(), p = P();
    el.replaceChildren();
    if (!f || !t) return;
    const team = t.find((r) => r.franchise === curTeam());
    const sum = (pred) => d3.sum(f.filter(pred), (r) => r.money);
    const tot = sum(() => true), starter = sum((r) => r.role === 'starter'), dead = sum((r) => isDead(r.role)), tradedIn = sum((r) => r.arrival === 'traded'), max = sum((r) => r.cls === 'max');
    const share = (v) => tot > 0 ? BG.pct(100 * v / tot, 0) : '—';
    const tiles = [
      ['Payroll on record', fm(tot), MONEY[p.money].label + ', ' + BG.range(p)],
      ['Paid to starters', share(starter), fm(starter)],
      ['Paid at max level', share(max), fm(max) + ' in seasons paying ' + ((dash.data('meta').data || [])[0] || { max_share: 22 }).max_share + '%+ of the cap'],
      ['Dead money for waived players', share(dead), fm(dead) + ' to players already waived'],
      ['Paid to players traded for', share(tradedIn), fm(tradedIn)],
      ['Team record', team ? BG.wl(team.wins, team.losses) : '—', team ? 'Playoffs ' + BG.wl(team.po_wins, team.po_losses) + (team.titles ? ' · ' + team.titles + (team.titles === 1 ? ' title' : ' titles') : team.finals ? ' · ' + team.finals + ' Finals' : '') : ''],
      ['Per team win', team && team.wins > 0 ? fm(tot / team.wins) : '—', 'Payroll ÷ regular-season wins']
    ];
    for (const [label, big, note] of tiles) {
      const d = document.createElement('div'); d.className = 'bg-card bg-tile';
      d.append(BG.span(label, null, null, null, 'bg-tile-label'), BG.span(big, null, null, null, 'bg-big'), BG.span(note, null, null, null, 'bg-tile-note'));
      el.append(d);
    }
  });

  // ---------- Sankey: deal type → role → player ----------
  function layoutSankey(rows, W, colorMode) {
    const narrow = W < 500, total = d3.sum(rows, (r) => r.money);
    const perP = d3.rollups(rows, (v) => ({ money: d3.sum(v, (r) => r.money), player: v[0].player, roleMoney: d3.rollup(v, (w) => d3.sum(w, (r) => r.money), (r) => r.role) }), (r) => r.pid)
      .map(([pid, o]) => ({ pid, ...o })).sort((a, b) => b.money - a.money);
    const maxQ = narrow ? 6 : 9;
    const kept = new Set(perP.filter((q, i) => i < maxQ && q.money / total >= 0.02).map((q) => q.pid));
    const rest = perP.filter((q) => !kept.has(q.pid)); if (rest.length === 1) kept.add(rest[0].pid);
    const roleIdx = Object.fromEntries(ROLES.map(([k], i) => [k, i]));
    const pKey = (r) => kept.has(r.pid) ? r.pid : '__other';
    const nOther = perP.filter((q) => !kept.has(q.pid)).length;
    const col0 = DEALS.map(([k, l]) => ({ id: 'd:' + k, key: k, label: l, col: 0, value: d3.sum(rows.filter((r) => r.cls === k), (r) => r.money) })).filter((n) => n.value > 0);
    const col1 = ROLES.map(([k, l]) => ({ id: 'r:' + k, key: k, label: l, col: 1, value: d3.sum(rows.filter((r) => r.role === k), (r) => r.money) })).filter((n) => n.value > 0);
    const dom = (q) => [...q.roleMoney.entries()].sort((a, b) => b[1] - a[1])[0][0];
    const col2 = perP.filter((q) => kept.has(q.pid)).sort((a, b) => roleIdx[dom(a)] - roleIdx[dom(b)] || b.money - a.money)
      .map((q) => ({ id: 'q:' + q.pid, key: q.pid, pid: q.pid, label: short(q.player, narrow), full: q.player, col: 2, value: q.money }));
    if (nOther) col2.push({ id: 'q:__other', key: '__other', label: 'Other players (' + nOther + ')', full: nOther + ' other players', col: 2, value: d3.sum(perP.filter((q) => !kept.has(q.pid)), (q) => q.money) });
    const nodes = new Map([...col0, ...col1, ...col2].map((n) => [n.id, n]));
    const ck = (r) => ckOf(colorMode, r);
    const L1 = d3.rollups(rows, (v) => d3.sum(v, (r) => r.money), (r) => r.cls, (r) => r.role, ck)
      .flatMap(([deal, rs]) => rs.flatMap(([role, cs]) => cs.map(([c, value]) => ({ s: 'd:' + deal, t: 'r:' + role, value, ck: c, tags: ['d:' + deal, 'r:' + role, 'c:' + c] }))));
    const L2 = d3.rollups(rows, (v) => d3.sum(v, (r) => r.money), (r) => r.role, pKey, ck)
      .flatMap(([role, qs]) => qs.flatMap(([q, cs]) => cs.map(([c, value]) => ({ s: 'r:' + role, t: 'q:' + q, value, ck: c, tags: ['r:' + role, 'q:' + q, 'c:' + c] }))));
    const links = [...L1, ...L2].filter((l) => l.value > 0);
    const top = 30, plotH = narrow ? 320 : 400, gap0 = 16, gutter = 32, gap2 = 10, nodeW = 12;
    const k = Math.min((plotH - gap0 * Math.max(0, col0.length - 1)) / total, (plotH - gutter * col1.length) / total, (plotH - gap2 * Math.max(0, col2.length - 1)) / total);
    const leftW = narrow ? 92 : 132, rightW = narrow ? 112 : 172;
    const x0 = leftW, x2 = W - rightW - nodeW, x1 = Math.round((x0 + x2) / 2);
    const place = (col, x, gap, pitch = 0) => {
      let y = 0, prev = -Infinity;
      for (const n of col) {
        const h = n.value * k; let y0 = y;
        if (y0 + h / 2 < prev + pitch) y0 = prev + pitch - h / 2;
        n.x = x; n.y0 = y0; n.y1 = y0 + h; prev = y0 + h / 2; y = n.y1 + gap;
      }
      return y - gap;
    };
    const shift = (col, dy) => col.forEach((n) => { n.y0 += dy; n.y1 += dy; });
    const h0 = place(col0, x0, gap0, 26), h1 = place(col1, x1, gutter), h2 = place(col2, x2, gap2, 28);
    const mid = top + gutter + h1 / 2;
    shift(col1, top + gutter); shift(col0, Math.max(top, mid - h0 / 2)); shift(col2, Math.max(top + 10, mid - h2 / 2));
    const yOf = (id) => nodes.get(id).y0, ckOrder = (l) => CK_ORDER.indexOf(l.ck);
    const outC = new Map(), inC = new Map();
    for (const l of links.slice().sort((a, b) => yOf(a.s) - yOf(b.s) || yOf(a.t) - yOf(b.t) || ckOrder(a) - ckOrder(b))) {
      const o = outC.get(l.s) ?? nodes.get(l.s).y0; l.sy0 = o; l.sy1 = o + l.value * k; outC.set(l.s, l.sy1);
    }
    for (const l of links.slice().sort((a, b) => yOf(a.t) - yOf(b.t) || yOf(a.s) - yOf(b.s) || ckOrder(a) - ckOrder(b))) {
      const o = inC.get(l.t) ?? nodes.get(l.t).y0; l.ty0 = o; l.ty1 = o + l.value * k; inC.set(l.t, l.ty1);
    }
    const H = Math.ceil(d3.max([...nodes.values()], (n) => Math.max(n.y1, (n.y0 + n.y1) / 2 + 14)) + 10);
    return { nodes, col0, col1, col2, links, total, x0, x1, x2, nodeW, H };
  }
  const ribbon = (l, L) => {
    const xs = L.nodes.get(l.s).x + L.nodeW, xt = L.nodes.get(l.t).x, mx = (xs + xt) / 2;
    return `M${xs},${l.sy0}C${mx},${l.sy0} ${mx},${l.ty0} ${xt},${l.ty0}L${xt},${l.ty1}C${mx},${l.ty1} ${mx},${l.sy1} ${xs},${l.sy1}Z`;
  };

  dash.draw('sankey', {
    mount: (el) => ({ svg: d3.select(el).append('svg').attr('role', 'img'), tip: d3.select(el).append('div').attr('class', 'bg-tip').attr('hidden', true) }),
    update: (el, { svg, tip }) => {
      const rows = flows(), p = P();
      BG.crossfade(el, svg, [curTeam(), p.color, p.money, p.mode, p.from, p.to].join('|'));
      svg.selectAll('*').remove();
      el.querySelectorAll('.bg-empty').forEach((n) => n.remove());
      if (!rows) { svg.attr('height', 40); return; }
      if (!rows.length) { svg.attr('height', 0); const e = document.createElement('p'); e.className = 'bg-empty'; e.textContent = 'No salary on record for this team in these seasons and contracts.'; el.append(e); return; }
      const avail = el.clientWidth || 640, W = avail < 600 ? Math.max(avail, 480) : avail;
      const L = layoutSankey(rows, W, p.color), pctOf = (v) => BG.pct(100 * v / L.total, 0);
      svg.attr('viewBox', `0 0 ${W} ${L.H}`).attr('height', null).attr('width', W > avail ? W : '100%').style('min-width', W > avail ? W + 'px' : null)
        .attr('aria-label', `${curTeam()} payroll ${BG.range(p)}: ${fm(L.total)} split by deal type, role and player`);
      [[L.x0 + L.nodeW / 2, 'Deal type'], [L.x1 + L.nodeW / 2, 'Role on team'], [L.x2 + L.nodeW / 2, 'Player']].forEach(([x, t]) =>
        svg.append('text').attr('class', 'dd-eyebrow').attr('x', x).attr('y', 10).attr('text-anchor', 'middle').text(t));
      const paths = svg.append('g').selectAll('path').data(L.links.slice().sort((a, b) => isDead(a.ck) - isDead(b.ck))).join('path').attr('class', 'dd-flow')
        .classed('dd-accent', (l) => isDead(l.ck)).attr('d', (l) => ribbon(l, L)).style('fill', (l) => colorOf(p.color, l.ck));
      const nodesArr = [...L.nodes.values()];
      svg.append('g').selectAll('rect').data(nodesArr).join('rect').attr('class', 'dd-node')
        .attr('x', (n) => n.x).attr('y', (n) => n.y0).attr('width', L.nodeW).attr('height', (n) => Math.max(0.5, n.y1 - n.y0));
      const lab = svg.append('g');
      for (const n of L.col0) {
        const cy = (n.y0 + n.y1) / 2;
        lab.append('text').attr('class', 'dd-name').attr('x', n.x - 8).attr('y', cy - 1).attr('text-anchor', 'end').text(n.label);
        lab.append('text').attr('class', 'dd-qty').attr('x', n.x - 8).attr('y', cy + 11).attr('text-anchor', 'end').text(fm(n.value) + ' · ' + pctOf(n.value));
      }
      for (const n of L.col1) {
        lab.append('text').attr('class', 'dd-name').attr('x', n.x + L.nodeW / 2).attr('y', n.y0 - 17).attr('text-anchor', 'middle').text(n.label);
        lab.append('text').attr('class', 'dd-qty').attr('x', n.x + L.nodeW / 2).attr('y', n.y0 - 6).attr('text-anchor', 'middle').text(fm(n.value) + ' · ' + pctOf(n.value));
      }
      for (const n of L.col2) {
        const cy = (n.y0 + n.y1) / 2;
        const t = lab.append('text').attr('class', n.pid ? 'dd-name bg-qblink-svg' : 'dd-name').attr('x', n.x + L.nodeW + 8).attr('y', cy - 1).text(n.label);
        if (n.pid) {
          const room = W - (n.x + L.nodeW + 8) - 2;
          BG.svgName(t, n.label);
          if (t.node().getComputedTextLength() > room) BG.svgName(t, short(n.full, true));
          t.attr('tabindex', 0).attr('role', 'link').attr('aria-label', 'Open ' + (n.full || n.label) + ' profile')
            .on('click', () => BG.open(n.pid))
            .on('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); BG.open(n.pid); } });
        }
        lab.append('text').attr('class', 'dd-qty').attr('x', n.x + L.nodeW + 8).attr('y', cy + 11).text(fm(n.value) + ' · ' + pctOf(n.value));
      }
      const focus = (tag) => { el.classList.toggle('dd-focus', !!tag); paths.classed('on', (l) => !!tag && l.tags.includes(tag)); };
      const nameOf = (id) => { const n = L.nodes.get(id); return n.full || n.label; };
      paths.on('pointerenter pointermove', (event, l) => {
        focus(null); paths.classed('on', (x) => x === l); el.classList.add('dd-focus');
        tip.attr('hidden', null).html('');
        tip.append('b').text(nameOf(l.s) + ' → ' + nameOf(l.t));
        tip.append('div').text(fm(l.value) + ' · ' + pctOf(l.value) + ' of the team’s payroll');
        if (!isDead(l.ck) && p.color === 'deal') tip.append('div').text('Paid on ' + DEAL_LABEL[l.ck].toLowerCase());
        if (!isDead(l.ck) && p.color === 'arrival') tip.append('div').text('Arrived: ' + (ARR_LABEL[l.ck] || l.ck).toLowerCase());
        BG.tipAt(tip, el, event);
      }).on('pointerleave', () => { focus(null); tip.attr('hidden', true); })
        .on('click', (e, l) => { const n = L.nodes.get(l.t); if (n.pid) BG.open(n.pid); });
      const hits = svg.append('g').selectAll('rect').data(nodesArr).join('rect').attr('class', 'dd-hit')
        .attr('x', (n) => n.x - 6).attr('y', (n) => n.y0 - 2).attr('width', L.nodeW + 12).attr('height', (n) => Math.max(8, n.y1 - n.y0 + 4)).style('fill', 'transparent');
      hits.on('pointerenter pointermove', (event, n) => {
        focus(n.id);
        tip.attr('hidden', null).html('');
        tip.append('b').text(n.full || n.label);
        tip.append('div').text(fm(n.value) + ' · ' + pctOf(n.value) + ' of the team’s payroll');
        if (n.pid) {
          for (const r of rows.filter((x) => x.pid === n.pid).sort((a, b) => a.first - b.first))
            tip.append('div').text(ROLE_LABEL[r.role] + ', ' + DEAL_LABEL[r.cls].toLowerCase() + (isDead(r.role) ? '' : ', ' + (ARR_LABEL[r.arrival] || 'arrival unknown').toLowerCase()) + ': ' + fm(r.money) + ' (' + BG.span2(r.first, r.last) + ')');
          tip.append('div').style('color', 'var(--color-fg-muted)').text('Tap for breakdown ›');
        }
        BG.tipAt(tip, el, event);
      }).on('pointerleave', () => { focus(null); tip.attr('hidden', true); })
        .on('click', (e, n) => { if (n.pid) BG.open(n.pid); });
    }
  });

  dash.draw('sankey-legend', (el) => {
    const p = P(), rows = flows() || [], live = rows.filter((r) => !isDead(r.role));
    const base = p.color === 'deal' ? DEALS.filter(([k]) => live.some((r) => r.cls === k))
      : p.color === 'arrival' ? ARRIVALS.filter(([k]) => live.some((r) => r.arrival === k))
      : ROLES.filter(([k]) => !isDead(k) && live.some((r) => r.role === k));
    const keys = [...base, ...ROLES.filter(([k]) => isDead(k) && rows.some((r) => r.role === k))];
    el.replaceChildren(...keys.map(([k, l]) => { const s = document.createElement('span'); const i = document.createElement('i'); i.className = 'sw-flow'; i.style.background = colorOf(p.color, k); s.append(i, l); return s; }));
  });
  dash.draw('sankey-aside', (el) => {
    const f = flows();
    if (!f || !f.length) { el.textContent = ''; return; }
    const tot = d3.sum(f, (r) => r.money), by = (pred) => d3.sum(f.filter(pred), (r) => r.money);
    const pc = (v) => v / tot < 0.005 ? 'under 1%' : Math.round(100 * v / tot) + '%';
    const top = d3.rollups(f, (v) => d3.sum(v, (r) => r.money), (r) => r.player).sort((a, b) => b[1] - a[1])[0];
    const parts = [];
    const st = by((r) => r.role === 'starter'), rot = by((r) => r.role === 'rotation'), rest = by((r) => r.role === 'bench' || r.role === 'inactive');
    if (st + rot + rest > 0) parts.push(pc(st) + ' of the money paid starters, ' + pc(rot) + ' rotation players and ' + pc(rest) + ' the end of the bench and players who didn’t play.');
    const dead = by((r) => isDead(r.role));
    if (dead > 0) parts.push(pc(dead) + ' was dead money for players the team had already waived (' + fm(dead) + ').');
    const rk = by((r) => r.cls === 'rookie' && !isDead(r.role)), ti = by((r) => r.arrival === 'traded');
    if (rk > 0) parts.push(pc(rk) + ' went to players on rookie deals.');
    if (ti > 0) parts.push(pc(ti) + ' went to players the team traded for.');
    parts.push(top[0] + ' drew the most: ' + fm(top[1]) + '.');
    el.textContent = parts.map((x) => x[0].toUpperCase() + x.slice(1)).join(' ');
  });

  dash.draw('team-table', BG.flipDraw((tb) => {
    const f = flows();
    tb.replaceChildren();
    if (!f) return;
    if (!f.length) { const td = tb.insertRow().insertCell(); td.colSpan = 7; td.className = 'bg-empty'; td.textContent = 'No salary on record for this team in these seasons.'; return; }
    const tot = d3.sum(f, (r) => r.money);
    const ps = d3.rollups(f, (v) => v, (r) => r.pid).map(([pid, v]) => ({
      pid, player: v[0].player, money: d3.sum(v, (r) => r.money), dead: d3.sum(v.filter((r) => isDead(r.role)), (r) => r.money),
      roles: d3.rollups(v.filter((r) => !isDead(r.role)), (w) => d3.sum(w, (r) => r.seasons), (r) => r.role),
      arrivals: [...new Set(v.filter((r) => !isDead(r.role)).map((r) => r.arrival))].map((a) => ARR_LABEL[a] || a),
      first: d3.min(v, (r) => r.first), last: d3.max(v, (r) => r.last), g: v[0].team_g, gs: v[0].team_gs, ws: v[0].team_ws
    })).sort((a, b) => b.money - a.money).slice(0, 40);
    for (const q of ps) {
      const tr = tb.insertRow(); BG.rowLink(tr, q.pid);
      const add = (t, cls) => { const td = tr.insertCell(); if (cls) td.className = cls; td.textContent = t; return td; };
      add('', 'bg-name').append(BG.span(q.player, null, null, null, 'bg-qblink'), BG.span(BG.span2(q.first, q.last), null, null, null, 'bg-meta'));
      const roleTxt = q.roles.sort((a, b) => ROLE_KEYS.indexOf(a[0]) - ROLE_KEYS.indexOf(b[0])).map(([k, n]) => ROLE_LABEL[k].replace(' (played)', '') + ' ×' + n).join(', ');
      add([q.arrivals.map((a) => a.replace(/ \(.*\)$/, '')).join(' / '), roleTxt, q.dead ? 'dead money after a waiver' : ''].filter(Boolean).join(' · ') || 'Dead money only', 'bg-hide-sm');
      add(fm(q.money), 'num'); add(BG.pct(100 * q.money / tot, 0), 'num'); add(q.dead ? fm(q.dead) : '—', 'num bg-hide-sm');
      add(q.g ? BG.num(q.g) + ' (' + BG.num(q.gs) + ')' : '—', 'num'); add(q.g ? BG.num(q.ws, 1) : '—', 'num bg-hide-sm');
    }
    const n = new Set(f.map((r) => r.pid)).size;
    if (n > ps.length) { const td = tb.insertRow().insertCell(); td.colSpan = 7; td.className = 'bg-empty'; td.textContent = (n - ps.length) + ' more players with smaller shares not listed.'; }
  }));

  dash.draw('teambars-title', (el) => { const p = P(); el.textContent = 'Payroll (' + MONEY[p.money].label.toLowerCase() + ') by team, ' + BG.range(p); });
  dash.draw('team-bars', {
    mount: (el) => ({ legend: d3.select(el).append('div').attr('class', 'bg-legend').style('margin-bottom', '8px'), svg: d3.select(el).append('svg').attr('role', 'img').attr('class', 'bg-tbar'), tip: d3.select(el).append('div').attr('class', 'bg-tip').attr('hidden', true) }),
    update: (el, { svg, tip, legend }) => {
      const t = totals(), p = P();
      BG.crossfade(el, svg, [p.money, p.mode, p.from, p.to].join('|'));
      svg.selectAll('*').remove(); legend.selectAll('*').remove();
      if (t) for (const [k, l] of ROLES) if (t.some((r) => r[k] > 0)) { const s = legend.append('span'); s.append('i').attr('class', 'sw-flow').style('background', colorOf('role', k)); s.append('span').text(l); }
      if (!t || !t.length) { svg.attr('height', 40); return; }
      const rows = t.filter((r) => r.total > 0).sort((a, b) => b.total - a.total);
      const W = el.clientWidth - 32 || 600, rowH = 22, labelW = W < 500 ? 92 : 120, valW = W < 500 ? 60 : 84, H = rows.length * rowH + 8;
      svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', null).attr('aria-label', `Payroll for ${rows.length} teams, split by role`);
      const x = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.total)]).range([0, W - labelW - valW]);
      const cur = curTeam();
      const g = svg.selectAll('g.row').data(rows).join('g').attr('class', (r) => 'row' + (r.franchise === cur ? ' sel' : '')).attr('transform', (r, i) => `translate(0,${i * rowH + 4})`)
        .on('click', (e, r) => { dash.setParams({ team: r.franchise }); const s = document.getElementById('teams'); if (s) s.scrollIntoView({ behavior: BG.reduced() ? 'auto' : 'smooth', block: 'start' }); });
      g.append('rect').attr('class', 'hit').attr('x', 0).attr('y', 0).attr('width', W).attr('height', rowH);
      g.append('text').attr('class', 'lbl').attr('x', labelW - 8).attr('y', 15).attr('text-anchor', 'end').text((r) => r.franchise);
      g.each(function (r) {
        let x0 = labelW;
        for (const k of ROLE_KEYS) {
          if (!r[k]) continue;
          const w = x(r[k]);
          d3.select(this).append('rect').attr('x', x0).attr('y', 4).attr('width', Math.max(0, w)).attr('height', 14).style('fill', colorOf('role', k)).style('fill-opacity', r.franchise === cur ? 1 : 0.55).style('stroke', 'var(--color-panel)').style('stroke-width', 1);
          x0 += w;
        }
        d3.select(this).append('text').attr('class', 'lbl').attr('x', x0 + 6).attr('y', 15).text(fm(r.total));
      });
      g.on('pointerenter pointermove', (event, r) => {
        tip.attr('hidden', null).html('');
        tip.append('b').text(r.franchise + ' · ' + fm(r.total));
        for (const [k, l] of ROLES) if (r[k]) tip.append('div').text(l + ': ' + fm(r[k]) + ' (' + BG.pct(100 * r[k] / r.total, 0) + ')');
        tip.append('div').text('Record ' + BG.wl(r.wins, r.losses) + ' · playoffs ' + BG.wl(r.po_wins, r.po_losses) + (r.titles ? ' · ' + r.titles + (r.titles === 1 ? ' title' : ' titles') : ''));
        BG.tipAt(tip, el, event);
      }).on('pointerleave', () => tip.attr('hidden', true));
    }
  });
})();
