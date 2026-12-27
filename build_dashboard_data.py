"""Build the JSON files the QB Bag Getters dashboard reads.

Run last, after fetch_qb_contracts.py, fetch_qb_stats.py, add_rookie_contracts.py,
fetch_qb_profiles.py and fix_profile_quirks.py.

Also reads fetch_qb_wins.py's qb_game_starts.csv and fetch_qb_pbp_stats.py's qb_season_pbp.csv.

Writes data/dashboard/{seasons,dead_money,contracts,players,cap_factors,cap_history,team_seasons,game_log,meta}.json, each
{"rows": [...], "meta": [...]}; meta carries this script's source so readers can check it.

Rules
- A season counts under the latest non-practice-squad contract the QB signed on or before
  that year (same team first, any team otherwise). Drafted/UDFA contracts are "rookie",
  every other type is "veteran", and a season with no contract on record is "unknown".
- Dead money charged in year Y by team T is attributed to the QB's latest contract with T
  signed on or before Y.
- Season cash comes from OTC's season history. Money paid out as dead money is in the
  dead money table, so the dashboard adds the two together.
- OTC drops a season from the season history when a QB is released during it, and lists that
  year's pay as dead money only. If he played for that team that year, the charge becomes his
  season row (cash and cap from the charge), so his pay and his stats stay together.
- Projected seasons (after the current one) and void years are dropped.
- Cap-adjusted dollars use OTC's own inflation factor (current-season cap / that year's
  cap), read off OTC's "inflated" contract values.
- Stats come from nflverse (1999+). A paid season from 1999 on with no stats row is a
  season with zero production.
- Wins, losses and starts are the QB's starts (nflverse: the QB who took most snaps).
  WPA, playoff turnovers and clutch drives come from play-by-play. Regular-season and
  playoff values are kept in separate columns (po_ prefix = playoffs).
- Team role (for the team page): "starter" = most starts for that franchise that season,
  "spot" = some starts, "backup" = played but no starts, "inactive" = no games.
  Dead money rows are money for a QB no longer on that deal.
- How a QB arrived (arrival, per stint with a franchise): "homegrown" = his rookie deal
  (drafted or undrafted) was with this team, "traded" = the contract before the one in force
  at the start of the stint ended "Traded", "signed" = anything else (free agency, waiver claim).
- How a dead charge came about (exit, from the status of the contract it is charged to):
  traded, released (incl. post-June 1 and waiver claims), void (void years accelerating at
  expiry), retired, other (renegotiations, or a charge pointing at another team's contract).
"""
import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from nfl_positions import player_index

DATA = Path(__file__).parent / "data"
OUT = DATA / "dashboard"
ROOKIE_TYPES = {"Drafted", "UDFA"}
FIRST_STATS_SEASON = 1999
# latest league salary cap known here (year, dollars); update each March when the NFL sets the new cap
LEAGUE_CAP = (2025, 279.2e6)
# What was behind the cap's biggest moves, shown beside the cap timeline (site/js/cap.js). Keep each
# to league history that is on record; leave a season out rather than guess at a cause.
CAP_NOTES = {
    2006: "A CBA extension signed in March raised the players' share of league revenue.",
    2010: "The owners had opted out of the CBA, leaving its final season without a salary cap.",
    2011: "A lockout from March to July ended with a new 10-year CBA. The cap came in below 2009's.",
    2020: "First season of the 2020 CBA, signed in March, which runs through 2030.",
    2021: "Revenue lost to COVID-19 in 2020, a season played mostly without fans, cut the cap. "
          "The league and players spread the loss over several seasons.",
    2022: "The cap bounced back after the COVID-19 drop.",
    2023: "New 11-year TV deals with CBS, Fox, NBC and ESPN, signed in 2021, began.",
}
UNCAPPED = {2010}
# franchise names: OTC nicknames and nflverse abbreviations (relocations folded in)
OTC_FRANCHISE = {"Redskins": "Washington", "Commanders": "Washington", "Washington": "Washington", "Oilers": "Titans"}
ABBR = {"ARI": "Cardinals", "ATL": "Falcons", "BAL": "Ravens", "BUF": "Bills", "CAR": "Panthers", "CHI": "Bears",
        "CIN": "Bengals", "CLE": "Browns", "DAL": "Cowboys", "DEN": "Broncos", "DET": "Lions", "GB": "Packers",
        "HOU": "Texans", "IND": "Colts", "JAX": "Jaguars", "KC": "Chiefs", "LA": "Rams", "STL": "Rams",
        "LAC": "Chargers", "SD": "Chargers", "LV": "Raiders", "OAK": "Raiders", "MIA": "Dolphins", "MIN": "Vikings",
        "NE": "Patriots", "NO": "Saints", "NYG": "Giants", "NYJ": "Jets", "PHI": "Eagles", "PIT": "Steelers",
        "SEA": "Seahawks", "SF": "49ers", "TB": "Buccaneers", "TEN": "Titans", "WAS": "Washington"}


