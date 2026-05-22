"""Modern + historical war rates — per soldier-year of service.

Career rates are normalized to per year by dividing by typical tour or war
duration. Existing per-event combat rows in `scrape/historical_disasters.py`
(`hist:wwii-*`, `hist:civil-war-soldier`) are already categorised as 'war'.
This module adds WWI, Korea, Vietnam, and the Russo-Ukrainian war.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "ww1_casualties": dict(
        name="Wikipedia — World War I casualties",
        url="https://en.wikipedia.org/wiki/World_War_I_casualties",
        publisher="Wikipedia",
        notes="Mobilized strength and military death counts by belligerent.",
    ),
    "vietnam_dcas": dict(
        name="DCAS — US military casualties, Vietnam Conflict",
        url="https://dcas.dmdc.osd.mil/dcas/app/conflictCasualties/vietnam/vietnamSum",
        publisher="US DoD Defense Casualty Analysis System",
    ),
    "korea_dcas": dict(
        name="DCAS — US military casualties, Korean War",
        url="https://dcas.dmdc.osd.mil/dcas/app/conflictCasualties/korea/koreaSum",
        publisher="US DoD Defense Casualty Analysis System",
    ),
    "ru_ukr_casualties": dict(
        name="Casualties of the Russo-Ukrainian war (Wikipedia + Meduza/Mediazona)",
        url="https://en.wikipedia.org/wiki/Casualties_of_the_Russo-Ukrainian_War",
        publisher="Wikipedia / Meduza / Mediazona+BBC",
        notes="Modelled Russian military deaths; estimates vary widely by source.",
    ),
}

# (source, slug, name, micromorts, exposure, region, year, tags, note, original)
ROWS = [
    ("ww1_casualties", "ww1-british-soldier-career",
     "WWI British soldier (per mobilized, full war)",
     84_000.0, "lifetime", "GB", 1918,
     ("war", "historical"),
     "692,065 dead / 8,375,000 mobilized = 8.4% career mortality.",
     "8.4% / mobilised"),
    ("ww1_casualties", "ww1-french-soldier-career",
     "WWI French soldier (per mobilized, full war)",
     185_000.0, "lifetime", "FR", 1918,
     ("war", "historical"),
     "1,385,300 dead / ~7.5M mobilized = ~18.5% career mortality.",
     "18.5% / mobilised"),
    ("ww1_casualties", "ww1-german-soldier-career",
     "WWI German soldier (per mobilized, full war)",
     146_000.0, "lifetime", "DE", 1918,
     ("war", "historical"),
     "1,611,104 dead / 11M mobilized = ~14.6% career mortality.",
     "14.6% / mobilised"),
    ("ww1_casualties", "ww1-soldier-avg-career",
     "WWI soldier (average across all belligerents, full war)",
     140_000.0, "lifetime", None, 1918,
     ("war", "historical"),
     "~14% average soldier mortality across all belligerents.",
     "~14% / mobilised"),

    ("vietnam_dcas", "vietnam-us-soldier-deployment",
     "Vietnam War US soldier (per tour, ~1 year deployment)",
     22_400.0, "per_year", "US", 1968,
     ("war",),
     "58,220 US fatalities / 2,594,000 served in-country = 2.24% deployment-period mortality. "
     "Standard tour ≈ 12 months.",
     "58,220 / 2,594,000"),

    ("korea_dcas", "korea-us-soldier-deployment",
     "Korean War US soldier (per deployment, ~3-year war)",
     11_300.0, "per_year", "US", 1952,
     ("war",),
     "~34,000 US fatalities / ~1.8M served over 3-year war = ~1.9% career; ~1.1% per year of service.",
     "34,000 / 1.8M over 3 years"),

    ("ru_ukr_casualties", "russia-ukraine-soldier-2022-24",
     "Russia–Ukraine war: Russian soldier (per deployment-year)",
     50_000.0, "per_year", "RU", 2024,
     ("war",),
     "Mid-estimate: ~120,000 Russian military deaths through mid-2024 across ~3-5x rotating "
     "deployed force of ~150-300k front-line troops; per-deployment-year mortality ~5% (high uncertainty).",
     "~120,000 dead / ~150-300k deployed (modelled)"),

    ("ru_ukr_casualties", "ukraine-civilian-2022-24",
     "Russia–Ukraine war: Ukrainian civilian (per resident-year)",
     500.0, "per_year", "UA", 2023,
     ("war", "civilian"),
     "~12,500 verified civilian deaths (UN OHCHR) / ~38M pop / ~2 years ≈ 165/M/yr; broader excess "
     "mortality estimates put real figure 2-5x higher.",
     "~12,500 / 38M / 2yr"),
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
                slug=f"war:{slug}",
                name=name,
                category="war",
                micromorts=mm,
                exposure=exposure,
                exposure_detail=note,
                region=region,
                year=year,
                source_id=src_ids[src_key],
                original_value=original,
                original_unit=exposure,
                confidence="medium",
            )
            add_tags(conn, risk_id, list(tags))
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"wars: ingested {ingest(conn)} entries.")
