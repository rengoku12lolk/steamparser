"""
exporter.py
-----------
Handles JSON and CSV export of analytics results.
"""

import csv
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Union

logger = logging.getLogger(__name__)

GAME_CSV_FIELDS = [
    "app_id", "title", "current_price_usd", "original_price_usd",
    "discount_percent", "deal_score", "is_high_value", "promotion_type",
    "review_score", "review_count", "review_summary", "metacritic_score",
    "release_date", "developers", "publishers", "genres", "tags",
    "owners_estimate", "avg_playtime_forever", "store_url", "fetched_at",
]

PUBLISHER_CSV_FIELDS = [
    "publisher", "title_count", "avg_review_score", "positive_title_rate",
    "avg_deal_score", "publisher_score",
]


def _ts() -> str:
    return datetime.utcnow().strftime("%Y%m%d_%H%M%S")


def _list_to_str(val) -> str:
    if isinstance(val, list):
        return "; ".join(str(v) for v in val)
    return str(val) if val is not None else ""


def export_json(data: dict, output_dir: Union[str, Path] = "output") -> Path:
    """Write full analytics payload as pretty-printed JSON."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"steam_analytics_{_ts()}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    logger.info("JSON exported → %s", path)
    return path


def export_games_csv(games: list[dict],
                     output_dir: Union[str, Path] = "output",
                     filename: str = None) -> Path:
    """Write game records to CSV."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / (filename or f"games_{_ts()}.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=GAME_CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for g in games:
            row = {k: _list_to_str(g.get(k)) for k in GAME_CSV_FIELDS}
            writer.writerow(row)
    logger.info("Games CSV exported → %s (%d rows)", path, len(games))
    return path


def export_publishers_csv(publishers: list[dict],
                           output_dir: Union[str, Path] = "output") -> Path:
    """Write publisher rankings to CSV."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"publishers_{_ts()}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=PUBLISHER_CSV_FIELDS,
                                extrasaction="ignore")
        writer.writeheader()
        for p in publishers:
            writer.writerow({k: p.get(k, "") for k in PUBLISHER_CSV_FIELDS})
    logger.info("Publishers CSV exported → %s (%d rows)", path, len(publishers))
    return path


def export_promotions_csv(promotions: dict,
                           output_dir: Union[str, Path] = "output") -> dict:
    """Write each promotion bucket to its own CSV file."""
    paths = {}
    for bucket, games in promotions.items():
        if games:
            p = export_games_csv(games, output_dir,
                                  filename=f"promo_{bucket}_{_ts()}.csv")
            paths[bucket] = str(p)
    return paths


def build_full_export(games: list[dict],
                       publishers: list[dict],
                       promotions: dict,
                       summary: dict) -> dict:
    """Assemble the complete structured output payload."""
    return {
        "meta": {
            "generated_at": datetime.utcnow().isoformat(),
            "tool": "SteamAnalyticsTool v1.0",
            "methodology": {
                "deal_score": {
                    "description": "Composite score 0-100 for deal attractiveness",
                    "weights": {
                        "review_quality": "40% — Bayesian-adjusted review score",
                        "discount_size": "30% — sqrt-scaled discount percentage",
                        "price_value": "15% — log-inverse of current price",
                        "popularity": "15% — log-scaled review count",
                    }
                },
                "publisher_score": {
                    "description": "Composite publisher quality score 0-100",
                    "weights": {
                        "avg_review_score": "50%",
                        "positive_title_rate": "30% — % titles with score ≥ 80",
                        "avg_deal_score": "20%",
                    }
                }
            }
        },
        "summary": summary,
        "best_value_games": sorted(games, key=lambda x: x.get("deal_score", 0),
                                    reverse=True)[:50],
        "top_publishers": publishers[:20],
        "promotions": promotions,
        "all_games": games,
    }
