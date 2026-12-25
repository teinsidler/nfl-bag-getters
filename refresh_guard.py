"""Offline dashboard checks and rollback for the two serial refresh commands."""
import json
import shutil
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


def rows(directory, name):
    payload = json.loads((directory / f"{name}.json").read_text())
    records = payload["rows"]
    if not records:
        raise ValueError(f"Empty {name}")
    if "columns" in payload:
        columns = payload["columns"]
        if any(len(row) != len(columns) for row in records):
            raise ValueError(f"Malformed {name}")
        return [dict(zip(columns, row)) for row in records]
    return records


def validate(directory, nba):
    pid, year = ("pid", "season") if nba else ("player_url", "year")
    players = rows(directory, "players")
    ids = {p[pid] for p in players}
    if len(players) != len(ids) or not all(ids):
        raise ValueError("Duplicate or missing player ID")
    meta = rows(directory, "meta")[0]
    seasons = rows(directory, "seasons")
    keys = {(s[pid], s[year], s.get("code") if nba else None) for s in seasons}
    if len(keys) != len(seasons) or any(k[0] not in ids for k in keys):
        raise ValueError("Duplicate or unlinked season")
    missing = set(range(meta["first_stats_season"], meta["last_complete_season"] + 1)) - {k[1] for k in keys}
    if missing:
        raise ValueError(f"Missing seasons: {sorted(missing)}")
    if nba:
        logs = rows(directory, "game_log")
        if any(g[pid] not in ids or g["season_type"] not in ("REG", "POST", "PLAYIN") for g in logs):
            raise ValueError("Invalid NBA game identity or season type")
        if max(g["date"] for g in logs if not g["did_not_play"]) != meta["through_date"]:
            raise ValueError("NBA game log and metadata disagree")
    return keys


@contextmanager
def protect(data, nba=False):
    """Preserve source tables and dashboard outputs. Keep download caches for retry."""
    source = data / "nba" if nba else data
    dashboard = data / "dashboard" / ("nba" if nba else "")

    def files():
        return {*source.glob("*.csv"), *source.glob("*.txt"), *dashboard.glob("*.json")}

    with TemporaryDirectory() as tmp:
        original = files()
        backup = Path(tmp)
        for path in original:
            shutil.copy2(path, backup / path.name)
        try:
            yield
            keys = validate(dashboard, nba)
            if (backup / "seasons.json").exists():
                old = validate(backup, nba)
                last = rows(backup, "meta")[0]["last_complete_season"]
                lost = {key for key in old - keys if key[1] <= last}
                if lost:
                    raise ValueError(f"Lost {len(lost)} historical rows. Review corrections before replacing data.")
        except BaseException:
            for path in files() - original:
                path.unlink()
            for path in original:
                shutil.copy2(backup / path.name, path)
            raise
