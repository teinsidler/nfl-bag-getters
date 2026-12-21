// The NBA page's datasets, default params and data folder, read by js/runtime.js.
window.DASH_CONFIG = {
  sport: 'nba',
  dataDir: 'data/nba/',
  datasets: ['meta', 'cap_history', 'seasons', 'contracts', 'players', 'team_seasons', 'game_log'],
  defaults: { mode: 'all', money: 'cash', perf: 'ws', from: null, to: null, minmp: 2000, sort: 'most', player: '',
    csort: 'inflated_apy', view: 'players', part: 'reg', team: '', color: 'role', posort: 'po_ws', minstart: 0, title: 'any', pos: 'any' }
};