def clean(v):
    if v is None:
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        if math.isnan(v) or math.isinf(v):
            return None
        return round(float(v), 4)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    return v


def write(name: str, df: pd.DataFrame, notes: list[str]) -> None:
    rows = [{k: clean(v) for k, v in r.items()} for r in df.to_dict("records")]
    meta = [{"label": "Built by", "value": Path(__file__).read_text(), "type": "code", "lang": "python"}]
    meta += [{"label": "Note", "value": n} for n in notes]
    (OUT / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}, separators=(",", ":")))
    print(f"{name}: {len(rows)} rows, {(OUT / f'{name}.json').stat().st_size / 1024:.0f} KB")


NFLVERSE = ("https://github.com/nflverse/nflverse-data/releases/download/"
            "stats_player/stats_player_reg_{year}.parquet")


def add_other_position_rows(stats: pd.DataFrame, ids: set, first: int, last: int) -> pd.DataFrame:
    """Append nflverse season rows for these players that qb_season_stats.csv left out
    (any position label), with the same columns and derived rate stats."""
    cache = DATA / "nflverse_cache"
    cache.mkdir(exist_ok=True)
    have = set(zip(stats.player_id, stats.season))
    extra = []
    for year in range(max(first, FIRST_STATS_SEASON), last + 1):
        f = cache / f"stats_player_reg_{year}.parquet"
        if not f.exists():
            pd.read_parquet(NFLVERSE.format(year=year)).to_parquet(f)
        df = pd.read_parquet(f)
        df = df[df.player_id.isin(ids)]
        df = df[[(p, y) not in have for p, y in zip(df.player_id, df.season)]]
        if len(df):
            extra.append(df.rename(columns={"recent_team": "team", "passing_interceptions": "interceptions",
                                            "sacks_suffered": "sacks"}))
    if not extra:
        return stats
    ex = pd.concat(extra, ignore_index=True)
    lost = [c for c in ("rushing_fumbles_lost", "sack_fumbles_lost", "receiving_fumbles_lost") if c in ex]
    ex["fumbles_lost"] = ex["fumbles_lost_total"] if "fumbles_lost_total" in ex else ex[lost].fillna(0).sum(axis=1)
    ex["turnovers"] = ex.interceptions.fillna(0) + ex.fumbles_lost.fillna(0)
    att = ex.attempts.replace(0, np.nan)
    clamp = lambda v: v.clip(0, 2.375)
    ex["passer_rating"] = ((clamp((ex.completions / att - 0.3) * 5) + clamp((ex.passing_yards / att - 3) * 0.25)
                            + clamp(ex.passing_tds / att * 20) + clamp(2.375 - ex.interceptions / att * 25)) / 6 * 100).round(1)
    print(f"added {len(ex)} non-QB-labeled season rows for {ex.player_id.nunique()} players")
    return pd.concat([stats, ex[[c for c in stats.columns if c in ex.columns]]], ignore_index=True)


def otc_factor(summary: pd.DataFrame, current: int) -> pd.Series:
    """OTC inflation factor per year: inflated / nominal (exact per year on OTC)."""
    s = summary[(summary.inflated_value > 0) & (summary.value > 0)]
    factor = (s.inflated_value / s.value).groupby(s.year_signed).median()
    factor[current] = 1.0
    return factor


def cap_history(factor: pd.Series, season: pd.DataFrame, current: int) -> pd.DataFrame:
    """The league cap by year with its change, and the most cash any QB was paid that year.

    The cap is LEAGUE_CAP scaled by OTC's inflation factors (this season's cap / that year's), which
    reproduces the published caps to within a few thousand dollars. 2010 had no cap, so 2011's
    change compares with 2009 (prev). Pay counts each QB once a year, all his teams together.
    """
    cap_year, cap_amount = LEAGUE_CAP
    now = cap_amount * float(factor.loc[cap_year])
    live = season[~season.is_projected & (season.year <= current) & (season.cash_paid > 0)]
    paid = live.groupby(["year", "player_url"]).cash_paid.sum()
    names = season.drop_duplicates("player_url").set_index("player_url").player
    out, last = [], None
    for y in sorted(int(v) for v in factor.index):
        cap = None if y in UNCAPPED else int(round(now / float(factor.loc[y]), -3))
        row = {"season": y, "cap": cap, "prev": None, "change": None, "change_pct": None,
               "inflation_factor": round(float(factor.loc[y]), 4), "note": CAP_NOTES.get(y),
               "top_pid": None, "top_player": None, "top_salary": None}
        if cap is not None and last is not None:
            row.update(prev=last[0], change=cap - last[1], change_pct=round(100 * (cap / last[1] - 1), 2))
        if y >= FIRST_STATS_SEASON and y in paid.index.get_level_values(0):
            pay = paid.loc[y]
            top = pay.idxmax()
            row.update(top_pid=top, top_player=names.get(top), top_salary=int(round(float(pay.max()))))
        if cap is not None:
            last = (y, cap)
        out.append(row)
    return pd.DataFrame(out, dtype=object)


