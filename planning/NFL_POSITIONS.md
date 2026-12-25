# Adding NFL positions

The default command `python fetch_qb_stats.py` still produces the original QB CSV.
`python fetch_qb_stats.py --position rb` is an opt-in **stats-only** pilot writing
`data/rb_season_stats.csv`. Both use the same historical nflverse parquet cache.
The pilot accepts RB rows with a carry or target, including zero-catch seasons.
Touches count carries and receptions. EPA per opportunity divides combined EPA
by carries plus targets. Missing EPA on an active side stays unknown.

Use `nfl_positions.player_index(data, ("qb", "rb"))` once an RB contract
crosswalk exists. Each position supplies `<position>_players.csv` with player_url
and gsis_id, optionally `<position>_pfr_ids.csv` with gsis_id and pfr_id.
The numeric OTC ID survives slug changes. The same player may appear in both
files. Keep original position URLs for legacy links. Never join missing IDs
or count the same player-season twice across positions.

Before publishing RBs, collect and reconcile their OTC history, use snap shares
for roles, and build separate RB season and contract datasets. Check trade
splits and missing IDs before ranking. Keep QB starts and Super Bowl filters
off the RB page. The current site deliberately continues to display QBs only.

Run `python -m pytest -q tests/test_positions.py` locally with pandas installed
for the offline mixed-position fixture. Identity tests use the standard library.
