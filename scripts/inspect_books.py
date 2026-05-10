"""Identify which Action Network book_id corresponds to DraftKings,
and verify what `bet_info` looks like across books.

Picks an upcoming (not-yet-started) MLB game from the current scoreboard so
you can compare moneyline prices against the live DraftKings app/website.
Falls back to the first game on the slate if no scheduled game is found.

Also dumps each book's tickets % / money % per side. If the values are
identical across books, they all carry the same consensus feed; if they
differ, each book reports its own operator-specific public bets.

Usage: python scripts/inspect_books.py
"""

import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_an import _resolve_teams, AN_URL

SCHEDULED_STATUSES = {"scheduled", "pre-game", "pregame", "warmup", "delayed"}


def main():
    resp = requests.get(AN_URL, timeout=30)
    resp.raise_for_status()
    games = resp.json().get("games", [])

    if not games:
        print("No games returned. Try again when MLB games are scheduled.")
        return

    target = None
    for g in games:
        if (g.get("status") or "").lower() in SCHEDULED_STATUSES:
            target = g
            break
    if target is None:
        print("⚠️  No scheduled game found in current slate. Showing the first")
        print("    game on the response (may already be in progress or over).\n")
        target = games[0]

    home, away = _resolve_teams(target)
    print(f"\nGame:    {away} @ {home}")
    print(f"Start:   {target.get('start_time')}")
    print(f"Status:  {target.get('status')!r}")

    markets = target.get("markets", {})
    print(f"\nAvailable book_ids: {sorted(markets.keys(), key=int)}\n")

    header = f"{'book':>5s}  {'moneyline (away / home)':<25s}  {'tickets % away / home':<22s}  {'money % away / home'}"
    print(header)
    print("-" * len(header))

    for book_id in sorted(markets.keys(), key=int):
        periods = markets[book_id]
        ml = (periods.get("event") or {}).get("moneyline") or []
        if not ml:
            continue

        prices = {}
        tickets = {}
        money = {}
        for outcome in ml:
            side = outcome.get("side") or "?"
            prices[side] = outcome.get("odds")
            bi = outcome.get("bet_info") or {}
            t = (bi.get("tickets") or {}).get("percent")
            m = (bi.get("money") or {}).get("percent")
            tickets[side] = t
            money[side] = m

        ml_str = f"{prices.get('away', '?')} / {prices.get('home', '?')}"
        tk_str = f"{tickets.get('away', '—')} / {tickets.get('home', '—')}"
        mn_str = f"{money.get('away', '—')} / {money.get('home', '—')}"
        print(f"{book_id:>5s}  {ml_str:<25s}  {tk_str:<22s}  {mn_str}")

    print("\nVerify DraftKings book_id:")
    print("  Open DraftKings (app or website) → find this same matchup →")
    print("  the book_id whose moneyline matches DK's price is DraftKings.")
    print("  Update DRAFTKINGS_BOOK_ID in scripts/fetch_an.py if it isn't 30.")

    print("\nInterpret bet_info:")
    print("  • Identical %s across books → all carry the same consensus feed")
    print("    (book 15 is fine; current pipeline is correct)")
    print("  • Different %s across books → each is per-operator public action")
    print("    (consider whether you want DraftKings-specific bet %s instead)")


if __name__ == "__main__":
    main()
