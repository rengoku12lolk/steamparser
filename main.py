"""
main.py
-------
CLI entry point for the Steam Analytics Tool.

Usage examples
--------------
# Fetch featured + top sellers, export all formats:
    python main.py

# Only top sellers, filter to Action games with ≥ 50% discount:
    python main.py --mode sellers --genre Action --min-discount 50

# Full run with custom output directory:
    python main.py --mode all --output ./results

# Dry run (use cached data):
    python main.py --mode all --input ./output/steam_analytics_20250101_120000.json
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from steam_parser import SteamParser
from analytics import enrich_games, rank_publishers, find_notable_promotions, generate_summary, filter_games
from exporter import export_json, export_games_csv, export_publishers_csv, export_promotions_csv, build_full_export

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("steam_analytics.main")


def fetch_data(args) -> list[dict]:
    """Fetch raw game data from Steam/SteamSpy APIs."""
    parser = SteamParser(country=args.country)
    games: list[dict] = []

    if args.mode in ("featured", "all"):
        logger.info("Fetching featured games …")
        featured = parser.get_featured_games()
        logger.info("  → %d featured games", len(featured))
        games.extend(featured)

    if args.mode in ("sellers", "all"):
        logger.info("Fetching top sellers (SteamSpy) …")
        top = parser.get_top_sellers_steamspy(limit=args.limit)
        logger.info("  → %d top-seller records", len(top))
        games.extend(top)

    if args.mode in ("specials", "all"):
        logger.info("Fetching current specials/sales (SteamSpy) …")
        specials = parser.get_specials_steamspy()
        logger.info("  → %d specials", len(specials))
        games.extend(specials)

    # De-duplicate by app_id
    seen: set = set()
    unique: list[dict] = []
    for g in games:
        aid = g.get("app_id")
        if aid and aid not in seen:
            seen.add(aid)
            unique.append(g)

    logger.info("Total unique games before enrichment: %d", len(unique))

    # Enrich a subset with full Steam API details + SteamSpy tags
    if args.enrich and unique:
        logger.info("Enriching top %d games with detailed API data …", args.enrich)
        # Sort by deal potential first (discount + basic review)
        to_enrich = sorted(unique, key=lambda x: (
            x.get("discount_percent", 0) + (x.get("review_score", 0) or 0)
        ), reverse=True)[:args.enrich]

        enriched_ids = {g["app_id"] for g in to_enrich}
        for i, g in enumerate(unique):
            if g["app_id"] not in enriched_ids:
                continue
            logger.info("  [%d/%d] Enriching '%s' (id=%s) …",
                        i+1, args.enrich, g.get("title"), g.get("app_id"))
            spy_data = parser.enrich_with_steamspy(g["app_id"])
            if spy_data:
                g.update(spy_data)
            # Optionally also pull full Steam details
            if args.full_details:
                detail = parser.get_app_details(g["app_id"])
                if detail:
                    # Merge without overwriting good SteamSpy data
                    for k, v in detail.items():
                        if k not in g or g[k] in (None, [], ""):
                            g[k] = v

    return unique


def run(args):
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # ---- Load or fetch data ----
    if args.input:
        logger.info("Loading cached data from %s", args.input)
        with open(args.input, "r") as f:
            cached = json.load(f)
        games = cached.get("all_games", [])
    else:
        games = fetch_data(args)

    if not games:
        logger.error("No game data retrieved. Aborting.")
        sys.exit(1)

    # ---- Scoring ----
    logger.info("Computing deal scores …")
    games = enrich_games(games)

    # ---- Filtering ----
    filter_kwargs = {}
    if args.genre:
        filter_kwargs["genres"] = args.genre
    if args.min_price is not None:
        filter_kwargs["min_price"] = args.min_price
    if args.max_price is not None:
        filter_kwargs["max_price"] = args.max_price
    if args.min_discount is not None:
        filter_kwargs["min_discount"] = args.min_discount
    if args.min_review is not None:
        filter_kwargs["min_review_score"] = args.min_review

    if filter_kwargs:
        logger.info("Applying filters: %s", filter_kwargs)
        games = filter_games(games, **filter_kwargs)
        logger.info("Games after filter: %d", len(games))

    # ---- Analytics ----
    logger.info("Ranking publishers …")
    publishers = rank_publishers(games)

    logger.info("Detecting notable promotions …")
    promotions = find_notable_promotions(games)

    logger.info("Generating summary …")
    summary = generate_summary(games, publishers)

    # ---- Print console summary ----
    print("\n" + "="*60)
    print("  STEAM ANALYTICS — SUMMARY")
    print("="*60)
    print(f"  Total games analysed : {summary['total_games']}")
    print(f"  Games on sale        : {summary['games_on_sale']}")
    print(f"  High-value games     : {summary['high_value_games']}")
    print(f"  Avg review score     : {summary['avg_review_score']}%")
    print(f"  Avg discount         : {summary['avg_discount_pct']}%")
    print()
    print("  TOP 5 PUBLISHERS:")
    for i, p in enumerate(summary["top_publishers"], 1):
        print(f"    {i}. {p['publisher']:<30} score={p['publisher_score']:.1f}")
    print()
    print("  TOP 10 DEALS (by deal score):")
    top10 = sorted(games, key=lambda x: x.get("deal_score", 0), reverse=True)[:10]
    for g in top10:
        print(f"    [{g.get('deal_score', 0):>5.1f}] {g.get('title', '?'):<40} "
              f"${g.get('current_price_usd', 0):.2f}  "
              f"-{g.get('discount_percent', 0)}%  "
              f"rev={g.get('review_score') or 'N/A'}")
    print("="*60 + "\n")

    # ---- Export ----
    payload = build_full_export(games, publishers, promotions, summary)
    json_path = export_json(payload, output_dir)
    export_games_csv(games, output_dir)
    export_publishers_csv(publishers, output_dir)
    promo_paths = export_promotions_csv(promotions, output_dir)

    logger.info("All exports complete. Output directory: %s", output_dir)
    logger.info("Main JSON report: %s", json_path)
    for bucket, path in promo_paths.items():
        logger.info("  Promotion CSV [%s]: %s", bucket, path)


def parse_args():
    p = argparse.ArgumentParser(
        description="Steam Analytics Tool — fetch, score, and export Steam game data."
    )
    p.add_argument(
        "--mode", choices=["featured", "sellers", "specials", "all"],
        default="all", help="Which Steam data source to pull from (default: all)"
    )
    p.add_argument(
        "--limit", type=int, default=100,
        help="Max games to fetch per source (default: 100)"
    )
    p.add_argument(
        "--enrich", type=int, default=0,
        help="Enrich top N games with full SteamSpy details (default: 0)"
    )
    p.add_argument(
        "--full-details", action="store_true",
        help="Also fetch full Steam store details for enriched games (slower)"
    )
    p.add_argument(
        "--output", default="output",
        help="Output directory for exported files (default: ./output)"
    )
    p.add_argument(
        "--input", default=None,
        help="Path to existing JSON export to re-analyse without fetching"
    )
    p.add_argument(
        "--country", default="US",
        help="Steam store country code for pricing (default: US)"
    )
    # Filters
    p.add_argument("--genre", nargs="+", help="Filter by genre(s) / tag(s)")
    p.add_argument("--min-price", type=float, help="Minimum price filter (USD)")
    p.add_argument("--max-price", type=float, help="Maximum price filter (USD)")
    p.add_argument("--min-discount", type=int, help="Minimum discount %% filter")
    p.add_argument("--min-review", type=float, help="Minimum review score filter (0-100)")
    return p.parse_args()


if __name__ == "__main__":
    run(parse_args())
