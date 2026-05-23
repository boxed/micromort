"""Martial-arts fatality rates.

Solid published rates come from a Japanese middle/high-school cohort study
covering 2005-2016 (Japan Sport Council insurance data). Judo and kendo
were the only martial arts in that cohort with enough deaths to compute a
per-athlete-year rate; karate and BJJ have only case reports in the
literature, no published rate.

Existing rows we don't duplicate:
- `combat:mma-fight`        (per sanctioned bout)
- `combat:ufc-fight`        (upper 95% bound, per UFC bout)
- `combat:boxing-pro-fight` (per fight)
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "japan_school_sports": dict(
        name="Yamasawa et al. — Epidemiology of sudden death in organized school sports in Japan",
        url="https://injepijournal.biomedcentral.com/articles/10.1186/s40621-021-00326-w",
        publisher="Injury Epidemiology (BioMed Central, 2021)",
        notes="Japan Sport Council insurance data 2005-2016, ~5M annual middle/high-school athlete-years.",
    ),
}

# (source_key, slug, name, micromorts, exposure, region, year, tags, note, original)
ROWS = [
    ("japan_school_sports", "judo-japan-school-year",
     "Judo (Japanese middle/high-school athlete, sudden death per year)",
     37.6, "per_year", "JP", 2016,
     ("sport", "judo", "martial-arts", "school"),
     "3.76 sudden deaths per 100,000 student athlete-years; ~10x the all-sport "
     "mean. Japanese school judo is unusually deadly compared to other countries "
     "(JJAVA: 118 child judo deaths in 30 years in Japan, near zero abroad).",
     "3.76 per 100,000 athlete-years"),
    ("japan_school_sports", "kendo-japan-school-year",
     "Kendo (Japanese middle/high-school athlete, sudden death per year)",
     5.0, "per_year", "JP", 2016,
     ("sport", "kendo", "martial-arts", "school"),
     "0.50 sudden deaths per 100,000 student athlete-years (Japan, 2005-2016).",
     "0.50 per 100,000 athlete-years"),
    ("japan_school_sports", "japan-school-sports-mean-year",
     "Japanese school sports (mean sudden death per athlete-year)",
     3.8, "per_year", "JP", 2016,
     ("sport", "school", "baseline"),
     "0.38 deaths per 100,000 athlete-years averaged across all organised "
     "middle/high-school sports in Japan — baseline for the sport-specific rows.",
     "0.38 per 100,000 athlete-years"),
    # Comparison rows from the same cohort (additional value vs the NZ/AU
    # rugby rows we already have in sports_extra.py).
    ("japan_school_sports", "rugby-japan-school-year",
     "Rugby (Japanese middle/high-school athlete, sudden death per year)",
     45.9, "per_year", "JP", 2016,
     ("sport", "rugby", "school"),
     "4.59 deaths per 100,000 student athlete-years — highest rate of any "
     "Japanese school sport in the cohort.",
     "4.59 per 100,000 athlete-years"),
    ("japan_school_sports", "baseball-japan-school-year",
     "Baseball (Japanese middle/high-school athlete, sudden death per year)",
     5.9, "per_year", "JP", 2016,
     ("sport", "baseball", "school"),
     "0.59 deaths per 100,000 student athlete-years.",
     "0.59 per 100,000 athlete-years"),
    ("japan_school_sports", "soccer-japan-school-year",
     "Soccer/futsal (Japanese middle/high-school athlete, sudden death per year)",
     4.0, "per_year", "JP", 2016,
     ("sport", "soccer", "school"),
     "0.40 deaths per 100,000 student athlete-years.",
     "0.40 per 100,000 athlete-years"),
    ("japan_school_sports", "basketball-japan-school-year",
     "Basketball (Japanese middle/high-school athlete, sudden death per year)",
     3.2, "per_year", "JP", 2016,
     ("sport", "basketball", "school"),
     "0.32 deaths per 100,000 student athlete-years.",
     "0.32 per 100,000 athlete-years"),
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
                slug=f"ma:{slug}",
                name=name,
                category="martial arts" if "martial-arts" in tags else "sports",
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
    print(f"martial_arts: ingested {ingest(conn)} entries.")
