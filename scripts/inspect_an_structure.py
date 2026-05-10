"""Dump the actual key structure of the Action Network response.

Three sections:
 1. Top-level keys, sample game keys, and first outcome of the first market
    on the first book — confirms the high-level path shape.
 2. The `teams` and `boxscore` structures — needed for parsing team names and
    final scores.
 3. First outcome under EACH of moneyline/spread/total for the same book —
    needed because bet_info population may vary by market type.

Defaults to a recent past date (well after Action Network started tracking
bet %) so coverage isn't masked by pre-game zeros. Override with --date.

Usage:
    python scripts/inspect_an_structure.py
    python scripts/inspect_an_structure.py --date 20250601 --book 30
"""

import argparse
import json
import requests

AN_URL = "https://api.actionnetwork.com/web/v2/scoreboard/publicbetting/mlb"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default="20250601",
                        help="YYYYMMDD (default 2025-06-01)")
    parser.add_argument("--book", default="30",
                        help="book_id to dump per-market outcomes for (default 30)")
    args = parser.parse_args()

    resp = requests.get(AN_URL, params={"date": args.date}, timeout=30)
    resp.raise_for_status()
    payload = resp.json()

    print("=" * 70)
    print("TOP-LEVEL KEYS:", list(payload.keys()))
    games = payload.get("games") or []
    if not games:
        print("No games returned. Try again when MLB games are scheduled.")
        return
    print(f"games count: {len(games)}\n")

    game = games[0]
    home = game.get("home_team", {}).get("full_name", "?")
    away = game.get("away_team", {}).get("full_name", "?")
    print(f"GAME 0: {away} @ {home}")
    print(f"start_time: {game.get('start_time')}\n")
    print("GAME-LEVEL KEYS:", list(game.keys()))
    print()

    markets = game.get("markets") or {}
    book_ids = list(markets.keys())
    print("BOOK IDS (markets keys):", book_ids)
    if not book_ids:
        print("No markets found on first game.")
        return

    first_book_key = book_ids[0]
    first_book = markets[first_book_key]
    print(f"\nUnder book_id={first_book_key!r}, PERIOD KEYS:", list(first_book.keys()))

    period_keys = list(first_book.keys())
    if not period_keys:
        print("No periods under first book.")
        return

    first_period_key = period_keys[0]
    first_period = first_book[first_period_key]
    print(f"\nUnder period={first_period_key!r}, MARKET KEYS:", list(first_period.keys()))

    market_keys = list(first_period.keys())
    if not market_keys:
        print("No markets under first period.")
        return

    first_market_key = market_keys[0]
    first_market = first_period[first_market_key]
    print(f"\nUnder market={first_market_key!r}, OUTCOME COUNT:", len(first_market))
    if not first_market:
        return

    print("\nFIRST OUTCOME (raw JSON):")
    print(json.dumps(first_market[0], indent=2, default=str))

    # === Section 2: teams + boxscore =================================
    print("\n" + "=" * 70)
    print(f"TEAMS (game[\"teams\"]) — needed for home/away team names")
    print("=" * 70)
    teams = game.get("teams")
    print(json.dumps(teams, indent=2, default=str)[:2500])
    print(f"\nhome_team_id={game.get('home_team_id')!r}  "
          f"away_team_id={game.get('away_team_id')!r}")

    print("\n" + "=" * 70)
    print("BOXSCORE (game[\"boxscore\"]) — needed for final scores")
    print("=" * 70)
    box = game.get("boxscore")
    print(json.dumps(box, indent=2, default=str)[:3000])

    # === Section 3: per-market outcomes for chosen book ===============
    print("\n" + "=" * 70)
    print(f"FIRST OUTCOME under EACH market (book_id={args.book!r})")
    print("Confirms whether moneyline/spread/total carry bet_info")
    print("=" * 70)
    chosen_book = markets.get(args.book, {}).get("event", {})
    if not chosen_book:
        print(f"  book_id={args.book!r} not present in this game's markets.")
        print(f"  Available book_ids: {book_ids}")
    else:
        for mk in ["moneyline", "spread", "total"]:
            outcomes = chosen_book.get(mk) or []
            print(f"\n--- {mk} ({len(outcomes)} outcomes) ---")
            if outcomes:
                print(json.dumps(outcomes[0], indent=2, default=str))
            else:
                print("(no outcomes)")


if __name__ == "__main__":
    main()
