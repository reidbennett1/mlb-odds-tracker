"""Quick exploratory analysis on the backfilled data.

Joins odds_log, bet_pcts_log, and results_log; reports:
  1. Moneyline win rate and $1 ROI by public-money bucket
  2. Total (over/under) the same
  3. Tickets % vs money % divergence (sharp money signal)

Pure stdlib — no pandas dependency.
"""

import csv
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"

ODDS_CSV     = DATA_DIR / "odds_log.csv"
BET_PCTS_CSV = DATA_DIR / "bet_pcts_log.csv"
RESULTS_CSV  = DATA_DIR / "results_log.csv"


def american_to_decimal(odds: int) -> float:
    return 1 + (odds / 100 if odds > 0 else 100 / -odds)


def load_results() -> dict:
    out = {}
    with open(RESULTS_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                h = int(row["home_score"]) if row["home_score"] else None
                a = int(row["away_score"]) if row["away_score"] else None
            except ValueError:
                continue
            if h is None or a is None:
                continue
            key = (row["game_date"], row["home_team"], row["away_team"])
            out[key] = {"home_score": h, "away_score": a, "status": row["status"]}
    return out


def load_market_table(path: Path, value_cols: list) -> dict:
    """Nested dict: (game_date, home, away) -> market -> outcome -> values."""
    out: dict = defaultdict(lambda: defaultdict(dict))
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["game_date"], row["home_team"], row["away_team"])
            out[key][row["market"]][row["outcome"]] = {c: row.get(c) for c in value_cols}
    return out


