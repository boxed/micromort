"""Drowning fatality rates by region, age, and setting.

US figures come from CDC; global figures from WHO. Children aged 1-4 are
the highest-risk age group worldwide. The existing `hazards:drowning-us`
row in `cdc_hazards.py` (US all-ages, 13.1 µmt/yr) is already in this
category via tag-based routing.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "cdc_drowning": dict(
        name="CDC — Drowning Prevention Vital Signs / MMWR 2024",
        url="https://www.cdc.gov/mmwr/volumes/73/wr/mm7320e1.htm",
        publisher="US CDC / MMWR",
        notes="US drowning rates 2019-2023 by age and setting.",
    ),
    "who_drowning_2024": dict(
        name="WHO — Global Status Report on Drowning Prevention 2024",
        url="https://www.who.int/news/item/13-12-2024-drowning-deaths-decline-globally-but-the-most-vulnerable-remain-at-risk",
        publisher="World Health Organization",
        notes="~300,000 drowning deaths globally in 2021; 92% in LMICs.",
    ),
    "cdc_under5": dict(
        name="CDC NCHS Data Brief 413 — Unintentional Drowning Deaths Among Children 0-17",
        url="https://www.cdc.gov/nchs/products/databriefs/db413.htm",
        publisher="US CDC / NCHS",
        notes="Drowning by age and setting for US children, 2018-2019.",
    ),
}

# (source, slug, name, micromorts/year, region, year, tags, note, original)
ROWS = [
    ("cdc_drowning", "us-all-ages-2020-22",
     "Drowning (US all ages, 2020-22 average)",
     14.0, "US", 2022,
     ("drowning", "water"),
     "~4,500 unintentional drowning deaths/year / 333M = 14 per million per year. "
     "About 500 more deaths/yr than the pre-pandemic baseline.",
     "1.4 per 100,000 per year"),
    ("cdc_under5", "us-children-1-4",
     "Drowning (US children age 1-4, per child-year)",
     24.0, "US", 2019,
     ("drowning", "water", "pediatric"),
     "2.4 per 100,000 — leading cause of death in this age group.",
     "2.4 per 100,000 per year"),
    ("cdc_under5", "us-infants-under-1",
     "Drowning (US infants under 1, per infant-year)",
     6.0, "US", 2019,
     ("drowning", "water", "pediatric"),
     "Most infant drowning happens in bathtubs (75%).",
     "0.6 per 100,000 per year"),
    ("cdc_drowning", "us-men-65plus",
     "Drowning (US men 65+, per man-year)",
     27.0, "US", 2022,
     ("drowning", "water", "demographic"),
     "Elderly men are the second-highest-risk US group (after small children); often "
     "involves alcohol and pre-existing conditions while swimming or boating.",
     "~2.7 per 100,000 per year"),
    ("who_drowning_2024", "world-2021",
     "Drowning (world average, 2021)",
     38.0, "WORLD", 2021,
     ("drowning", "water"),
     "300,000+ deaths in 2021 / 7.9B = 3.8 per 100,000 per year. ~92% in low- and "
     "middle-income countries.",
     "3.8 per 100,000 per year"),
    ("who_drowning_2024", "world-children-0-4",
     "Drowning (world children age 0-4, per child-year)",
     150.0, "WORLD", 2021,
     ("drowning", "water", "pediatric"),
     "Highest age-specific drowning rate globally; ~25% of all drowning deaths are "
     "children under 5.",
     "~15 per 100,000 per year"),
    ("who_drowning_2024", "africa-2021",
     "Drowning (WHO African Region, 2021)",
     80.0, "WHO-AFR", 2021,
     ("drowning", "water"),
     "African Region has the highest drowning rate by WHO region — ~8 per 100,000.",
     "~8 per 100,000 per year"),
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
        for src_key, slug, name, mm, region, year, tags, note, original in ROWS:
            risk_id = upsert_risk(
                conn,
                slug=f"drown:{slug}",
                name=name,
                category="drowning",
                micromorts=mm,
                exposure="per_year",
                exposure_detail=note,
                region=region,
                year=year,
                source_id=src_ids[src_key],
                original_value=original,
                original_unit="deaths per 100k per year",
                confidence="medium",
            )
            add_tags(conn, risk_id, list(tags))
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"drowning: ingested {ingest(conn)} entries.")
