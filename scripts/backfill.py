"""Backfill MLB historical closing snapshots from Action Network.

Iterates over a date range, fetching each day's closing payload from:
  https://api.actionnetwork.com/web/v2/scoreboard/publicbetting/mlb?date=YYYYMMDD

Parsing is shared with the live pipeline via fetch_an.parse_game — odds from
book 30 (DraftKings), bet_info from book 15 (consensus). Game-level dedup on
(game_date, home_team, away_team) makes interrupts safe.

Usage:
    python scripts/backfill.py --start 2024-04-01 --end 2024-04-07 --dry-run
    python scripts/backfill.py --start 2024-04-01 --end yesterday
"""

import argparse
import csv
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_an import parse_game, AN_URL, DRAFTKINGS_BOOK_ID, BET_INFO_BOOK_ID
from run_daily import (
    ODDS_CSV, BET_PCTS_CSV, RESULTS_CSV,
    ODDS_COLS, BET_PCTS_COLS, RESULTS_COLS,
    append_rows,
)


def daterange(start: date, end: date):
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)


def collected_game_keys(path: Path) -> set:
    """Return set of (game_date, home_team, away_team) tuples already in CSV."""
    if not path.exists():
        return set()
    seen = set()
    with open(path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row.get("game_date"), row.get("home_team"), row.get("away_team"))
            if all(key):
                seen.add(key)
    return seen


def fetch_date(yyyymmdd: str) -> dict:
    resp = requests.get(AN_URL, params={"date": yyyymmdd}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def parse_date_arg(s: str) -> date:
    if s == "yesterday":
        return date.today() - timedelta(days=1)
    if s == "today":
        return date.today()
    return date.fromisoformat(s)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True,
                        help="YYYY-MM-DD, 'today', or 'yesterday'")
    parser.add_argument("--end", required=True,
                        help="YYYY-MM-DD, 'today', or 'yesterday'")
    parser.add_argument("--odds-book", type=int, default=DRAFTKINGS_BOOK_ID,
                        help=f"Book ID for closing odds (default {DRAFTKINGS_BOOK_ID})")
    parser.add_argument("--bet-book", type=int, default=BET_INFO_BOOK_ID,
                        help=f"Book ID for bet_info (default {BET_INFO_BOOK_ID})")
    parser.add_argument("--sleep", type=float, default=1.0,
                        help="Seconds between API calls (default 1.0)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Fetch and parse but don't write to CSVs")
    args = parser.parse_args()

    start = parse_date_arg(args.start)
    end = parse_date_arg(args.end)
    if start > end:
        raise SystemExit("--start must be <= --end")

    existing_games = set() if args.dry_run else collected_game_keys(RESULTS_CSV)

    print(f"Backfill: {start} → {end}  ({(end - start).days + 1} dates)")
    print(f"Odds book_id: {args.odds_book}    Bet-info book_id: {args.bet_book}")
    print(f"Existing games in results_log.csv: {len(existing_games)}")
    print(f"Dry-run: {args.dry_run}\n")

    totals = {
        "dates": 0, "games_seen": 0, "games_new": 0,
        "odds_rows": 0, "bet_rows": 0, "result_rows": 0,
        "bet_pcts_populated": 0, "scores_populated": 0,
        "errors": 0,
    }

    for d in daterange(start, end):
        yyyymmdd = d.strftime("%Y%m%d")
        try:
            payload = fetch_date(yyyymmdd)
        except Exception as e:
            print(f"  {d}: FETCH ERROR — {e}")
            totals["errors"] += 1
            time.sleep(args.sleep)
            continue

        games = payload.get("games") or []
        totals["games_seen"] += len(games)

        odds_rows_all, bet_rows_all, result_rows_all = [], [], []
        for game in games:
            try:
                o, b, r = parse_game(game, args.odds_book, args.bet_book)
            except Exception as e:
                print(f"  {d}: PARSE ERROR — {e}")
                totals["errors"] += 1
                continue

            key = (r["game_date"], r["home_team"], r["away_team"])
            if not all(key) or key in existing_games:
                continue
            existing_games.add(key)
            totals["games_new"] += 1

            odds_rows_all.extend(o)
            bet_rows_all.extend(b)
            result_rows_all.append(r)

            if any(br.get("bet_pct") is not None for br in b):
                totals["bet_pcts_populated"] += 1
            if r.get("home_score") is not None and r.get("away_score") is not None:
                totals["scores_populated"] += 1

        if not args.dry_run:
            append_rows(ODDS_CSV, odds_rows_all, ODDS_COLS)
            append_rows(BET_PCTS_CSV, bet_rows_all, BET_PCTS_COLS)
            append_rows(RESULTS_CSV, result_rows_all, RESULTS_COLS)

        totals["dates"] += 1
        totals["odds_rows"] += len(odds_rows_all)
        totals["bet_rows"] += len(bet_rows_all)
        totals["result_rows"] += len(result_rows_all)

        print(f"  {d}: {len(games)} games seen, {len(result_rows_all)} new "
              f"(+{len(odds_rows_all)} odds, +{len(bet_rows_all)} bet_pct)"
              + ("  (dry-run)" if args.dry_run else ""))

        time.sleep(args.sleep)

    print("\n" + "=" * 60)
    print("BACKFILL SUMMARY")
    print("=" * 60)
    for k, v in totals.items():
        print(f"  {k:24s} {v}")

    if totals["games_new"] > 0:
        bet_pct_rate = totals["bet_pcts_populated"] / totals["games_new"]
        score_rate = totals["scores_populated"] / totals["games_new"]
        print(f"\n  bet_pct coverage:  {bet_pct_rate:6.1%}")
        print(f"  score coverage:    {score_rate:6.1%}")
        if bet_pct_rate < 0.5:
            print("\n  ⚠️  Low bet_pct coverage — confirm --bet-book is the "
                  "consensus feed (book 15 for current seasons).")
        if score_rate < 0.9:
            print("\n  ⚠️  Low score coverage — games may be unplayed/postponed, "
                  "or the boxscore.stats structure has changed.")


if __name__ == "__main__":
    main()
