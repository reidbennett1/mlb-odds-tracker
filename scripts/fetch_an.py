"""Action Network client — closing odds, bet percentages, and game results
from a single endpoint.

Two book IDs are used per game:
  - book 30 (DraftKings): odds, prices, lines
  - book 15 (consensus):  bet_info (tickets %, money %)

bet_info is populated only on the consensus feed (book 15), not on individual
sportsbook entries, so the two-book split is mandatory.

Functions:
  parse_game(game, ...)        → (odds_rows, bet_rows, result_row) for one game
  fetch_and_parse(date_str=...) → flat lists across all games for a date
"""

import requests
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

AN_URL = "https://api.actionnetwork.com/web/v2/scoreboard/publicbetting/mlb"
ET = ZoneInfo("America/New_York")

DRAFTKINGS_BOOK_ID = 68   # verified 2026-05-10 against DK app for PIT @ SFG
BET_INFO_BOOK_ID  = 15   # consensus feed; bet_info is identical across books 15/49/68/69/71/75
MARKET_KEYS = ["moneyline", "spread", "total"]


def _utc_iso_to_et_date(iso_str: str) -> str:
    if not iso_str:
        return ""
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    return dt.astimezone(ET).date().isoformat()


def _resolve_teams(game: dict):
    teams = {t["id"]: t for t in (game.get("teams") or [])}
    home = teams.get(game.get("home_team_id"), {}).get("full_name", "")
    away = teams.get(game.get("away_team_id"), {}).get("full_name", "")
    return home, away


def parse_game(game: dict,
               odds_book_id: int = DRAFTKINGS_BOOK_ID,
               bet_book_id: int = BET_INFO_BOOK_ID,
               snapshot_dt: str = None):
    """Parse a single game into (odds_rows, bet_rows, result_row).

    snapshot_dt: timestamp recorded on each odds/bet row. Defaults to the
                 game's start_time (closing snapshot semantics). For an
                 intraday capture, pass datetime.now(timezone.utc).isoformat().
    """
    home, away = _resolve_teams(game)
    start_time = game.get("start_time") or ""
    game_date = _utc_iso_to_et_date(start_time)
    game_pk = game.get("id")
    snap = snapshot_dt or start_time

    stats = (game.get("boxscore") or {}).get("stats") or {}
    home_score = (stats.get("home") or {}).get("runs")
    away_score = (stats.get("away") or {}).get("runs")
    status = game.get("status") or game.get("real_status") or ""

    odds_rows = []
    odds_book = game.get("markets", {}).get(str(odds_book_id), {}).get("event", {}) or {}
    for market_key in MARKET_KEYS:
        for outcome in (odds_book.get(market_key) or []):
            raw_value = outcome.get("value")
            point = None if market_key == "moneyline" else raw_value
            odds_rows.append({
                "snapshot_dt":   snap,
                "game_date":     game_date,
                "home_team":     home,
                "away_team":     away,
                "market":        market_key,
                "outcome":       outcome.get("side"),
                "price":         outcome.get("odds"),
                "point":         point,
                "commence_time": start_time,
            })

    bet_rows = []
    bet_book = game.get("markets", {}).get(str(bet_book_id), {}).get("event", {}) or {}
    for market_key in MARKET_KEYS:
        for outcome in (bet_book.get(market_key) or []):
            bet_info = outcome.get("bet_info") or {}
            tickets = bet_info.get("tickets") or {}
            money = bet_info.get("money") or {}
            bet_rows.append({
                "snapshot_dt": snap,
                "game_date":   game_date,
                "home_team":   home,
                "away_team":   away,
                "market":      market_key,
                "outcome":     outcome.get("side"),
                "bet_pct":     tickets.get("percent"),
                "money_pct":   money.get("percent"),
            })

    result_row = {
        "game_date":  game_date,
        "home_team":  home,
        "away_team":  away,
        "home_score": home_score,
        "away_score": away_score,
        "status":     status,
        "game_pk":    game_pk,
    }
    return odds_rows, bet_rows, result_row


def fetch_and_parse(date_str: str = None,
                    snapshot_dt: str = None,
                    odds_book_id: int = DRAFTKINGS_BOOK_ID,
                    bet_book_id: int = BET_INFO_BOOK_ID):
    """Fetch and parse MLB data.

    date_str:
      None  → current scoreboard (today's games, live state)
      "YYYY-MM-DD" → closing snapshot for that date

    snapshot_dt:
      None and date_str=None → tag rows with current UTC time (intraday)
      None and date_str=...  → tag rows with each game's start_time (closing)
      <iso string>           → use this as the tag for every row

    Returns (odds_rows, bet_rows, result_rows) as flat lists.
    """
    params = {}
    if date_str:
        params["date"] = date_str.replace("-", "")
    resp = requests.get(AN_URL, params=params, timeout=30)
    resp.raise_for_status()
    games = resp.json().get("games") or []

    if date_str is None and snapshot_dt is None:
        snapshot_dt = datetime.now(timezone.utc).isoformat()

    all_odds, all_bet, all_results = [], [], []
    for game in games:
        o, b, r = parse_game(game, odds_book_id, bet_book_id, snapshot_dt)
        all_odds.extend(o)
        all_bet.extend(b)
        all_results.append(r)
    return all_odds, all_bet, all_results


if __name__ == "__main__":
    import sys
    date_str = sys.argv[1] if len(sys.argv) > 1 else None
    odds, bet, results = fetch_and_parse(date_str)
    print(f"Date: {date_str or 'current'}")
    print(f"  {len(results)} games, {len(odds)} odds rows, {len(bet)} bet_pct rows")
    if results:
        r = results[0]
        print(f"  Sample: {r['away_team']} @ {r['home_team']}, "
              f"status={r['status']!r}, score={r['away_score']}-{r['home_score']}")
