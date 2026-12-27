// Tiny runtime for the dashboard's views: the same dash.* API the page was written against
// (calc, draw, data, params, setParams, onData), backed by static JSON in data/.
// A page can set window.DASH_CONFIG (in a script loaded before this one) to name its own datasets,
// default params and data folder; the NFL page uses the built-in values below.
(function () {
  const CFG = window.DASH_CONFIG || {};
  const DATASETS = CFG.datasets || ['meta', 'cap_history', 'seasons', 'dead_money', 'contracts', 'players', 'team_seasons', 'game_log'];
  const DEFAULTS = CFG.defaults || { mode: 'all', money: 'cash', perf: 'total_tds', from: null, to: null, minatt: 500, sort: 'most', qb: '',
    csort: 'inflated_apy', view: 'qbs', part: 'reg', team: '', color: 'role', posort: 'po_wins', minstart: 0, sb: 'any' };
  const DATA_DIR = CFG.dataDir || 'data/';
  // rows arrive as objects, or column-packed ({ columns: [...], rows: [[...], ...] }) to keep big files small
  const unpack = (j) => !j.columns ? j.rows : j.rows.map((r) => { const o = {}; j.columns.forEach((c, i) => { if (r[i] != null) o[c] = r[i]; }); return o; });

  const params = Object.assign({}, DEFAULTS);
  const data = {}, calcs = {}, cache = {}, draws = [], onDataFns = [], errors = [];
  window.__errors = errors; // read by the smoke test: draw errors are caught, not thrown

  const computeCalc = (id) => {
    const c = calcs[id];
    const inputs = c.inputs.map((i) => dash.data(i).data);
    if (inputs.some((x) => x == null)) return null;
    return c.fn(...inputs);
  };

  window.dash = {
    params: () => Object.assign({}, params),
    setParams(o, fromUrl) {
      const changed = Object.keys(o).filter((k) => String(params[k]) !== String(o[k]));
      Object.assign(params, o);
      if (!changed.length) return;
      if (!fromUrl) writeUrl(changed.some((k) => PUSH.includes(k)));
      invalidate(changed);
      if (base) run(); // only after all ranking dependencies are ready
    },
    // o.params (optional) lists the params a calc reads; it is then kept when only other params change
    calc(id, o) { calcs[id] = o; },
    data(id) {
      if (calcs[id]) {
        if (!(id in cache)) {
          try { cache[id] = computeCalc(id); } catch (e) { errors.push('calc ' + id + ': ' + e.stack); console.error('calc ' + id, e); cache[id] = null; }
        }
        return { status: cache[id] ? 'ok' : 'loading', data: cache[id] };
      }
      return data[id] ? { status: 'ok', data: data[id] } : { status: 'loading', data: null };
    },
    draw(name, f) { draws.push([name, f]); },
    onData(f) { onDataFns.push(f); }
  };

  // ---- state in the URL: ?qb=a-j-mccarron-3103&money=cap&from=2010, only what differs from the defaults ----
  // Opening a player, a team or a view adds a history entry; filters update the current one.
  const ID = 'qb' in DEFAULTS ? 'qb' : 'player', PUSH = [ID, 'view', 'team'];
  let base = null, slugOf = null, idOf = null; // set once the data is in

  function initUrl() {
    base = Object.assign({}, DEFAULTS, { from: params.from, to: params.to });
    // NFL ids are Over The Cap URLs: ".../player/a-j-mccarron/3103/" -> "a-j-mccarron-3103". NBA ids are short already.
    slugOf = new Map(data.players.map((r) => [r.player_url || r.pid, r.player_url ? r.player_url.replace(/^.*\/player\//, '').replace(/\/$/, '').replace(/\//g, '-') : r.pid]));
    idOf = new Map([...slugOf].map(([id, slug]) => [slug, id]));
  }

  // the values a control on the page offers; views index lookup tables with these, so nothing else may get through
  const offered = (k) => [...document.querySelectorAll('select#' + k + ' option')].map((o) => o.value)
    .concat([...document.querySelectorAll('button[data-' + k + ']')].map((b) => b.dataset[k]));

  function readUrl() {
    const q = new URLSearchParams(location.search), o = {}, meta = data.meta[0];
    for (const k of Object.keys(DEFAULTS)) {
      const v = q.get(k);
      if (v == null) continue;
      if (k === ID) { if (idOf.has(v)) o[k] = idOf.get(v); }
      else if (k === 'view' && CFG.sport === 'nba' && ['teams','players'].includes(v)) o.view = v;
      else if (k === 'team') { if (data.team_seasons.some((r) => r.franchise === v)) o[k] = v; }
      else if (k === 'from' || k === 'to') { if (/^\d{4}$/.test(v) && +v >= meta.first_stats_season && +v <= meta.current_season) o[k] = +v; }
      else if (offered(k).includes(v)) o[k] = typeof DEFAULTS[k] === 'number' ? +v : v;
    }
    const from = o.from ?? base.from, to = o.to ?? base.to;
    if (from > to) { o.from = to; o.to = from; }
    if (o[ID]) o.view = DEFAULTS.view; // profiles live on the players view
    return o;
  }

  function writeUrl(push) {
    if (!base) return;
    const q = new URLSearchParams(location.search); // keeps anything that isn't ours
    for (const k of Object.keys(DEFAULTS)) {
      if (String(params[k]) === String(base[k])) q.delete(k);
      else q.set(k, k === ID ? slugOf.get(params[k]) : params[k]);
    }
    const s = q.toString();
    if (s === new URLSearchParams(location.search).toString()) return;
    try { history[push ? 'pushState' : 'replaceState'](null, '', location.pathname + (s ? '?' + s : '') + location.hash); }
    catch (e) { /* a browser may refuse this for a local file; the page works without it */ }
  }

  window.addEventListener('popstate', () => {
    if (!base) return;
    dash.setParams(Object.assign({}, base, readUrl()), true);
    // the views leave a focused select alone, so put its value back here
    const el = document.activeElement;
    if (el && el.tagName === 'SELECT' && el.id in DEFAULTS && el.id !== 'team') el.value = String(params[el.id]);
  });

  // drop cached calcs that read a changed param, then everything computed from those
  function invalidate(changed) {
    const stale = new Set(Object.keys(calcs).filter((id) => !calcs[id].params || calcs[id].params.some((k) => changed.includes(k))));
    let grew = true;
    while (grew) {
      grew = false;
      for (const id in calcs) if (!stale.has(id) && calcs[id].inputs.some((i) => stale.has(i))) { stale.add(id); grew = true; }
    }
    for (const id of stale) delete cache[id];
  }

  // Reset only filters, keeping the current view, selected profile/team and sort.
  const more = document.getElementById('more-filters');
  const advanced = document.getElementById('advanced');
  const reset = document.getElementById('reset-filters');
  const extraKeys = ['part', ...Array.from(advanced.querySelectorAll('select'), el => el.id)];
  const filterKeys = ['mode', 'money', 'perf', 'from', 'to', ...extraKeys];
  more.addEventListener('click', () => {
    advanced.hidden = !advanced.hidden;
    more.setAttribute('aria-expanded', String(!advanced.hidden));
  });
  reset.addEventListener('click', () => {
    if (base) dash.setParams(Object.fromEntries(filterKeys.map(k => [k, base[k]])));
  });

  function run() {
    if (params[ID]) {
      requestDetail('contracts');
      requestDetail('game_log');
    }
    if (base) {
      const changed = k => String(params[k]) !== String(base[k]);
      const count = extraKeys.filter(changed).length;
      more.textContent = count ? 'More filters (' + count + ')' : 'More filters';
      reset.disabled = !filterKeys.some(changed);
    }
    for (const f of onDataFns) { try { f(); } catch (e) { errors.push('onData: ' + e.stack); } }
    paint();
  }

  function paint(only) {
    for (const [name, f] of draws) {
      if (only && !only.includes(name)) continue;
      document.querySelectorAll('[data-draw="' + name + '"]').forEach((el) => {
        if (el.closest('[hidden]')) return; // drawn when its view is shown
        try {
          if (typeof f === 'function') f(el);
          else {
            if (!el.__made) { el.replaceChildren(); el.__made = f.mount(el); }
            f.update(el, el.__made);
          }
        } catch (e) { errors.push(name + ': ' + e.stack); console.error('draw ' + name, e); }
      });
    }
  }

  let queued = false;
  function schedule() {
    if (queued || !base) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; run(); });
  }

  let lastWidth = window.innerWidth;
  window.addEventListener('resize', () => { if (window.innerWidth !== lastWidth) { lastWidth = window.innerWidth; schedule(); } });

  async function fetchRows(name) {
    if (window.DASH_INLINE) return window.DASH_INLINE[name];
    const r = await fetch(DATA_DIR + name + '.json');
    if (!r.ok) throw new Error(name + '.json: HTTP ' + r.status);
    return unpack(await r.json());
  }

  // These tables have no downstream calculations. Repaint their consumers only,
  // so a late response never replaces a focused row or resets a search.
  const details = {
    contracts: ['qb-contracts', 'pl-contracts', 'ctable', 'cap-moves'],
    game_log: ['qb-games', 'pl-games', 'qb-games-title', 'pl-games-title']
  };
  const requested = new Set();
  async function requestDetail(name) {
    if (data[name] || requested.has(name)) return;
    requested.add(name);
    const notice = document.getElementById(name + '-status');
    notice.textContent = name === 'contracts' ? 'Loading contracts…' : 'Loading game logs…';
    try {
      data[name] = await fetchRows(name);
      notice.replaceChildren();
      paint(details[name]);
    } catch (e) {
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.textContent = name === 'contracts' ? 'Retry contracts' : 'Retry game logs';
      retry.onclick = () => { requested.delete(name); requestDetail(name); };
      notice.replaceChildren('Could not load optional data. ', retry);
    }
  }

  async function load() {
    try {
      const initial = DATASETS.filter(n => window.DASH_INLINE || !(n in details));
      await Promise.all(initial.map(async n => { data[n] = await fetchRows(n); }));
    } catch (e) {
      errors.push('load: ' + e.message);
      document.documentElement.classList.remove('is-loading');
      const bar = document.getElementById('load-error');
      if (bar) { bar.hidden = false; bar.textContent = 'The data didn’t load (' + e.message + '). Try reloading the page.'; }
      return;
    }
    const meta = data.meta[0] || {};
    if (params.from == null) params.from = meta.first_stats_season;
    if (params.to == null) params.to = CFG.sport === "nba" ? meta.last_complete_season : meta.through_season;
    initUrl();
    Object.assign(params, readUrl());
    writeUrl(false); // tidy away anything invalid
    for (const k in cache) delete cache[k]; // drop anything computed before the data arrived
    document.documentElement.classList.remove('is-loading');
    run();
    if (!window.DASH_INLINE && 'IntersectionObserver' in window) {
      const observer = new IntersectionObserver(entries => {
        if (entries.some(entry => entry.isIntersecting)) {
          observer.disconnect();
          requestDetail('contracts');
        }
      }, { rootMargin: '600px' });
      for (const section of document.querySelectorAll('#cap, #contracts')) observer.observe(section);
    } else if (!window.DASH_INLINE) requestDetail('contracts');
    const profile = params[ID] && document.getElementById(ID);
    if (profile && window.scrollY === 0) profile.scrollIntoView({ block: 'start' }); // a link to a player opens at the profile
  }

  document.addEventListener('DOMContentLoaded', load);
})();
