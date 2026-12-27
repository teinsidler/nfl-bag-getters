// NBA page core: money and production measures, the per-player calc, controls. Mirrors js/views/core.js.
(function () {
  const SEL = Object.assign({}, window.DASH_CONFIG.defaults);
  window.BG = window.BG || {};
  const P = () => Object.assign({}, SEL, dash.params());
  BG.P = P;

  BG.MONEY = {
    cash: { label: 'Salary paid', short: 'Salary', pct: false },
    cash_adj: { label: 'Salary (2026-27 cap $)', short: '2026-27 $', pct: false },
    cap_share: { label: 'Share of the salary cap', short: 'Cap share', pct: true },
    dead: { label: 'Dead money', short: 'Dead money', pct: false }
  };
  // part: counted from the regular season, the playoffs or both ("Games counted")
  BG.PERF = {
    ws: { label: 'Win shares', short: 'WS', word: 'win shares', per: 'win share', scale: 1, dec: 1, floor: 1, one: 'win share' },
    pts: { label: 'Points', short: 'Points', word: 'points', per: '1,000 points', scale: 1000 },
    vorp: { label: 'VORP (value over replacement)', short: 'VORP', word: 'VORP', per: 'VORP point', scale: 1, dec: 1, floor: 0.5 },
    games: { label: 'Games played', short: 'Games', word: 'games', per: 'game', scale: 1, one: 'game' },
    gs: { label: 'Games started', short: 'Starts', word: 'starts', per: 'start', scale: 1, one: 'start' },
    mp: { label: 'Minutes played', short: 'Minutes', word: 'minutes', per: '1,000 minutes', scale: 1000 },
    trb: { label: 'Rebounds', short: 'Rebounds', word: 'rebounds', per: '100 rebounds', scale: 100 },
    ast: { label: 'Assists', short: 'Assists', word: 'assists', per: '100 assists', scale: 100 },
    fg3: { label: '3-pointers made', short: '3PM', word: '3-pointers', per: '3-pointer', scale: 1, one: '3-pointer' },
    tov: { label: 'Turnovers', short: 'TOs', word: 'turnovers', per: 'turnover', scale: 1, inverse: true, one: 'turnover' }
  };
  const STATS = ['g', 'gs', 'mp', 'pts', 'trb', 'ast', 'stl', 'blk', 'tov', 'fg3', 'ws', 'vorp'];
  const KEY = { games: 'g' }; // perf key -> season field
  BG.field = (k) => KEY[k] || k;

  BG.fmtMoney = (v, key) => BG.MONEY[key || P().money].pct ? BG.pct(v, v < 10 ? 2 : 1) : BG.money(v);
  BG.dec = (k) => (BG.PERF[k] && BG.PERF[k].dec) || 0;
  BG.PART = { reg: 'regular season', post: 'playoffs', all: 'regular season and playoffs' };
  BG.perfOf = (r, k, part) => {
    const f = BG.field(k), a = r[f] || 0, b = r['po_' + f] || 0;
    return part === 'post' ? b : part === 'all' ? a + b : a;
  };
  BG.inv = (p) => !!BG.PERF[p.perf].inverse;
  BG.isBag = (r, rate, p) => BG.inv(p) ? r.per_unit < rate.rate : r.per_unit > rate.rate;
  BG.bagSort = (rows, p) => rows.slice().sort((a, b) => BG.inv(p) ? a.per_unit - b.per_unit : b.per_unit - a.per_unit);
  BG.unit = (v, p) => {
    if (v == null || !isFinite(v)) return '—';
    const m = BG.MONEY[p.money];
    return (m.pct ? BG.pct(v, v < 1 ? 3 : 2) : BG.money(v)) + ' / ' + BG.PERF[p.perf].per;
  };
  // seasons are keyed by the year they start: 2026 -> "2026-27"
  BG.season = (y) => y == null ? '—' : y + '-' + String((+y + 1) % 100).padStart(2, '0');
  BG.span2 = (a, b) => a === b ? BG.season(a) : BG.season(a) + ' to ' + BG.season(b);
  BG.range = (p) => +p.from === +p.to ? BG.season(+p.from) : BG.season(+p.from) + ' to ' + BG.season(+p.to);
  BG.classOk = (c, p) => p.mode === 'all' || (p.mode === 'rookie' ? c === 'rookie' : c !== 'rookie');
  BG.DEALS = [['rookie', 'Rookie deal'], ['max', 'Max-level pay'], ['veteran', 'Veteran deal'], ['minimum', 'Near-minimum pay'], ['unknown', 'No pay on record']];
  BG.DEAL_LABEL = Object.fromEntries(BG.DEALS);
  BG.DEAL_VAR = { rookie: '--dd-rookie', max: '--dd-tradedfor', veteran: '--dd-veteran', minimum: '--dd-nodeal', unknown: '--dd-unknown' };
  // the salary cap timeline (js/cap.js): seasons as "2016-17", ticks by the year a season ends
  const ROOKIE_DEALS = new Set(['Rookie scale', 'Two-way', 'Drafted (2nd round)']);
  BG.CAP = {
    label: BG.season, tick: (v) => "'" + String((+v + 1) % 100).padStart(2, '0'),
    intro: 'The salary cap each season (bars), beside the most any player was paid and the median salary (lines).',
    topLabel: 'Highest salary', topWord: 'the top salary', median: true,
    maxShare: () => ((dash.data('meta').data || [])[0] || { max_share: 22 }).max_share,
    first: (c) => c.first, pid: (c) => c.pid, newDeal: (c) => !ROOKIE_DEALS.has(c.contract_type),
    dealsWord: 'Biggest deals starting that season'
  };

  // player names and positions, from players.json
  let pmap = null, psrc = null;
  BG.pl = (pid) => {
    const d = dash.data('players').data;
    if (!Array.isArray(d)) return null;
    if (psrc !== d) { psrc = d; pmap = new Map(d.map((r) => [r.pid, r])); }
    return pmap.get(pid) || null;
  };

  dash.calc('leaders', {
    title: 'NBA pay vs production',
    description: 'One row per player for the contracts and seasons picked on the page: money, production and money per unit of production.',
    inputs: ['seasons', 'players', 'meta'],
    params: ['mode', 'money', 'perf', 'from', 'to', 'minmp', 'part', 'minstart', 'title', 'pos'],
    fn: (seasons, players, meta) => {
      const M = meta[0];
      const p = Object.assign({}, SEL, { from: M.first_stats_season, to: M.last_complete_season }, dash.params());
      const from = +p.from, to = +p.to, perf = BG.PERF[p.perf], scale = perf.scale;
      const info = new Map(players.map((r) => [r.pid, r]));
      const by = new Map();
      const get = (pid) => {
        if (!by.has(pid)) {
          const pl = info.get(pid) || {};
          const r = { pid, player: pl.player || pid, pos: pl.pos || null, years: new Set(), starterYears: new Set(), first: null, last: null, team: null, teamG: -1,
            cash: 0, cash_adj: 0, cap_share: 0, dead: 0, titles: 0, finals: 0, all_star: 0 };
          for (const k of STATS) { r[k] = 0; r['po_' + k] = 0; }
          by.set(pid, r);
        }
        return by.get(pid);
      };
      for (const s of seasons) {
        if (!s.paid || s.season < from || s.season > to || !BG.classOk(s.cls, p)) continue;
        if (p.pos !== 'any' && (info.get(s.pid) || {}).pos !== p.pos) continue;
        const r = get(s.pid);
        r.years.add(s.season);
        if (r.first == null || s.season < r.first) r.first = s.season;
        // latest team: the season's team where he played the most games (or was paid)
        const g = s.g || 0;
        if (r.last == null || s.season > r.last || (s.season === r.last && g > r.teamG)) { r.last = s.season; r.team = s.team; r.teamG = g; }
        const pay = s.salary || 0;
        r.cash += pay; r.cash_adj += pay * (s.f || 1); r.cap_share += s.cap_pct || 0;
        if (s.role === 'dead') r.dead += pay;
        for (const k of STATS) { r[k] += s[k] || 0; r['po_' + k] += s['po_' + k] || 0; }
        if (s.role === 'starter') r.starterYears.add(s.season);
        if (s.title) r.titles += 1;
        if (s.finals) r.finals += 1;
        if (s.awards && s.awards.split(',').includes('AS')) r.all_star += 1;
      }
      const rows = [];
      for (const r of by.values()) {
        r.seasons = r.years.size; r.starter_seasons = r.starterYears.size; delete r.years; delete r.starterYears; delete r.teamG;
        r.ws = Math.round(r.ws * 10) / 10; r.po_ws = Math.round(r.po_ws * 10) / 10;
        r.vorp = Math.round(r.vorp * 10) / 10; r.po_vorp = Math.round(r.po_vorp * 10) / 10;
        r.cap_share = Math.round(r.cap_share * 100) / 100; r.cash_adj = Math.round(r.cash_adj);
        r.money = r[p.money];
        r.perf = BG.perfOf(r, p.perf, p.part);
        if (perf.dec) r.perf = Math.round(r.perf * 10) / 10;
        r.per_po_ws = r.po_ws >= 0.5 && r.money > 0 ? Math.round(r.money / r.po_ws) : null;
        const floor = perf.floor || 0; // tiny win-share totals would give absurd rates
        r.per_unit = r.perf > floor && r.money > 0 ? r.money / (r.perf / scale) : null;
        if (r.per_unit != null) r.per_unit = p.money === 'cap_share' ? Math.round(r.per_unit * 1000) / 1000 : Math.round(r.per_unit);
        const titleOk = { any: true, finals: r.finals > 0, won: r.titles > 0, won2: r.titles >= 2, none: r.finals === 0 }[p.title] ?? true;
        r.eligible = r.starter_seasons >= +p.minstart && titleOk;
        r.ranked = r.eligible && r.per_unit != null && r.mp >= +p.minmp;
        rows.push(r);
      }
      return rows;
    }
  });

  dash.calc('league', {
    title: 'League rate for the selection',
    description: 'Total money divided by total production across every ranked player.',
    inputs: ['leaders'],
    params: ['perf', 'money'],
    fn: (leaders) => {
      const p = P(), scale = BG.PERF[p.perf].scale;
      const ranked = (leaders || []).filter((r) => r.ranked);
      const money = d3.sum(ranked, (r) => r.money), perf = d3.sum(ranked, (r) => r.perf);
      const rate = perf > 0 ? money / (perf / scale) : null;
      return [{ players: ranked.length, money, perf, rate: rate == null ? null : (p.money === 'cap_share' ? Math.round(rate * 1000) / 1000 : Math.round(rate)) }];
    }
  });

  BG.ranked = () => {
    const L = dash.data('leaders');
    if (L.status !== 'ok' || !Array.isArray(L.data)) return null;
    const p = P(), bag = BG.bagSort(L.data.filter((r) => r.ranked), p);
    return p.sort === 'least' ? bag.reverse() : bag;
  };
  BG.rate = () => { const g = dash.data('league'); return g.status === 'ok' && g.data && g.data[0] ? g.data[0] : null; };
  BG.where = (pid) => 'pid=' + encodeURIComponent(pid);
  BG.nowTeam = (pid) => { const pl = BG.pl(pid); return pl ? pl.current_team : null; };
  BG.teamLabel = (pid, team) => { const now = BG.nowTeam(pid); return now && now !== team ? team + ' · now ' + now : (team || '—'); };

  // "Data through Dec 20 (425 games of 2026-27) · refreshed Dec 21, 2026"
  dash.draw('fresh', (el) => {
    const M = (dash.data('meta').data || [])[0];
    if (!M || !M.through_date) { el.textContent = ''; return; }
    const d = (s) => new Date(s + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
    el.textContent = 'Data through ' + d(M.through_date).replace(/, \d{4}$/, '') + (M.through_games ? ' (' + BG.num(M.through_games) + ' games of ' + BG.season(M.through_season) + ')' : '') + ' · refreshed ' + d(M.refreshed);
  });

  dash.draw('max-share', (el) => { const M = (dash.data('meta').data || [])[0]; if (M) el.textContent = M.max_share; });
  dash.draw('min-share', (el) => { const M = (dash.data('meta').data || [])[0]; if (M) el.textContent = M.min_share; });

  // where a player was opened from, so closing the profile puts the reader back there
  let returnTo = null;
  BG.open = (pid) => {
    if (!P().player) {
      const a = document.activeElement, row = a && a.closest ? a.closest('tr.bg-row') : null;
      returnTo = { key: row ? row.dataset.key : null, where: row ? row.closest('[data-draw]').dataset.draw : null, y: window.scrollY, view: P().view };
    }
    const lostFocus = document.activeElement && document.activeElement !== document.body;
    dash.setParams({ player: pid, view: 'players' });
    const el = document.getElementById('player');
    if (!el) return;
    if (lostFocus && (document.activeElement === document.body || document.activeElement.closest('[hidden]'))) {
      const h = el.querySelector('[data-draw="pl-name"]');
      if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
    }
    requestAnimationFrame(() => el.scrollIntoView({ behavior: BG.reduced() ? 'auto' : 'smooth', block: 'start' }));
  };
  BG.close = () => {
    const back = returnTo; returnTo = null;
    dash.setParams(back && back.view ? { player: '', view: back.view } : { player: '' });
    if (!back) return;
    const box = back.where && document.querySelector('[data-draw="' + back.where + '"]');
    const row = box && !box.closest('[hidden]') ? [...box.querySelectorAll('tr.bg-row')].find((tr) => tr.dataset.key === back.key) : null;
    if (row) { row.scrollIntoView({ block: 'center', behavior: 'auto' }); row.focus({ preventScroll: true }); }
    else window.scrollTo({ top: back.y, behavior: 'auto' });
  };
  // a clickable table row that opens a player
  BG.rowLink = (tr, pid) => {
    tr.className = 'bg-row'; tr.dataset.key = pid; tr.tabIndex = 0;
    tr.onclick = () => BG.open(pid);
    tr.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); BG.open(pid); } };
  };

  // ---- controls ----
  const setP = (o) => dash.setParams(o);
  let pending = null;
  for (const k of ['mode', 'sort', 'view', 'part', 'color']) {
    document.querySelectorAll('[data-' + k + ']').forEach((b) => b.addEventListener('click', () => {
      document.querySelectorAll('[data-' + k + ']').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
      pending = Object.assign(pending || {}, { [k]: b.dataset[k] });
      const flush = () => {
        if (!pending) return;
        const o = pending; pending = null;
        if (o.view === 'teams') { o.player = ''; returnTo = null; }
        setP(o);
      };
      requestAnimationFrame(() => setTimeout(flush, 0));
      setTimeout(flush, 60);
    }));
  }
  const SELECTS = [['money', 'money'], ['perf', 'perf'], ['from', 'from', true], ['to', 'to', true], ['minmp', 'minmp', true], ['csort', 'csort'],
    ['posort', 'posort'], ['minstart', 'minstart', true], ['title', 'title'], ['pos', 'pos']];
  for (const [id, name, isNum] of SELECTS) {
    document.querySelectorAll('#' + id).forEach((el) => el.addEventListener('change', () => {
      const v = isNum ? Number(el.value) : el.value, o = { [name]: v };
      if (name === 'from' && v > +P().to) o.to = v;
      if (name === 'to' && v < +P().from) o.from = v;
      setP(o);
    }));
  }
  document.querySelectorAll('#player-close').forEach((b) => b.addEventListener('click', () => BG.close()));

  // season options and "current cap dollars" wording come from data/nba/meta.json
  let metaDone = false;
  const applyMeta = () => {
    const M = (dash.data('meta').data || [])[0];
    if (!M || metaDone) return;
    metaDone = true;
    const cy = BG.season(M.current_season), inProgress = M.last_complete_season < M.current_season;
    BG.capYear = cy;
    BG.MONEY.cash_adj.label = 'Salary (' + cy + ' cap $)'; BG.MONEY.cash_adj.short = cy + ' $';
    document.querySelectorAll('[data-capyear]').forEach((el) => { el.textContent = cy; });
    document.querySelectorAll('[data-captext]').forEach((el) => { el.textContent = el.dataset.captext.replace('{y}', cy); });
    document.querySelectorAll('[data-inprogress]').forEach((el) => { el.hidden = !inProgress; });
    for (const sel of document.querySelectorAll('#from, #to')) {
      sel.replaceChildren();
      for (let y = M.first_stats_season; y <= M.current_season; y++) {
        const o = document.createElement('option'); o.value = String(y);
        o.textContent = BG.season(y) + (y === M.current_season && inProgress ? ' (in progress)' : '');
        sel.append(o);
      }
    }
  };

  dash.onData(() => {
    applyMeta();
    const p = P();
    for (const link of document.querySelectorAll('.mast details.current a')) {
      const view = p.view === 'teams' ? '?view=teams' : p.pos === 'any' ? '' : '?pos=' + p.pos;
      if (link.search === view) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
    for (const k of ['mode', 'sort', 'view', 'part', 'color']) document.querySelectorAll('[data-' + k + ']').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset[k] === String(p[k]))));
    if (pending) for (const k in pending) document.querySelectorAll('[data-' + k + ']').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset[k] === pending[k])));
    document.querySelectorAll('.bg-only-players').forEach((el) => { el.hidden = p.view === 'teams'; });
    document.querySelectorAll('.bg-only-teams').forEach((el) => { el.hidden = p.view !== 'teams'; });
    for (const [id, name] of SELECTS) {
      document.querySelectorAll('#' + id).forEach((el) => { if (document.activeElement !== el) el.value = String(p[name]); });
    }
    document.querySelectorAll('#player').forEach((el) => { el.hidden = !p.player || p.view === 'teams'; });
  });
})();