def _fnum(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _inum(s):
    try:
        return int(s)
    except (TypeError, ValueError):
        return None


def analyze_moneyline(results, odds, bets):
    print("\n" + "=" * 78)
    print("MONEYLINE — public-money bucket  ->win rate & ROI of betting public side")
    print("=" * 78)

    buckets = [(50, 55), (55, 60), (60, 65), (65, 70), (70, 80), (80, 101)]
    stats = {b: {"n": 0, "wins": 0, "pnl": 0.0} for b in buckets}
    overall = {"n": 0, "wins": 0, "pnl": 0.0}

    for key, r in results.items():
        ml_o = odds.get(key, {}).get("moneyline")
        ml_b = bets.get(key, {}).get("moneyline")
        if not ml_o or not ml_b:
            continue
        if "home" not in ml_o or "away" not in ml_o:
            continue

        hm = _fnum(ml_b.get("home", {}).get("money_pct"))
        am = _fnum(ml_b.get("away", {}).get("money_pct"))
        hp = _inum(ml_o.get("home", {}).get("price"))
        ap = _inum(ml_o.get("away", {}).get("price"))
        if None in (hm, am, hp, ap):
            continue

        winner = "home" if r["home_score"] > r["away_score"] else "away"
        public = "home" if hm > am else "away"
        pub_money = max(hm, am)
        pub_price = hp if public == "home" else ap
        won = (winner == public)
        pnl = (american_to_decimal(pub_price) - 1) if won else -1.0

        overall["n"] += 1
        overall["wins"] += won
        overall["pnl"] += pnl
        for (lo, hi) in buckets:
            if lo <= pub_money < hi:
                stats[(lo, hi)]["n"] += 1
                stats[(lo, hi)]["wins"] += won
                stats[(lo, hi)]["pnl"] += pnl
                break

    print(f"\n{'public $%':<10s} {'games':>7s} {'public WR':>10s} {'$1 PnL':>10s} {'ROI':>8s}")
    print("-" * 50)
    for (lo, hi), c in stats.items():
        if c["n"] == 0:
            continue
        label = f"{lo}-{hi}%" if hi != 101 else f"{lo}+%"
        print(f"{label:<10s} {c['n']:>7d} {c['wins']/c['n']:>10.1%} "
              f"{c['pnl']:>+10.2f} {c['pnl']/c['n']:>+8.2%}")
    if overall["n"]:
        print("-" * 50)
        print(f"{'overall':<10s} {overall['n']:>7d} {overall['wins']/overall['n']:>10.1%} "
              f"{overall['pnl']:>+10.2f} {overall['pnl']/overall['n']:>+8.2%}")


def analyze_totals(results, odds, bets):
    print("\n" + "=" * 78)
    print("TOTAL — public-money bucket on over/under  ->WR & ROI of betting public")
    print("=" * 78)

    buckets = [(50, 60), (60, 70), (70, 101)]
    stats = {b: {"n": 0, "wins": 0, "pnl": 0.0} for b in buckets}
    overall = {"n": 0, "wins": 0, "pnl": 0.0, "pushes": 0}

    for key, r in results.items():
        tot_o = odds.get(key, {}).get("total")
        tot_b = bets.get(key, {}).get("total")
        if not tot_o or not tot_b:
            continue
        if "over" not in tot_o or "under" not in tot_o:
            continue

        om = _fnum(tot_b.get("over", {}).get("money_pct"))
        um = _fnum(tot_b.get("under", {}).get("money_pct"))
        op = _inum(tot_o.get("over", {}).get("price"))
        up = _inum(tot_o.get("under", {}).get("price"))
        line = _fnum(tot_o.get("over", {}).get("point"))
        if None in (om, um, op, up, line):
            continue

        total = r["home_score"] + r["away_score"]
        if total == line:
            overall["pushes"] += 1
            continue
        actual = "over" if total > line else "under"
        public = "over" if om > um else "under"
        pub_money = max(om, um)
        pub_price = op if public == "over" else up
        won = (actual == public)
        pnl = (american_to_decimal(pub_price) - 1) if won else -1.0

        overall["n"] += 1
        overall["wins"] += won
        overall["pnl"] += pnl
        for (lo, hi) in buckets:
            if lo <= pub_money < hi:
                stats[(lo, hi)]["n"] += 1
                stats[(lo, hi)]["wins"] += won
                stats[(lo, hi)]["pnl"] += pnl
                break

    print(f"\n{'public $%':<10s} {'games':>7s} {'public WR':>10s} {'$1 PnL':>10s} {'ROI':>8s}")
    print("-" * 50)
    for (lo, hi), c in stats.items():
        if c["n"] == 0:
            continue
        label = f"{lo}-{hi}%" if hi != 101 else f"{lo}+%"
        print(f"{label:<10s} {c['n']:>7d} {c['wins']/c['n']:>10.1%} "
              f"{c['pnl']:>+10.2f} {c['pnl']/c['n']:>+8.2%}")
    if overall["n"]:
        print("-" * 50)
        print(f"{'overall':<10s} {overall['n']:>7d} {overall['wins']/overall['n']:>10.1%} "
              f"{overall['pnl']:>+10.2f} {overall['pnl']/overall['n']:>+8.2%}")
        print(f"   ({overall['pushes']} pushes excluded)")


def analyze_divergence(results, odds, bets):
    print("\n" + "=" * 78)
    print("DIVERGENCE — when $% > ticket% on the same side (sharp money proxy)")
    print("=" * 78)
    print("Strategy: bet the moneyline side with more $%, bucketed by ($% - ticket%)")

    buckets = [("low (<5pp)", 0, 5),
               ("mod (5-15pp)", 5, 15),
               ("high (15-25pp)", 15, 25),
               ("huge (25pp+)", 25, 999)]
    stats = {b[0]: {"n": 0, "wins": 0, "pnl": 0.0} for b in buckets}

    for key, r in results.items():
        ml_o = odds.get(key, {}).get("moneyline")
        ml_b = bets.get(key, {}).get("moneyline")
        if not ml_o or not ml_b:
            continue

        hm = _fnum(ml_b.get("home", {}).get("money_pct"))
        ht = _fnum(ml_b.get("home", {}).get("bet_pct"))
        am = _fnum(ml_b.get("away", {}).get("money_pct"))
        at = _fnum(ml_b.get("away", {}).get("bet_pct"))
        hp = _inum(ml_o.get("home", {}).get("price"))
        ap = _inum(ml_o.get("away", {}).get("price"))
        if None in (hm, ht, am, at, hp, ap):
            continue

        money_side = "home" if hm > am else "away"
        # Divergence: how much more $% than ticket% on the money side
        if money_side == "home":
            div = hm - ht
            price = hp
        else:
            div = am - at
            price = ap

        winner = "home" if r["home_score"] > r["away_score"] else "away"
        won = (money_side == winner)
        pnl = (american_to_decimal(price) - 1) if won else -1.0

        for name, lo, hi in buckets:
            if lo <= div < hi:
                stats[name]["n"] += 1
                stats[name]["wins"] += won
                stats[name]["pnl"] += pnl
                break

    print(f"\n{'divergence':<15s} {'games':>7s} {'WR':>8s} {'$1 PnL':>10s} {'ROI':>8s}")
    print("-" * 55)
    for name, _, _ in buckets:
        c = stats[name]
        if c["n"] == 0:
            continue
        print(f"{name:<15s} {c['n']:>7d} {c['wins']/c['n']:>8.1%} "
              f"{c['pnl']:>+10.2f} {c['pnl']/c['n']:>+8.2%}")


def imp(odds: int) -> float:
    """American odds -> raw implied probability (with vig)."""
    return 100 / (odds + 100) if odds > 0 else -odds / (-odds + 100)


PROB_BUCKETS = [
    ("public is dog (<40%)",       0.00, 0.40),
    ("public is slight (40-55%)",  0.40, 0.55),
    ("public is mod fav (55-70%)", 0.55, 0.70),
    ("public is heavy fav (70%+)", 0.70, 1.01),
]
MONEY_BUCKETS = [
    ("50-60%", 50, 60),
    ("60-70%", 60, 70),
    ("70-80%", 70, 80),
    ("80%+",   80, 101),
]


def _compute_fade_cells(results, odds, bets, date_filter=None):
    cells: dict = defaultdict(lambda: {
        "n": 0, "wins": 0, "implied_sum": 0.0, "fade_pnl": 0.0
    })
    total = 0

    for key, r in results.items():
        game_date = key[0]
        if date_filter and not date_filter(game_date):
            continue
        ml_o = odds.get(key, {}).get("moneyline")
        ml_b = bets.get(key, {}).get("moneyline")
        if not ml_o or not ml_b:
            continue
        hm = _fnum(ml_b.get("home", {}).get("money_pct"))
        am = _fnum(ml_b.get("away", {}).get("money_pct"))
        hp = _inum(ml_o.get("home", {}).get("price"))
        ap = _inum(ml_o.get("away", {}).get("price"))
        if None in (hm, am, hp, ap):
            continue

        h_imp, a_imp = imp(hp), imp(ap)
        winner = "home" if r["home_score"] > r["away_score"] else "away"
        public = "home" if hm > am else "away"
        pub_money = max(hm, am)
        fade_price = ap if public == "home" else hp
        pub_imp = h_imp if public == "home" else a_imp
        fade_imp = a_imp if public == "home" else h_imp

        pub_devig = pub_imp / (pub_imp + fade_imp)
        public_won = 1 if winner == public else 0
        fade_pnl = -1.0 if public_won else (american_to_decimal(fade_price) - 1)

        prob_label = next(
            (lbl for lbl, lo, hi in PROB_BUCKETS if lo <= pub_devig < hi), None
        )
        money_label = next(
            (lbl for lbl, lo, hi in MONEY_BUCKETS if lo <= pub_money < hi), None
        )
        if prob_label is None or money_label is None:
            continue

        c = cells[(prob_label, money_label)]
        c["n"] += 1
        c["wins"] += public_won
        c["implied_sum"] += pub_devig
        c["fade_pnl"] += fade_pnl
        total += 1

    return cells, total


def _print_fade_cells(label, cells):
    print(f"\n--- {label} ---")
    for prob_label, _, _ in PROB_BUCKETS:
        print(prob_label)
        print(f"  {'public $%':<10s} {'games':>6s} {'pub WR':>8s} {'devig':>8s} "
              f"{'bias':>8s} {'SE':>6s} {'fade $':>10s} {'fade ROI':>10s}")
        any_row = False
        for money_label, _, _ in MONEY_BUCKETS:
            c = cells.get((prob_label, money_label))
            if not c or c["n"] == 0:
                continue
            any_row = True
            n = c["n"]
            wr = c["wins"] / n
            implied = c["implied_sum"] / n
            bias = wr - implied
            se = (wr * (1 - wr) / n) ** 0.5
            roi = c["fade_pnl"] / n
            marker = " *" if abs(bias) >= 2 * se else "  "
            print(f"  {money_label:<10s} {n:>6d} {wr:>8.1%} {implied:>8.1%} "
                  f"{bias:>+8.2%}{marker} {se:>5.2%} {c['fade_pnl']:>+10.2f} "
                  f"{roi:>+10.2%}")
        if not any_row:
            print(f"  (no games)")
        print()


def analyze_fade_stratified(results, odds, bets):
    print("\n" + "=" * 80)
    print("FADE-THE-PUBLIC stratified by devigged implied prob x public money %")
    print("=" * 80)
    print("Bias = (actual public WR) - (devigged implied prob).")
    print("  Negative bias -> book over-priced public side -> fade has edge.")
    print("  |bias| >= 2 x SE is roughly 95% significant (marked *).")
    cells, _ = _compute_fade_cells(results, odds, bets)
    _print_fade_cells("ALL GAMES (full backfill period)", cells)


def analyze_time_split(results, odds, bets):
    """Validate the fade signal by chronologically splitting into two halves."""
    print("\n" + "=" * 80)
    print("TIME-SPLIT VALIDATION (does the moderate-fav signal hold up?)")
    print("=" * 80)

    game_dates = []
    for key in results:
        if odds.get(key, {}).get("moneyline") and bets.get(key, {}).get("moneyline"):
            game_dates.append(key[0])
    game_dates.sort()
    if not game_dates:
        print("Insufficient data.")
        return

    midpoint = game_dates[len(game_dates) // 2]
    print(f"Midpoint date: {midpoint}\n")

    cells_a, n_a = _compute_fade_cells(results, odds, bets, lambda d: d < midpoint)
    cells_b, n_b = _compute_fade_cells(results, odds, bets, lambda d: d >= midpoint)
    print(f"Half A (before {midpoint}): {n_a} games")
    print(f"Half B (on/after {midpoint}): {n_b} games")

    _print_fade_cells(f"HALF A  (< {midpoint})",  cells_a)
    _print_fade_cells(f"HALF B  (>= {midpoint})", cells_b)

    print("=" * 80)
    print("SIDE-BY-SIDE: moderate-favorite row (where the signal lived)")
    print("=" * 80)
    prob_label = "public is mod fav (55-70%)"
    header = (f"  {'public $%':<10s} | "
              f"{'A n':>5s} {'A bias':>8s} {'A ROI':>8s}  | "
              f"{'B n':>5s} {'B bias':>8s} {'B ROI':>8s}  | verdict")
    print(header)
    print("-" * len(header))

    for money_label, _, _ in MONEY_BUCKETS:
        ca = cells_a.get((prob_label, money_label))
        cb = cells_b.get((prob_label, money_label))
        if not ca or not cb or ca["n"] == 0 or cb["n"] == 0:
            print(f"  {money_label:<10s} | (insufficient data in one half)")
            continue

        def _stats(c):
            n = c["n"]
            wr = c["wins"] / n
            implied = c["implied_sum"] / n
            bias = wr - implied
            se = (wr * (1 - wr) / n) ** 0.5
            roi = c["fade_pnl"] / n
            return n, bias, roi, se

        na, ba, ra, sa = _stats(ca)
        nb, bb, rb, sb = _stats(cb)

        same_sign = (ba * bb > 0)
        both_signif = (abs(ba) >= 2 * sa) and (abs(bb) >= 2 * sb)
        either_signif = (abs(ba) >= 2 * sa) or (abs(bb) >= 2 * sb)
        if same_sign and both_signif:
            verdict = "STRONG (both halves significant, same direction)"
        elif same_sign and either_signif:
            verdict = "moderate (one half significant, same direction)"
        elif same_sign:
            verdict = "weak (same direction, neither significant)"
        else:
            verdict = "INCONSISTENT (opposite signs)"

        print(f"  {money_label:<10s} | "
              f"{na:>5d} {ba:>+8.2%} {ra:>+8.2%}  | "
              f"{nb:>5d} {bb:>+8.2%} {rb:>+8.2%}  | {verdict}")


def main():
    print("Loading data...")
    results = load_results()
    odds = load_market_table(ODDS_CSV, ["price", "point"])
    bets = load_market_table(BET_PCTS_CSV, ["bet_pct", "money_pct"])
    print(f"  results: {len(results)} games with final scores")
    print(f"  odds:    {len(odds)} games covered")
    print(f"  bets:    {len(bets)} games covered")

    analyze_moneyline(results, odds, bets)
    analyze_totals(results, odds, bets)
    analyze_divergence(results, odds, bets)
    analyze_fade_stratified(results, odds, bets)
    analyze_time_split(results, odds, bets)


if __name__ == "__main__":
    main()
