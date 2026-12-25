// Helpers shared by every sport's views: number formats, motion, table and chart transitions,
// small DOM builders. Loaded after d3 and the runtime, before a page's own views.
(function () {
  window.BG = window.BG || {};

  // Build a searchable name index once. Only mount a short list of matches.
  BG.playerSearch = (key, eligible, label) => {
    const normalize = s => s.normalize('NFD').replace(/[\u0300-\u036f.'’\-\s]/g, '').toLowerCase();
    let entries, selected, close;
    return input => {
      const id = dash.params()[key];
      if (entries) {
        if (selected !== id) { selected = id; close(); }
        return;
      }
      const players = dash.data('players').data;
      if (!players) return;
      entries = players.filter(eligible).map(r => ({
        id: r.player_url || r.pid, label: label(r), name: normalize(r.player)
      })).sort((a, b) => a.label.localeCompare(b.label));
      const labels = new Map(players.map(r => [r.player_url || r.pid, label(r)]));
      const list = document.getElementById('pick-options');
      const status = document.getElementById('pick-status');
      let matches = [], active = -1;
      close = () => {
        input.value = labels.get(selected) || '';
        input.setAttribute('aria-expanded', 'false');
        input.removeAttribute('aria-activedescendant');
        list.hidden = true;
        status.textContent = '';
        active = -1;
      };
      function choose(entry) {
        selected = entry.id;
        close();
        input.blur();
        BG.open(selected);
      }
      function highlight(index) {
        if (active >= 0) list.children[active].setAttribute('aria-selected', 'false');
        active = index;
        const option = list.children[index];
        option.setAttribute('aria-selected', 'true');
        input.setAttribute('aria-activedescendant', option.id);
        option.scrollIntoView({ block: 'nearest' });
      }
      function suggest() {
        const q = normalize(input.value);
        matches = entries.filter(r => r.name.includes(q)).slice(0, 12);
        active = -1;
        input.removeAttribute('aria-activedescendant');
        list.replaceChildren(...matches.map((entry, i) => {
          const option = document.createElement('div');
          option.id = 'pick-option-' + i;
          option.setAttribute('role', 'option');
          option.setAttribute('aria-selected', 'false');
          option.textContent = entry.label;
          option.onmousedown = e => e.preventDefault();
          option.onclick = () => choose(entry);
          return option;
        }));
        list.hidden = !matches.length;
        input.setAttribute('aria-expanded', String(!list.hidden));
        status.textContent = matches.length ? '' : 'No matching players';
      }
      selected = id;
      close();
      input.disabled = false;
      input.onfocus = () => input.select();
      input.oninput = suggest;
      input.onblur = close;
      input.onkeydown = e => {
        if (e.isComposing) return;
        if (e.key === 'Escape') { e.preventDefault(); close(); input.select(); }
        if (e.key === 'Enter' && !list.hidden) {
          e.preventDefault();
          choose(matches[Math.max(active, 0)]);
        }
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault();
          if (list.hidden) suggest();
          if (matches.length) highlight(e.key === 'ArrowDown' ? (active + 1) % matches.length :
            (active <= 0 ? matches.length - 1 : active - 1));
        }
      };
    };
  };

  BG.money = (v) => {
    if (v == null || !isFinite(v)) return '—';
    const a = Math.abs(v), s = v < 0 ? '-' : '';
    if (a >= 1e9) return s + '$' + (a / 1e9).toFixed(2) + 'B';
    if (a >= 1e7) return s + '$' + (a / 1e6).toFixed(1) + 'M';
    if (a >= 1e6) return s + '$' + (a / 1e6).toFixed(2) + 'M';
    if (a >= 1e3) return s + '$' + Math.round(a / 1e3) + 'K';
    return s + '$' + Math.round(a);
  };
  BG.tick = (v) => Math.abs(v) >= 1000 ? d3.format('~s')(v) : d3.format('~g')(v);
  BG.pct = (v, d = 1) => (v == null || !isFinite(v)) ? '—' : v.toFixed(d) + '%';
  BG.wl = (w, l, t) => (w == null ? '—' : BG.num(w) + '-' + BG.num(l) + (t ? '-' + BG.num(t) : ''));
  BG.num = (v, d = 0) => (v == null || !isFinite(v)) ? '—' : d3.format(',.' + d + 'f')(v);

  // ---- motion: one place for timing, and none at all for people who ask for reduced motion ----
  BG.reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  BG.dur = (ms) => (BG.reduced() ? 0 : ms);
  BG.EASE = d3.easeCubicOut;
  // count a number to its new value when the unit is unchanged (same money/production/games); swap it otherwise
  BG.tween = (el, value, fmt, unit) => {
    const sel = d3.select(el), prev = el.__tv, same = el.__tu === unit;
    el.__tv = value; el.__tu = unit;
    if (value == null || !isFinite(value) || prev == null || !isFinite(prev) || !same || prev === value || BG.reduced()) {
      sel.interrupt('num'); el.textContent = fmt(value); return;
    }
    const i = d3.interpolateNumber(prev, value);
    sel.transition('num').duration(380).ease(BG.EASE).textTween(() => (t) => fmt(i(t)));
  };

  // table rows slide from their old place to their new one (FLIP); rows that are new fade in
  BG.flipDraw = (draw) => (tb) => {
    const D = BG.dur(420), live = D && tb.offsetParent !== null;
    const before = new Map();
    if (live) for (const tr of tb.rows) if (tr.dataset.key) before.set(tr.dataset.key, tr.getBoundingClientRect().top);
    draw(tb);
    if (!live || !before.size) return;
    let moved = 0;
    const plan = [...tb.rows].filter((tr) => tr.dataset.key).map((tr) => {
      const old = before.get(tr.dataset.key), dy = old == null ? null : old - tr.getBoundingClientRect().top;
      if (old == null || Math.abs(dy) > 1) moved++;
      return [tr, dy];
    });
    if (!moved) return; // same rows in the same order: nothing to show
    for (const [tr, dy] of plan) {
      if (dy == null) tr.animate([{ opacity: 0 }, { opacity: 1 }], { duration: D * 0.6, delay: D * 0.35, easing: 'ease-out', fill: 'backwards' });
      else if (Math.abs(dy) > 1) tr.animate([{ transform: `translateY(${dy}px)` }, { transform: 'none' }], { duration: D, easing: 'cubic-bezier(.2,.8,.2,1)' });
    }
  };
  // a chart whose shape changes (another team, another color mode): fade the old drawing out over the new one.
  // Call before clearing the svg; sig names what the chart shows, so redraws that change nothing don't fade.
  BG.crossfade = (el, svg, sig) => {
    const changed = el.__sig != null && el.__sig !== sig, D = BG.dur(380);
    el.__sig = sig;
    el.querySelectorAll(':scope > .bg-ghost').forEach((n) => n.remove());
    const node = svg.node();
    if (!changed || !D || !node.childNodes.length || node.getBoundingClientRect().height === 0) return;
    const ghost = node.cloneNode(true), r = node.getBoundingClientRect(), er = el.getBoundingClientRect();
    ghost.classList.add('bg-ghost'); ghost.removeAttribute('role'); ghost.setAttribute('aria-hidden', 'true');
    Object.assign(ghost.style, { position: 'absolute', margin: '0', pointerEvents: 'none',
      left: (r.left - er.left - el.clientLeft + el.scrollLeft) + 'px', top: (r.top - er.top - el.clientTop + el.scrollTop) + 'px',
      width: r.width + 'px', height: r.height + 'px' });
    el.append(ghost);
    ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: D, easing: 'ease-out', fill: 'forwards' }).onfinish = () => ghost.remove();
    setTimeout(() => ghost.remove(), D + 150); // also if animations are paused
    node.animate([{ opacity: 0 }, { opacity: 1 }], { duration: D, easing: 'ease-out' });
  };

  // SVG name link: underlined name tspan + muted chevron tspan (text only, no markup)
  // place a chart tooltip beside the pointer, kept inside the chart
  BG.tipAt = (tip, el, event) => {
    const [mx, my] = d3.pointer(event, el), tw = tip.node().offsetWidth, th = tip.node().offsetHeight;
    tip.style('left', Math.max(4, Math.min(el.clientWidth - tw - 4, mx + 12)) + 'px').style('top', Math.max(4, my - th - 10) + 'px');
  };
  BG.svgName = (t, name) => { t.text(null); t.append('tspan').attr('class', 'bg-nm').text(name); t.append('tspan').attr('class', 'bg-chev').text(' ›'); return t; };
  BG.span = (text, source, field, where, cls) => {
    const s = document.createElement('span');
    s.textContent = text;
    if (source) { s.dataset.source = source; s.dataset.field = field; if (where) s.dataset.where = where; }
    if (cls) s.className = cls;
    return s;
  };

})();