def released_seasons(sh, dead, starts, stats, xwalk, factor, current):
    """Season rows for QBs released mid-season, whose pay OTC lists only as dead money.

    Returns the rows to add and the dead money rows they replace. A QB who already has a season
    row that year (with his next team) keeps it; his earlier team's charge is credited below.
    """
    fr = lambda t: OTC_FRANCHISE.get(t, t)
    started = starts.groupby(["player_id", "season", "franchise"]).size()
    st = stats[stats.games > 0].drop_duplicates(["player_id", "season"])
    played = {k: 0 for k in zip(st.player_id, st.season, st.team.map(ABBR))}
    played.update(started.to_dict())
    gsis = xwalk.dropna().drop_duplicates("player_url").set_index("player_url").gsis_id
    have = set(zip(sh.player_url, sh.year))
    d = dead[(dead.year <= current)].copy()
    d["key"] = [(gsis.get(u), y, fr(t)) for u, y, t in zip(d.player_url, d.year, d.team)]
    d = d[[k in played and (u, y) not in have for k, u, y in zip(d.key, d.player_url, d.year)]]
    d["n"] = d.key.map(played)
    g = d.groupby(["player_url", "player", "year", "team", "key", "n"], as_index=False)[["cap_charge", "cash_paid"]].sum()
    g = g[g.cash_paid > 0].sort_values("n", ascending=False).drop_duplicates(["player_url", "year"])
    used = d.index[d.key.isin(set(g.key))]
    cap_now = LEAGUE_CAP[1] * factor[LEAGUE_CAP[0]]
    g["cap_pct"] = (g.cap_charge * g.year.map(factor) / cap_now * 100).round(1)
    g = g.rename(columns={"cap_charge": "cap_number"}).drop(columns=["key", "n"])
    return g.assign(is_projected=False, is_void_year=False), used


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    season = pd.read_csv(DATA / "otc_profile_season_history_clean.csv")
    contracts = pd.read_csv(DATA / "otc_profile_contracts_clean.csv")
    dead = pd.read_csv(DATA / "otc_profile_dead_money.csv")
    players = pd.read_csv(DATA / "otc_profile_players_clean.csv")
    identities = player_index(DATA)
    xwalk = pd.DataFrame([(p["urls"]["QB"], p["gsis_id"]) for p in identities.values()],
                         columns=["player_url", "gsis_id"])
    summary = pd.read_csv(DATA / "qb_contracts.csv")
    stats = pd.read_csv(DATA / "qb_season_stats.csv")
    starts = pd.read_csv(DATA / "qb_game_starts.csv")
    pbp = pd.read_csv(DATA / "qb_season_pbp.csv")
    starts["franchise"] = starts.team.map(ABBR)
    assert starts.franchise.notna().all(), "unmapped team abbreviation"

    current = int(season.loc[~season.is_projected, "year"].max())

    factor = otc_factor(summary, current)

    # ---- contracts ----------------------------------------------------------------
    c = contracts.copy()
    c["contract_class"] = np.where(c.contract_type.isin(ROOKIE_TYPES), "rookie", "veteran")
    key = ["player_url", "year_signed", "yrs", "total"]
    sm = summary.rename(columns={"years": "yrs", "value": "total"})
    sm = sm.drop_duplicates(key)[key + ["apy_pct_of_cap"]]
    n = len(c)
    c = c.merge(sm, on=key, how="left")
    assert len(c) == n, "summary join fanned out"
    loose = summary.rename(columns={"value": "total"}).drop_duplicates(["player_url", "year_signed", "total"])
    fill = c[["player_url", "year_signed", "total"]].merge(
        loose[["player_url", "year_signed", "total", "apy_pct_of_cap"]], how="left",
        on=["player_url", "year_signed", "total"])["apy_pct_of_cap"]
    c["apy_pct_of_cap"] = c["apy_pct_of_cap"].fillna(pd.Series(fill.values, index=c.index))
    c["inflation_factor"] = c.year_signed.map(factor)
    for col in ("total", "apy", "guarantees"):
        c[f"inflated_{col}"] = c[col] * c.inflation_factor
    c = c.sort_values(["player_url", "year_signed", "total"])
    c["contract_id"] = c.groupby("player_url").cumcount()
    c["contract_id"] = c.player_url.str.extract(r"/(\d+)/?$")[0] + "-" + c.contract_id.astype(str)

    signed = c[c.contract_type != "Practice"][["player_url", "team", "year_signed", "contract_type",
                                                "contract_class", "contract_id"]]

    def governing(url, team, year):
        rows = signed[(signed.player_url == url) & (signed.year_signed <= year)]
        if rows.empty:
            return None
        same = rows[rows.team == team]
        pick = (same if len(same) else rows).sort_values(["year_signed", "contract_id"]).iloc[-1]
        return pick

    # ---- seasons --------------------------------------------------------------------
    sh = season[~season.is_projected & ~season.is_void_year].copy()
    extra_rows, used = released_seasons(sh, dead, starts, stats, xwalk, factor, current)
    sh = pd.concat([sh, extra_rows], ignore_index=True)
    dead = dead.drop(index=used)
    print("released mid-season, pay moved from dead money to the season:",
          ", ".join(f"{r.player} {r.year}" for r in extra_rows.sort_values("year").itertuples()))
    assert not sh.duplicated(["player_url", "year"]).any()
    gov = [governing(u, t, y) for u, t, y in zip(sh.player_url, sh.team, sh.year)]
    sh["contract_type"] = [g.contract_type if g is not None else None for g in gov]
    sh["contract_class"] = [g.contract_class if g is not None else "unknown" for g in gov]
    sh["contract_id"] = [g.contract_id if g is not None else None for g in gov]
    sh["inflation_factor"] = sh.year.map(factor)
    sh = sh.merge(xwalk, on="player_url", how="left")

    # qb_season_stats.csv keeps only rows nflverse labels QB. Some contracted QBs are labeled
    # TE/RB/WR in seasons they played there (Taysom Hill, Logan Thomas), so read those
    # players' rows from nflverse regardless of position.
    known = set(stats.player_id)
    extra_ids = set(sh.gsis_id.dropna()) - known
    extra_ids |= set(sh.gsis_id.dropna())  # also catch QBs' non-QB-labeled seasons
    st = add_other_position_rows(stats, extra_ids, sh.year.min(), current)
    st = st.rename(columns={"player_id": "gsis_id", "season": "year"})
    st["total_epa"] = st[["passing_epa", "rushing_epa"]].fillna(0).sum(axis=1)
    st["total_tds"] = st.passing_tds.fillna(0) + st.rushing_tds.fillna(0)
    keep = ["gsis_id", "year", "games", "completions", "attempts", "passing_yards", "passing_tds",
            "interceptions", "fumbles_lost", "turnovers", "sacks", "passing_epa", "rushing_epa", "total_epa", "passing_cpoe",
            "rushing_yards", "rushing_tds", "total_tds", "passer_rating", "team"]
    st = st[keep].rename(columns={"team": "stats_team"})
    n = len(sh)
    sh = sh.merge(st, on=["gsis_id", "year"], how="left")
    assert len(sh) == n, "stats join fanned out"
    sh["has_stats"] = sh.games.notna()
    in_window = sh.year >= FIRST_STATS_SEASON
    # wins/losses (as starter) and play-by-play stats, regular season and playoffs, by QB-year
    reg, post = starts[~starts.playoff], starts[starts.playoff]
    rec = lambda g, pre: g.assign(w=g.outcome.eq("W"), l=g.outcome.eq("L"), t=g.outcome.eq("T")).groupby(
        ["player_id", "season"]).agg(**{pre + "starts": ("game_id", "size"), pre + "wins": ("w", "sum"),
                                        pre + "losses": ("l", "sum"), pre + "ties": ("t", "sum")})
    wl = rec(reg, "").join(rec(post, "po_"), how="outer")
    sb = post[post.game_type == "SB"].assign(w=lambda g: g.outcome.eq("W")).groupby(["player_id", "season"]).agg(
        sb_starts=("game_id", "size"), sb_wins=("w", "sum"))
    wl = wl.join(sb, how="left")
    pb = pbp.groupby(["player_id", "season", "season_type"])[["wpa", "turnovers", "game_winning_drives",
                                                              "fourth_qtr_comebacks"]].sum().unstack("season_type")
    pb.columns = [("" if t == "REG" else "po_") + c for c, t in pb.columns]
    pb = pb.drop(columns=[c for c in ["turnovers"] if c in pb])  # regular-season turnovers come from the stats file
    extra = wl.join(pb, how="outer").reset_index().rename(columns={"player_id": "gsis_id", "season": "year"})
    n = len(sh)
    sh = sh.merge(extra, on=["gsis_id", "year"], how="left")
    assert len(sh) == n, "wins/pbp join fanned out"
    sh["franchise"] = sh.team.map(lambda t: OTC_FRANCHISE.get(t, t))

    # role on the team that season, from starts with that franchise
    tw = lambda g, pre: g.assign(w=g.outcome.eq("W"), l=g.outcome.eq("L"), t=g.outcome.eq("T")).groupby(
        ["player_id", "season", "franchise"]).agg(**{pre + "wins": ("w", "sum"), pre + "losses": ("l", "sum"), pre + "ties": ("t", "sum")})
    fs = reg.groupby(["player_id", "season", "franchise"]).size().rename("team_starts").to_frame()
    fs = fs.join(tw(reg, "team_")).join(tw(post, "team_po_"), how="left").fillna(0).astype(int).reset_index()
    fs["top"] = fs.team_starts == fs.groupby(["season", "franchise"]).team_starts.transform("max")
    fs = fs.rename(columns={"player_id": "gsis_id", "season": "year"})
    sh = sh.merge(fs, on=["gsis_id", "year", "franchise"], how="left")
    assert len(sh) == n, "team starts join fanned out"
    for col in ["team_starts", "team_wins", "team_losses", "team_ties", "team_po_wins", "team_po_losses", "team_po_ties"]:
        sh[col] = sh[col].fillna(0).astype(int)

    zero_cols = ["games", "completions", "attempts", "passing_yards", "passing_tds", "interceptions",
                 "fumbles_lost", "turnovers", "starts", "wins", "losses", "ties", "po_starts", "po_wins", "po_losses",
                 "po_ties", "sb_starts", "sb_wins", "wpa", "po_wpa", "po_turnovers", "game_winning_drives", "fourth_qtr_comebacks",
                 "sacks", "passing_epa", "rushing_epa", "total_epa", "rushing_yards", "rushing_tds", "total_tds"]
    for col in zero_cols:  # paid, 1999+, no stats row = zero production
        sh.loc[in_window & sh.gsis_id.notna() & ~sh.has_stats, col] = 0
    sh["stats_known"] = in_window & sh.gsis_id.notna()
    # how the QB arrived at this franchise, decided at the first season of each stint
    cinfo = c.set_index("contract_id")[["status", "team", "contract_type"]]
    order = {cid: i for i, cid in enumerate(c.contract_id)}
    by_player = c.groupby("player_url").contract_id.apply(list).to_dict()
    sh = sh.sort_values(["player_url", "year"]).reset_index(drop=True)
    prev_f = sh.groupby("player_url").franchise.shift()
    prev_y = sh.groupby("player_url").year.shift()
    new_stint = (sh.franchise != prev_f) | (sh.year - prev_y > 1)
    cyear = c.set_index("contract_id").year_signed
    def arrival_of(row):
        cid = row.contract_id
        if not isinstance(cid, str) or cid not in cinfo.index:
            return "unknown"
        # judge by the first contract with this franchise signed since the previous stint ended
        # (a later extension would hide that he came by trade)
        ids = by_player.get(row.player_url, [])
        fr = lambda x: OTC_FRANCHISE.get(cinfo.at[x, "team"], cinfo.at[x, "team"])
        upto = [i for i, x in enumerate(ids) if cyear[x] <= row.year]
        other = [i for i in upto if fr(ids[i]) != row.franchise]
        start = (max(other) + 1) if other else 0
        same = [ids[i] for i in upto if i >= start and fr(ids[i]) == row.franchise and cinfo.at[ids[i], "contract_type"] != "Practice"]
        if same:
            cid = same[0]
        ctype, cteam = cinfo.at[cid, "contract_type"], OTC_FRANCHISE.get(cinfo.at[cid, "team"], cinfo.at[cid, "team"])
        if ctype in ROOKIE_TYPES and cteam == row.franchise:
            return "homegrown"
        ids = by_player.get(row.player_url, [])
        i = ids.index(cid) if cid in ids else -1
        if i > 0 and cinfo.at[ids[i - 1], "status"] == "Traded":
            return "traded"
        return "signed"
    sh["arrival"] = None
    sh.loc[new_stint, "arrival"] = [arrival_of(r) for r in sh[new_stint].itertuples()]
    sh["arrival"] = sh.groupby((new_stint).cumsum()).arrival.transform("first")
    # starts made for another franchise the same season (traded or released mid-season)
    sh["other_team_starts"] = (sh.starts.fillna(0) - sh.team_starts).clip(lower=0).astype(int)

    sh["role"] = np.select(
        [~sh.stats_known, sh.top.fillna(False).astype(bool), sh.team_starts > 0, sh.games > 0],
        ["unknown", "starter", "spot", "backup"], "inactive")
    sh = sh[["player_url", "player", "gsis_id", "year", "team", "contract_class", "contract_type", "contract_id",
             "cap_number", "cap_pct", "cash_paid", "base_salary", "guaranteed_salary", "inflation_factor",
             "stats_known", "has_stats", "stats_team", "franchise", "role", "team_starts", "team_wins", "team_losses", "team_ties",
             "team_po_wins", "team_po_losses", "arrival", "other_team_starts"]
            + zero_cols + ["passing_cpoe", "passer_rating"]]

    # ---- dead money -----------------------------------------------------------------
    d = dead[dead.year <= current].copy()
    gov = [governing(u, t, y) for u, t, y in zip(d.player_url, d.team, d.year)]
    d["contract_class"] = [g.contract_class if g is not None else "unknown" for g in gov]
    d["contract_type"] = [g.contract_type if g is not None else None for g in gov]
    d["contract_id"] = [g.contract_id if g is not None else None for g in gov]
    d["inflation_factor"] = d.year.map(factor)
    d["franchise"] = d.team.map(lambda t: OTC_FRANCHISE.get(t, t))
    EXIT = {"Traded": "traded", "Terminated": "released", "June 1 Terminated": "released", "Claimed": "released",
            "Expired": "void", "Reserve": "retired"}
    st_ = d.contract_id.map(cinfo.status)
    same_team = d.contract_id.map(cinfo.team).map(lambda t: OTC_FRANCHISE.get(t, t) if isinstance(t, str) else t) == d.franchise
    d["exit"] = st_.map(EXIT).where(same_team, "other").fillna("other")

    # A dead charge with a team he also started for that same season is money paid while he
    # played there (traded or released mid-season; OTC files the season under his last team).
    # Credit the role he played for that team instead of counting it as dead cap.
    gsis_of = xwalk.dropna().drop_duplicates("player_url").set_index("player_url").gsis_id
    season_fr = sh.set_index(["player_url", "year"]).franchise
    season_fr = season_fr[~season_fr.index.duplicated()]
    fsi = fs.set_index(["gsis_id", "year", "franchise"])
    played = []
    for r in d.itertuples():
        key = (gsis_of.get(r.player_url), r.year, r.franchise)
        home = season_fr.get((r.player_url, r.year))
        if key in fsi.index and home != r.franchise:  # season row with another team, or none at all
            f = fsi.loc[key]
            played.append(("starter" if f.top else "spot", int(f.team_starts), int(f.team_wins), int(f.team_losses),
                           int(f.team_ties), arrival_of(r)))
        else:
            played.append((None, 0, 0, 0, 0, None))
    d[["played_role", "team_starts", "team_wins", "team_losses", "team_ties", "arrival"]] = pd.DataFrame(played, index=d.index)
    # a stint can carry several charges (salary, bonuses): keep its record on the first one only
    dup = d.played_role.notna() & d.duplicated(["player_url", "franchise", "year"])
    d.loc[dup, ["team_starts", "team_wins", "team_losses", "team_ties"]] = 0

    # ---- team seasons (team page): record and who started -----------------------------
    def team_rec(g, pre):
        g = g.assign(w=g.outcome.eq("W"), l=g.outcome.eq("L"), t=g.outcome.eq("T"))
        return g.groupby(["franchise", "season"]).agg(**{pre + "games": ("game_id", "size"), pre + "wins": ("w", "sum"),
                                                        pre + "losses": ("l", "sum"), pre + "ties": ("t", "sum")})
    ts = team_rec(reg, "").join(team_rec(post, "po_"), how="left").fillna(0).astype(int)
    ts["starters"] = reg.groupby(["franchise", "season"]).player_id.nunique()
    ts = ts.reset_index().rename(columns={"season": "year"})
    ts = ts[ts.year <= current]

    # ---- current season, game by game (fetch_weekly.py) ---------------------------------
    NOW_NAME = dict(ABBR, WAS="Commanders")  # today's names, as Over The Cap shows them
    url_of = xwalk.dropna().drop_duplicates("gsis_id").set_index("gsis_id").player_url
    gl = pd.read_csv(DATA / "qb_week_games.csv") if (DATA / "qb_week_games.csv").exists() else pd.DataFrame()
    if len(gl):
        gl["player_url"] = gl.player_id.map(url_of)
        gl = gl[gl.player_url.notna()].copy()
        # result and home/away come from the game, for every row
        side = starts.drop_duplicates(["game_id", "team"])[["game_id", "team", "outcome", "points_for", "points_against", "home"]]
        gl = gl.merge(side, on=["game_id", "team"], how="left")
        # started: nflverse's starter, or the team's busiest passer that game (the two sources disagree now and then)
        nfl_start = set(zip(starts.game_id, starts.player_id))
        busiest = gl.attempts.fillna(0) == gl.groupby(["game_id", "team"]).attempts.transform("max")
        gl["started"] = [(g, p) in nfl_start for g, p in zip(gl.game_id, gl.player_id)] | (busiest & (gl.attempts.fillna(0) >= 10))
        gl["franchise"] = gl.team.map(NOW_NAME)
        gl["opponent_name"] = gl.opponent.map(NOW_NAME)
        gl["order"] = gl.season_type.map({"REG": 0, "POST": 1}).fillna(0) * 100 + gl.week
        gl = gl.sort_values(["player_url", "order"])
        # team changes during the season, and whether each was a trade
        trades = pd.read_csv(DATA / "trades.csv") if (DATA / "trades.csv").exists() else pd.DataFrame(columns=["season", "gave", "received", "pfr_id"])
        pfr_of = {p["gsis_id"]: p["pfr_id"] for p in identities.values() if p["pfr_id"]}
        tset = set(zip(trades.pfr_id, trades.season, trades.gave.map(NOW_NAME), trades.received.map(NOW_NAME)))
        now_of = lambda t: "Commanders" if OTC_FRANCHISE.get(t, t) == "Washington" else OTC_FRANCHISE.get(t, t)
        ctr = c.assign(fr=c.team.map(now_of))
        def otc_traded(url, fr, season):
            k = ctr[(ctr.player_url == url) & (ctr.fr == fr) & (ctr.year_signed <= season)]
            return len(k) > 0 and k.sort_values("year_signed").status.iloc[-1] == "Traded"
        prev = gl.groupby("player_url").franchise.shift()
        gl["moved_from"] = prev.where(prev.notna() & (prev != gl.franchise))
        def how(r):
            if not isinstance(r.moved_from, str):
                return None
            if (pfr_of.get(r.player_id), r.season, r.moved_from, r.franchise) in tset or otc_traded(r.player_url, r.moved_from, r.season):
                return "traded"
            return "signed"
        gl["moved"] = [how(r) for r in gl.itertuples()]
        gl = gl[["player_url", "season", "season_type", "week", "franchise", "opponent_name", "home", "started", "outcome",
                 "points_for", "points_against", "completions", "attempts", "passing_yards", "passing_tds", "interceptions",
                 "sacks", "carries", "rushing_yards", "rushing_tds", "epa", "moved_from", "moved"]].rename(
                 columns={"franchise": "team", "opponent_name": "opponent"})

    # ---- players --------------------------------------------------------------------
    pl = players.merge(xwalk, on="player_url", how="left")
    pl["has_season_history"] = pl.player_url.isin(sh.player_url)
    pl["has_stats"] = pl.gsis_id.isin(stats.player_id)
    # team now: on a roster in the latest week of the current season (fetch_weekly.py)
    if (DATA / "qb_current_team.csv").exists():
        ct = pd.read_csv(DATA / "qb_current_team.csv").drop_duplicates("gsis_id").set_index("gsis_id")
        pl["current_team"] = pl.gsis_id.map(ct.team).map(NOW_NAME)
        pl["current_week"] = pl.gsis_id.map(ct.week)
    else:
        pl["current_team"], pl["current_week"] = None, None
    pl = pl[["player_url", "player", "gsis_id", "entry", "entry_year", "entry_type", "entry_round", "entry_pick",
             "entry_team", "college", "career_earnings", "career_apy", "total_guarantees", "current_contract",
             "has_season_history", "has_stats", "current_team", "current_week"]]

    # ---- checks ---------------------------------------------------------------------
    built = (sh[sh.year < current].groupby("player_url").cash_paid.sum()
             .add(d[d.year < current].groupby("player_url").cash_paid.sum(), fill_value=0))
    cmp = pd.DataFrame({"built": built, "career": players.set_index("player_url").career_earnings}).dropna()
    ok = (cmp.built - cmp.career).abs() <= 1000
    print(f"cash reconciles with OTC career earnings for {ok.sum()}/{len(cmp)} QBs (seasons before {current})")
    print("worst misses:\n", (cmp.built - cmp.career)[~ok].abs().sort_values(ascending=False).head(8))
    for name in ["Joe Burrow", "Patrick Mahomes", "Brock Purdy", "Brett Favre", "Kurt Warner"]:
        r = sh[sh.player == name][["year", "team", "contract_class", "contract_type", "cash_paid"]]
        print(name, r.values.tolist()[:12])

    caps = pd.DataFrame({"year": factor.index.astype(int), "inflation_factor": factor.values})
    notes_common = [f"Current season: {current} (in progress)."]
    write("seasons", sh, notes_common + ["One row per QB season from OTC season history, joined to nflverse stats."])
    write("dead_money", d, notes_common + ["Dead money by team and year from OTC player profiles."])
    write("contracts", c[["contract_id", "player_url", "player", "team", "contract_type", "contract_class", "status",
                          "year_signed", "yrs", "total", "apy", "guarantees", "amount_earned", "pct_earned",
                          "effective_apy", "apy_pct_of_cap", "inflation_factor", "inflated_total", "inflated_apy",
                          "inflated_guarantees"]], notes_common)
    write("players", pl, notes_common)
    write("team_seasons", ts, notes_common + ["Team record by season from nflverse games (completed games only)."])
    write("game_log", gl, notes_common + ["Current-season games from nflverse weekly player stats; started/result from nflverse games. "
                                          "moved = how he joined this team mid-season (trade per nflverse trades.csv or OTC 'Traded' status, otherwise signed)."])
    print("roles:", sh[sh.year >= FIRST_STATS_SEASON].role.value_counts().to_dict())
    print("arrival:", sh[sh.year >= FIRST_STATS_SEASON].arrival.value_counts().to_dict())
    print("dead exit $M:", (d.groupby("exit").cap_charge.sum() / 1e6).round(0).to_dict())
    for name in ["Russell Wilson", "Baker Mayfield", "Deshaun Watson", "Kirk Cousins"]:
        print(name, sh[sh.player == name][["year", "franchise", "arrival", "role"]].values.tolist()[-8:])
    write("cap_factors", caps, ["OTC inflation factor: current-season cap divided by that year's cap."])
    write("cap_history", cap_history(factor, season, current),
          [f"Cap = the {LEAGUE_CAP[0]} league cap scaled by OTC's inflation factors; no cap in 2010. "
           "Notes from CAP_NOTES in this script."])

    # what the data covers: the last week whose games have all been played, plus any games after it
    sched = pd.read_csv(DATA / "nflverse_cache" / "games.csv", usecols=["season", "week", "game_type", "gameday", "result"])
    sched = sched[sched.season == sched.loc[sched.result.notna(), "season"].max()]
    wk = sched.groupby("week").agg(n=("result", "size"), done=("result", "count"), post=("game_type", lambda g: (g != "REG").any()))
    full = wk[(wk.done == wk.n) & (wk.done > 0)]
    through_week = int(full.index.max()) if len(full) else 0
    later = sched[(sched.week > through_week) & sched.result.notna()]
    through = {"through_season": int(sched.season.iloc[0]), "through_week": through_week,
               "through_type": "playoffs" if through_week and bool(wk.at[through_week, "post"]) else "regular",
               "through_extra_games": int(len(later)), "through_date": str(sched.loc[sched.result.notna(), "gameday"].max())}

    # site settings the page reads instead of hardcoding years and the cap
    # a season is complete once its Super Bowl is in the games data
    season_done = bool(((starts.season == current) & (starts.game_type == "SB")).any())
    cap_year, cap_amount = LEAGUE_CAP
    meta = pd.DataFrame([{
        "current_season": current,
        "last_complete_season": current if season_done else current - 1,
        "first_season": int(sh.year.min()),
        "first_stats_season": FIRST_STATS_SEASON,
        "cap_current": round(cap_amount * float(factor.loc[cap_year])),
        # what the data covers: the latest completed game, and when this build ran
        **through,
        "refreshed": date.today().isoformat(),
    }])
    write("meta", meta, [f"Current cap = the {cap_year} league cap (${cap_amount / 1e6:.1f}M) times OTC's {cap_year} "
                         "inflation factor, i.e. the current-season cap OTC's inflated dollars are expressed in."])


if __name__ == "__main__":
    main()
