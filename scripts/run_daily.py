"""Daily orchestrator for MLB pipeline (Action Network only).

Modes:
  snapshot — current scoreboard (today's games, live odds + bet %s).
             Appends to odds_log.csv and bet_pcts_log.csv with the current
             UTC timestamp as snapshot_dt.

  closing  — closing snapshot for a target date plus a lookback window.
             For each game in the fetched dates:
               • never seen → append result + odds + bet rows
               • seen with non-final status → update result row in place
               • seen with final status → skip
             This catches games that finish after the routine runs (extra
             innings, suspensions) and games rescheduled within the window.
             Default lookback is 3 days.

A single daily Routine running in `closing` mode covers the analysis goal.
`snapshot` mode is optional and only needed for line/bet movement tracking.
"""

import argparse
import csv
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_an import fetch_and_parse

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"

ODDS_CSV = DATA_DIR / "odds_log.csv"
BET_PCTS_CSV = DATA_DIR / "bet_pcts_log.csv"
RESULTS_CSV = DATA_DIR / "results_log.csv"

ODDS_COLS = [
    "snapshot_dt", "game_date", "home_team", "away_team",
    "market", "outcome", "price", "point", "commence_time",
]
BET_PCTS_COLS = [
    "snapshot_dt", "game_date", "home_team", "away_team",
    "market", "outcome", "bet_pct", "money_pct",
]
RESULTS_COLS = [
    "game_date", "home_team", "away_team",
    "home_score", "away_score", "status", "game_pk",
]

FINAL_STATUSES = {"complete", "closed", "final"}


def _is_final(status) -> bool:
    return (status or "").strip().lower() in FINAL_STATUSES


def append_rows(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        if is_new:
            writer.writeheader()
        for row in rows:
            writer.writerow({c: row.get(c) for c in columns})


def read_results_dict(path: Path) -> dict:
    """Map int(game_pk) → row dict from results_log.csv."""
    if not path.exists():
        return {}
    out = {}
    with open(path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                pk = int(row["game_pk"])
                out[pk] = row
            except (KeyError, ValueError, TypeError):
                continue
    return out


def rewrite_results_log(path: Path, updates: dict, columns: list[str]) -> None:
    """Full rewrite of results_log.csv, replacing rows keyed by int(game_pk).

    updates: {game_pk: new_row_dict}. Other rows are kept as-is.
    """
    if not path.exists() or not updates:
        return
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                pk = int(row["game_pk"])
                if pk in updates:
                    row = updates[pk]
            except (KeyError, ValueError, TypeError):
                pass
            rows.append({c: row.get(c) for c in columns})

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def run_snapshot() -> None:
    """Intraday — current state of today's games."""
    odds_rows, bet_rows, _ = fetch_and_parse(date_str=None)
    append_rows(ODDS_CSV, odds_rows, ODDS_COLS)
    append_rows(BET_PCTS_CSV, bet_rows, BET_PCTS_COLS)
    print(f"SNAPSHOT (current): {len(odds_rows)} odds rows, "
          f"{len(bet_rows)} bet_pct rows")


def run_closing(target_date: str, lookback_days: int = 3) -> None:
    """Closing — final pre-game state + results, with update-in-place.

    Fetches `target_date` and `lookback_days` preceding it. For each game:
      • Not in results_log    → append result + odds + bet rows
      • In with non-final status → overwrite result row only
      • In with final status   → skip
    """
    target = date.fromisoformat(target_date)
    dates_to_fetch = sorted(
        [target - timedelta(days=i) for i in range(lookback_days + 1)]
    )

    existing = read_results_dict(RESULTS_CSV)

    new_results = []
    updated_results: dict = {}
    new_odds = []
    new_bets = []
    fetched_pks: set = set()

    for d in dates_to_fetch:
        date_str = d.isoformat()
        try:
            odds_rows, bet_rows, result_rows = fetch_and_parse(date_str=date_str)
        except Exception as e:
            print(f"  {date_str}: FETCH ERROR — {e}")
            continue

        # Index by (date, home, away) so we can pull odds/bet rows per game
        odds_by_key: dict = {}
        bet_by_key: dict = {}
        for r in odds_rows:
            odds_by_key.setdefault(
                (r["game_date"], r["home_team"], r["away_team"]), []
            ).append(r)
        for r in bet_rows:
            bet_by_key.setdefault(
                (r["game_date"], r["home_team"], r["away_team"]), []
            ).append(r)

        for r in result_rows:
            try:
                pk = int(r["game_pk"])
            except (TypeError, ValueError):
                continue
            if pk in fetched_pks:
                continue
            fetched_pks.add(pk)

            key = (r["game_date"], r["home_team"], r["away_team"])
            existing_row = existing.get(pk)

            if existing_row is None:
                new_results.append(r)
                new_odds.extend(odds_by_key.get(key, []))
                new_bets.extend(bet_by_key.get(key, []))
            elif not _is_final(existing_row.get("status")):
                updated_results[pk] = r

    if new_odds:
        append_rows(ODDS_CSV, new_odds, ODDS_COLS)
    if new_bets:
        append_rows(BET_PCTS_CSV, new_bets, BET_PCTS_COLS)
    if new_results:
        append_rows(RESULTS_CSV, new_results, RESULTS_COLS)
    if updated_results:
        rewrite_results_log(RESULTS_CSV, updated_results, RESULTS_COLS)

    n_new_pending = sum(1 for r in new_results if not _is_final(r.get("status")))
    n_upd_pending = sum(1 for r in updated_results.values() if not _is_final(r.get("status")))

    print(f"CLOSING (target={target_date}, lookback={lookback_days}d, "
          f"dates={len(dates_to_fetch)}): "
          f"{len(new_results)} new games, "
          f"{len(updated_results)} results updated, "
          f"{n_new_pending + n_upd_pending} still non-final, "
          f"{len(new_odds)} odds rows, {len(new_bets)} bet_pct rows")

    for r in (*new_results, *updated_results.values()):
        if not _is_final(r.get("status")):
            print(f"  non-final: {r['away_team']} @ {r['home_team']} "
                  f"({r['game_date']}) — status={r['status']!r}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=["snapshot", "closing"])
    parser.add_argument("--date", help="YYYY-MM-DD (required for closing mode)")
    parser.add_argument("--lookback-days", type=int, default=3,
                        help="Closing mode: days before --date to re-scan for "
                             "late-finishing or rescheduled games (default 3)")
    args = parser.parse_args()

    if args.mode == "snapshot":
        run_snapshot()
    else:
        if not args.date:
            raise SystemExit("--date required for closing mode")
        run_closing(args.date, lookback_days=args.lookback_days)


if __name__ == "__main__":
    main()
