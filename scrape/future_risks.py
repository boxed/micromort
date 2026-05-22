"""Speculative / projected future mortality risks.

These are forecasts, not measured rates. Asteroid figures are robust because
they're derived from the geological impact record; climate-change and AI
estimates are model-dependent and contested.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "nasa_neo": dict(
        name="NASA Planetary Defense — Near-Earth Object impact risk",
        url="https://www.nasa.gov/planetarydefense/faq",
        publisher="NASA / JPL CNEOS",
        notes="Long-run asteroid/comet impact mortality from the geological record.",
    ),
    "who_climate": dict(
        name="WHO — Climate change and health (250k extra deaths/yr 2030-2050)",
        url="https://www.who.int/news-room/fact-sheets/detail/climate-change-and-health",
        publisher="World Health Organization",
        notes="Central estimate: ~250,000 climate-attributable deaths/yr 2030-2050.",
    ),
    "yellowstone": dict(
        name="USGS — Yellowstone Volcano Observatory",
        url="https://www.usgs.gov/observatories/yvo",
        publisher="US Geological Survey",
        notes="Background rate of caldera-forming supervolcano eruptions: ~1 per 100k yr.",
    ),
    "expert_survey": dict(
        name="AI Impacts / Metaculus — Expert surveys on existential risk",
        url="https://aiimpacts.org/2022-expert-survey-on-progress-in-ai/",
        publisher="AI Impacts / Metaculus aggregated forecasts",
        notes="Crowd / expert survey estimates of catastrophic-risk probabilities by 2100.",
    ),
}

# (source, slug, name, micromorts, exposure, region, year, tags, note, original)
ROWS = [
    ("nasa_neo", "asteroid-impact-per-year",
     "Asteroid / comet impact (per resident-year, long-run avg)",
     0.5, "per_year", None, 2024,
     ("future", "speculative", "natural"),
     "Long-run geological impact record: ~1 dinosaur-killer per 100M years, smaller "
     "Tunguska-class events more frequently. Averages to ~0.5 deaths per million per year.",
     "~0.5 per million per year"),
    ("nasa_neo", "asteroid-civilization-ender-century",
     "Asteroid civilization-ender event (lifetime risk, this century)",
     1.0, "lifetime", None, 2024,
     ("future", "speculative", "existential"),
     "Order-of-magnitude estimate: ~1 in a million chance of a >1km asteroid impact "
     "this century. Survival of such an event is itself uncertain.",
     "~1 in 1,000,000 this century"),
    ("yellowstone", "supervolcano-century",
     "Supervolcano eruption (per resident, this century)",
     10.0, "lifetime", None, 2024,
     ("future", "speculative", "natural"),
     "~1 in 100,000 chance of a caldera-forming eruption per year; if a Yellowstone-scale "
     "event occurs, projected hemispheric mortality of ~10% means ~10 µmt per resident-century "
     "on average.",
     "~1 in 100,000 per year"),
    ("who_climate", "climate-2030s-projected",
     "Climate change (projected, per resident-year, 2030-50)",
     31.0, "per_year", None, 2040,
     ("future", "climate"),
     "WHO central estimate: 250,000 additional deaths/year 2030-2050 (heat, malnutrition, "
     "malaria, diarrhoea) / 8B = ~31 per million per year. Critics call this a floor.",
     "~250,000 per year / 8B"),
    ("who_climate", "climate-tropical-2050-projected",
     "Climate change (tropical/heat-exposed resident, projected 2050)",
     500.0, "per_year", None, 2050,
     ("future", "climate"),
     "Heat-exposed tropical residents face an order-of-magnitude higher projected climate "
     "burden than the global average; ~500 µmt/year by mid-century (Climate Impact Lab).",
     "~50 per 100k per year (projected)"),
    ("expert_survey", "ai-existential-this-century",
     "AI-driven existential catastrophe (per resident, this century)",
     50_000.0, "lifetime", None, 2100,
     ("future", "speculative", "existential", "low-confidence"),
     "Highly contested. Survey-of-experts central estimate: ~5% probability of an "
     "AI-caused existential catastrophe by 2100. Conditional on occurrence, ~100% mortality "
     "→ ~50,000 µmt lifetime expectation. Wide range of expert opinion (0.1% to 30%+).",
     "~5% probability by 2100"),
    ("expert_survey", "nuclear-war-this-century",
     "Nuclear war (per resident, this century, expert-estimated)",
     20_000.0, "lifetime", None, 2100,
     ("future", "speculative", "existential", "low-confidence"),
     "Metaculus / expert-survey central estimate: ~1-2% chance of a major nuclear war by 2100, "
     "with ~50% mortality conditional → ~10-20,000 µmt lifetime expectation. "
     "Highly uncertain; included as a reference for tail risks.",
     "~1-2% probability by 2100"),
]


def _touch(url: str) -> bool:
    try:
        fetch(url)
        return True
    except Exception:
        return False


def ingest(conn) -> int:
    today = dt.date.today().isoformat()
    src_ids: dict[str, int] = {}
    for k, meta in SOURCES.items():
        alive = _touch(meta["url"])
        src_ids[k] = upsert_source(
            conn,
            accessed_at=today if alive else None,
            **meta,
        )
    n = 0
    with transaction(conn):
        for src_key, slug, name, mm, exposure, region, year, tags, note, original in ROWS:
            risk_id = upsert_risk(
                conn,
                slug=f"future:{slug}",
                name=name,
                category="future",
                micromorts=mm,
                exposure=exposure,
                exposure_detail=note,
                region=region,
                year=year,
                source_id=src_ids[src_key],
                original_value=original,
                original_unit=exposure,
                confidence="low",
            )
            add_tags(conn, risk_id, list(tags))
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"future_risks: ingested {ingest(conn)} entries.")
