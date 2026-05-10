# MLB Odds & Betting Percentage Tracker — Implementation Plan

## Overview

Automated pipeline that logs DraftKings MLB closing odds, public betting
percentages (% of tickets and % of money), and final game results for every
MLB game. Runs daily via Anthropic Routines; data is appended as CSV to a
GitHub repo.

**Goal:** Build a dataset to study the relationship between public money
distribution, book odds, and outcomes. Key questions:
- Does heavy public money (>70% on one side) predict winners or losers?
- Where do line movements diverge from bet % (sharp money signal)?
- Is there closing-line value associated with public-vs-sharp side?

**Repo:** `E:\OpenBet\mlb-odds-tracker-repo\`
**Plan:** this document, `E:\OpenBet\mlb-odds-tracker\plan.md`

---

## Architecture

Single Action Network endpoint provides everything in one call:

```
https://api.actionnetwork.com/web/v2/scoreboard/publicbetting/mlb?date=YYYYMMDD

  ├── markets["30"] → DraftKings closing odds (price + line)
  ├── markets["15"] → consensus bet_info (tickets %, money %)
  └── boxscore.stats.{home,away}.runs → final scores
```

Two-book split is required because `bet_info` is populated only on the
consensus feed (book 15), not on individual sportsbook entries.

**Pipeline flow:**

```
Daily Routine (12:30 AM ET, after all West Coast games finish)
    └── run_daily.py --mode closing --date YESTERDAY --lookback-days 3
        ├── Fetch closing payload for YESTERDAY and 3 preceding days
        ├── Parse with fetch_an.parse_game (shared with backfill)
        ├── For each game in the union:
        │     • new game           → append result + odds + bet rows
        │     • seen, non-final    → update result row in place
        │     • seen, final        → skip
        └── git commit → push to main
```

The lookback window catches games that finish after the routine runs (extra
innings, rain delays, suspensions) and games rescheduled within ~3 days.
A game can't get stuck with null scores unless it stays in-progress for
longer than the lookback window, in which case a manual re-run with a wider
window fixes it.

Optional second Routine (intraday `snapshot` mode) can capture pre-game
state at multiple points if line/bet movement analysis is wanted later.

---

## Repository Structure

```
mlb-odds-tracker-repo/
├── scripts/
│   ├── fetch_an.py              # Action Network client (parse_game + fetch_and_parse)
│   ├── run_daily.py             # Orchestrator — snapshot or closing mode
│   ├── backfill.py              # Historical backfill (uses fetch_an)
│   ├── inspect_an_structure.py  # Diagnostic — dumps response shape
│   └── inspect_books.py         # Diagnostic — identifies book IDs
├── data/
│   ├── odds_log.csv             # All odds rows (book 30, DraftKings)
│   ├── bet_pcts_log.csv         # All bet % rows (book 15, consensus)
│   └── results_log.csv          # All result rows
├── analysis/
│   └── explore.ipynb            # Analysis notebook (added later)
├── requirements.txt             # requests
└── .gitignore
```

---

## Data Source

### Action Network — `publicbetting/mlb` endpoint

- **URL:** `https://api.actionnetwork.com/web/v2/scoreboard/publicbetting/mlb`
- **Auth:** None required (unofficial but publicly accessible)
- **Date param:** `?date=YYYYMMDD` (no dashes); omit for current scoreboard
- **Coverage:** `bet_info` populated for ~2024 season onward; pre-2024 returns
  games but with all-zero `bet_info`

**Key response paths used:**
- `games[*].teams[]` — list of team objects with `id` + `full_name`
- `games[*].home_team_id` / `away_team_id` — for team-name lookup
- `games[*].start_time` — ISO UTC; converted to ET to get `game_date`
- `games[*].id` — unique game identifier (used as `game_pk`)
- `games[*].status` / `real_status` — `complete` / `closed` for final games
- `games[*].boxscore.stats.{home,away}.runs` — final score
- `games[*].markets["30"].event.{moneyline,spread,total}[].odds` — closing price
- `games[*].markets["30"].event.{spread,total}[].value` — closing line
- `games[*].markets["15"].event.{moneyline,spread,total}[].bet_info.tickets.percent`
- `games[*].markets["15"].event.{moneyline,spread,total}[].bet_info.money.percent`

---

## Data Schemas

