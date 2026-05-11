# What 6,000 MLB games tell us about fading the public

For the 2024 and 2025 MLB seasons I logged closing odds from DraftKings, consensus bet percentages from Action Network, and final scores for every game. That left 5,993 moneyline games and 5,700 totals with everything I needed to ask one question: does betting against the public actually beat the juice?

Short version: no, not in a way you can rely on. There's a hint of a real effect in one corner of the grid, but it doesn't survive a time-split.

## The setup

For each game I have two numbers per side:

- % of tickets — what share of bets landed on that side
- % of money — what share of dollars did

When these diverge, the folk story is that "sharp money" is on whichever side has more dollars but fewer tickets. I wanted to put a number on it.

## What the public does on moneylines

Simplest possible strategy: bet whichever side has more money. Across all 5,993 games, that wins 54.1% of the time. Sounds fine. But the public is usually backing favorites, which win more than half by definition, so the relevant question is what happens after you pay the price. The answer: -5.88% ROI. About a vig's worth of loss.

| Public money % | Games | Win rate | ROI |
|---|---|---|---|
| 50-55% | 506 | 46.2% | -9.90% |
| 55-60% | 596 | 46.8% | -12.54% |
| 60-65% | 584 | 53.1% | -1.46% |
| 65-70% | 586 | 51.4% | -4.74% |
| 70-80% | 1,153 | 52.0% | -7.77% |
| 80%+ | 2,545 | 59.3% | -4.13% |

Nothing jumps off the page. The 50-55% bucket looks ugly for the public (heavy losses on near-coin-flip games) but it's noisy and not big enough to bet against confidently.

## Fading the public, stratified

A cleaner cut: stratify by two things at once — how much of a favorite the public's side actually is (devigged implied probability), and how heavy the money is on that side. The intuition: a 60% favorite at 60% money is fairly priced. A 60% favorite at 80% money might be over-juiced because the book is charging extra to absorb the action.

The "bias" column is (actual win rate) minus (devigged implied probability). Negative bias means the book over-priced the public side, which is the case where fading has edge.

```
public is moderate favorite (55-70% implied)
  money %     games   pub WR    devig     bias        fade ROI
  50-60%        281    52.3%    58.4%   -6.06% *     +10.29%
  60-70%        403    57.8%    58.8%   -1.00%        -1.38%
  70-80%        533    54.8%    59.4%   -4.59% *      +6.77%
  80%+         1762    60.3%    61.1%   -0.83%        -2.72%
```

The asterisks flag cells where the bias is at least two standard errors from zero (roughly p<0.05). Two cells look statistically meaningful: moderate favorites with relatively light public money (50-60% and 70-80%). Fading those returned +10% and +6.8% ROI on the sample.

Pretty exciting, right?

## The time-split that kills it

A backtest result with two asterisks and a +10% ROI is almost always wrong. The dataset has 6,000 games, but the moderate-favorite-light-money cell only contains 281 of them. So I split the dataset chronologically (midpoint: 2025-04-23) and ran the same grid on each half:

```
public $%  |   Half A             |   Half B             | verdict
50-60%     | 126  -7.89%  +15.67% | 155  -4.58%   +5.92% | weak (same direction, neither significant)
60-70%     | 169  -0.25%   -3.02% | 234  -1.55%   -0.20% | weak
70-80%     | 224  -5.62%   +8.92% | 309  -3.85%   +5.21% | weak
80%+       | 1011 +1.75%   -8.63% | 751  -4.29%   +5.23% | INCONSISTENT (opposite signs)
```

The two cells that hit significance in the full sample point the same direction in each half, but neither half is significant on its own. The 80%+ row — biggest sample by far — flips direction between halves. That's the textbook signature of a result fit to noise. The full-sample asterisks come from pooling halves that happened to lean the same way, not from a stable bias the book is leaving on the table.

## What I'm taking away

A few honest things from sitting with the numbers:

1. The public loses by about the vig, not by more. Across 6,000 games, blindly fading public money on moneylines does not beat -110. Books have tightened this gap if it was ever bigger.
2. There's a residual hint of something in the moderate-favorite, light-money cell. Same direction in both halves, neither half significant on its own. At my sample size I can't tell whether that's a real edge or sampling residue.
3. The standard sharp-money proxy (money% minus ticket%) didn't help. Bucketing ML bets by divergence size produced no monotonic ROI pattern.
4. Totals look noisier than moneylines. Public is at 49.5% / -5.5% ROI overall and no public-money bucket shows a fade edge worth chasing.

If I keep going, the right next move is more data — another full season — and a pre-registered constraint to the moderate-favorite, light-money cell only, rather than re-scanning the whole grid (which is how you find spurious significance the first time).

## Methodology

- Data source: Action Network public betting endpoint for MLB. Closing odds from book 30 (DraftKings). Bet and money percentages from book 15 (consensus). Dates 2024-04-01 through 2026-05-09.
- Pipeline: appended daily by an Anthropic Routines schedule. Code lives in `scripts/` and the analysis itself is in `scripts/analyze.py` — pure stdlib, no pandas.
- Devigging: each side's raw implied probability divided by the sum of both sides' implied probabilities. Crude but adequate for stratifying into 15-percentage-point buckets.
- Significance: bias divided by binomial SE of the win rate. Flagged * when the magnitude is at least 2.
- Pushes on totals (game lands exactly on the line) are dropped from totals ROI.

## What this is and isn't

It's an honest pass through one season-and-a-half of public-betting data. It's not a model and it's not a betting recommendation. The biggest thing I learned was about my own process: my first read on the full sample looked like a real edge, and only the time-split forced me to give that up. That bias-toward-finding-something is probably the most useful thing to internalize before doing more of this work.

Code: [scripts/analyze.py](scripts/analyze.py).
