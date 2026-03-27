# Steam Analytics Tool

A Python tool that fetches, scores, and analyses Steam game data — deals,
publishers, and promotions — using Steam's public store API and the SteamSpy API.

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run with default settings (all sources, no enrichment)
python main.py

# 3. Run with enrichment (adds tags, review counts for top 50 games)
python main.py --enrich 50

# 4. Filter: Action games with ≥ 40% discount
python main.py --genre Action --min-discount 40

# 5. Re-analyse existing export without fetching
python main.py --input output/steam_analytics_20250101_120000.json
```

Output files appear in `./output/` (or your `--output` path):

| File | Contents |
|---|---|
| `steam_analytics_<ts>.json` | Full structured export (all data + methodology) |
| `games_<ts>.csv` | All game records with scores |
| `publishers_<ts>.csv` | Publisher rankings |
| `promo_deep_discounts_<ts>.csv` | Games with ≥ 70% discount |
| `promo_high_rated_on_sale_<ts>.csv` | Highly rated games on sale |
| `promo_best_value_deals_<ts>.csv` | Top deal-score games |
| `promo_budget_gems_<ts>.csv` | Games ≤ $5 with ≥ 75 review score |

---

## CLI Options

```
--mode          featured | sellers | specials | all (default: all)
--limit         Max games per source (default: 100)
--enrich N      Enrich top N games with SteamSpy detail data
--full-details  Also fetch full Steam store page for enriched games
--output DIR    Output directory (default: ./output)
--input FILE    Re-analyse an existing JSON export
--country CC    Steam store country code (default: US)
--genre GENRE   Filter by genre or tag (repeatable)
--min-price X   Minimum current price in USD
--max-price X   Maximum current price in USD
--min-discount  Minimum discount percentage
--min-review    Minimum review score (0–100)
```

---

## Scoring Methodology

### Deal Score (0–100)

Each game receives a composite deal score based on four weighted components:

| Component | Weight | Method |
|---|---|---|
| Review Quality | 40% | Bayesian-adjusted review score (shrinks toward neutral when review count < 50) |
| Discount Size | 30% | √(discount%) — rewards deep discounts non-linearly |
| Price Value | 15% | log-inverse of current price; free = 1.0, ≥$60 = 0 |
| Popularity | 15% | log₁₀(review_count) / 6 — caps at 1M reviews |

**High-value flag** is set when ANY of:
- Review ≥ 80% AND discount ≥ 40%
- Review ≥ 85% AND price ≤ $5
- Discount ≥ 70% AND review ≥ 70%

### Publisher Score (0–100)

| Component | Weight | Method |
|---|---|---|
| Avg Review Score | 50% | Mean across all publisher titles |
| Positive Title Rate | 30% | % of titles with review score ≥ 80 |
| Avg Deal Score | 20% | Mean deal score across titles |

---

## Promotion Categories

| Category | Criteria |
|---|---|
| `deep_discount` | Discount ≥ 70% |
| `high_rated_sale` | Review ≥ 80% AND discount ≥ 25% |
| `major_sale` | Discount ≥ 50% |
| `regular_sale` | Discount ≥ 25% |
| `minor_sale` | Any discount < 25% |

---

## Data Sources

- **Steam Store API** (`store.steampowered.com/api/`) — game details, pricing, featured items. Public, no key required.
- **SteamSpy API** (`steamspy.com/api.php`) — tags, owner estimates, review counts, top sellers. Public, no key required.

Both APIs are rate-limited. The tool defaults to 1 request per 1.5 seconds with
exponential back-off on 429 responses.

---

## Ethics & Compliance

- Uses **official public APIs only** — no HTML scraping.
- Respects rate limits with built-in throttling and back-off.
- Includes a descriptive User-Agent header identifying the tool.
- SteamSpy's Terms of Service permit non-commercial API use with attribution.
- Steam's Web API Terms permit personal/educational use.

---

## Project Structure

```
steam_analytics/
├── main.py           # CLI entry point
├── steam_parser.py   # API integration (Steam + SteamSpy)
├── analytics.py      # Scoring, ranking, and filtering logic
├── exporter.py       # JSON / CSV export
├── requirements.txt
└── README.md
```

---

## Example Console Output

```
============================================================
  STEAM ANALYTICS — SUMMARY
============================================================
  Total games analysed : 287
  Games on sale        : 134
  High-value games     : 23
  Avg review score     : 74.3%
  Avg discount         : 42.1%

  TOP 5 PUBLISHERS:
    1. Valve                           score=88.4
    2. CD Projekt RED                  score=85.1
    3. Larian Studios                  score=83.7
    4. Supergiant Games                score=82.9
    5. Devolver Digital                score=79.6

  TOP 10 DEALS (by deal score):
    [ 87.3] Hades                                    $3.74  -75%  rev=96.0
    [ 85.1] Baldur's Gate 3                          $47.99  -20%  rev=97.0
    ...
============================================================
```