### data/odds_log.csv (closing odds, book 30 = DraftKings)
| Column        | Type     | Description                                  |
|---------------|----------|----------------------------------------------|
| snapshot_dt   | datetime | Game start_time (closing) or capture time (intraday) |
| game_date     | date     | Scheduled date in ET                         |
| home_team     | str      | Full team name                               |
| away_team     | str      | Full team name                               |
| market        | str      | `moneyline` / `spread` / `total`            |
| outcome       | str      | `home`/`away`/`over`/`under`                |
| price         | int      | American odds                                |
| point         | float    | Line for spread/total; null for moneyline    |
| commence_time | datetime | Game start_time (UTC)                        |

### data/bet_pcts_log.csv (bet %s, book 15 = consensus)
Same shape as odds_log, with `bet_pct` and `money_pct` columns instead of
`price` and `point`.

### data/results_log.csv (final scores)
| Column     | Type | Description                                    |
|------------|------|------------------------------------------------|
| game_date  | date | Date in ET                                     |
| home_team  | str  | Full team name                                 |
| away_team  | str  | Full team name                                 |
| home_score | int  | Final home score                               |
| away_score | int  | Final away score                               |
| status     | str  | `complete` / `closed` / etc                    |
| game_pk    | int  | Action Network game ID (used for dedup)        |

---

## Routine Configuration

### Routine — Daily Closing Snapshot

| Setting | Value |
|---------|-------|
| Name | `MLB Closing Snapshot` |
| Trigger | Schedule — daily, 12:30 AM ET |
| Repository | `mlb-odds-tracker` (main branch) |
| Unrestricted branch push | **Enabled** |
| Environment variables | None — Action Network requires no auth |
| Network access | **Custom** — add `api.actionnetwork.com`; check "Also include default list" so pip can reach PyPI |

**Routine prompt:**
```
Run the MLB closing-snapshot job for yesterday with a 3-day lookback:

1. Determine yesterday's date in America/New_York timezone (YESTERDAY, YYYY-MM-DD).
2. Install dependencies: pip install -r requirements.txt
3. Run: python scripts/run_daily.py --mode closing --date YESTERDAY --lookback-days 3
4. If any of data/odds_log.csv, data/bet_pcts_log.csv, or data/results_log.csv
   were modified, stage and commit:
     git add data/odds_log.csv data/bet_pcts_log.csv data/results_log.csv
     git commit -m "data: MLB closing YESTERDAY"
     git push origin main
5. Print the run summary, including any games still non-final.
```

### Optional second Routine — Intraday Snapshot (for line movement)

Same configuration but with prompt:
```
Run the MLB intraday snapshot:

1. pip install -r requirements.txt
2. python scripts/run_daily.py --mode snapshot
3. git add data/odds_log.csv data/bet_pcts_log.csv
   git commit -m "data: MLB intraday snapshot $(date -u +%Y-%m-%dT%H:%MZ)"
   git push origin main
```
Schedule at 11:00 AM ET (or several times per day if you want a denser
trajectory). Not required for the core analysis.

---

## Implementation Status

- [x] Scripts written and validated against live data (`scripts/fetch_an.py`,
      `run_daily.py`, `backfill.py`)
- [x] Inspector scripts confirm response structure
      (`inspect_an_structure.py`, `inspect_books.py`)
- [x] Backfill dry-run hit 100% bet_pct and 100% score coverage on a recent
      3-day sample
- [ ] Full backfill run from 2024-04-01 → yesterday (in progress / pending)
- [ ] Commit scripts + initial data to GitHub
- [ ] GitHub auth for Claude Code (gh CLI + `/web-setup` OR Claude GitHub App)
- [ ] Create Routine at claude.ai/code/routines
- [ ] First scheduled run validated

---

## Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Action Network API is unofficial | Single point of failure — monitor run status; if it breaks, fall back to scraping or to a paid odds API |
| Book IDs change | `inspect_books.py` re-runs in <1 min to identify a new DraftKings book_id |
| Response shape changes | `inspect_an_structure.py` flags any drift; parsing is centralized in fetch_an.parse_game |
| Postponed games | Status is captured per row; dedup via game_pk lets the closing run safely re-execute when games are made up |
| Daily routine cap (5/day Pro, 15/day Max) | One scheduled routine well within Pro plan |
