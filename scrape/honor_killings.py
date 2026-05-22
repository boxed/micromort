"""Honor killings — per woman per year, by region.

Highly under-reported; UNFPA/UN estimates are necessarily approximate. Most
events occur in South Asia, MENA, and diaspora communities; counts are
suppressed in official statistics because the crime is often classified as
suicide, accident, or domestic dispute.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "unfpa": dict(
        name="UNFPA — Honor killings global estimate (5,000+/year)",
        url="https://www.unfpa.org/resources/violence-against-women",
        publisher="United Nations Population Fund",
        notes="Long-running global estimate of ~5,000 honor killings/yr (likely undercount).",
    ),
    "hrcp_pakistan": dict(
        name="Human Rights Commission of Pakistan — annual reports",
        url="https://hrcp-web.org/",
        publisher="HRCP",
        notes="Pakistan-specific honor-killing counts, typically 500-1,000/yr documented.",
    ),
}

# (source, slug, name, micromorts/year, region, year, tags, note, original)
ROWS = [
    ("unfpa", "global-per-woman",
     "Honor killing (global, per woman per year)",
     1.3, "WORLD", 2024,
     ("violence", "gender", "demographic"),
     "~5,000 documented honor killings/year (UN estimate, considered low) / ~3.9B women.",
     "~5,000 / 3.9B women"),
    ("hrcp_pakistan", "pakistan-per-woman",
     "Honor killing (Pakistan, per woman per year)",
     16.0, "PK", 2024,
     ("violence", "gender", "demographic"),
     "~1,000 documented honor killings/year (HRCP, considered undercount) / ~62M women.",
     "~1,000 / 62M women"),
    ("unfpa", "south-asia-per-woman",
     "Honor killing (South Asia, per woman per year)",
     6.0, "South Asia", 2024,
     ("violence", "gender", "demographic"),
     "~5,000 honor-killings/yr in South Asia (UN estimate) / ~830M women in the region.",
     "~5,000 / ~830M women"),
    ("unfpa", "mena-per-woman",
     "Honor killing (Middle East / North Africa, per woman per year)",
     4.0, "MENA", 2024,
     ("violence", "gender", "demographic"),
     "Documented honor-killing rates in MENA roughly comparable to South Asia; ~500-1,000/yr "
     "across the region / ~250M women.",
     "~500-1,000 / 250M women"),
    ("unfpa", "global-femicide-2023",
     "Femicide / intimate-partner homicide (global, per woman per year)",
     22.0, "WORLD", 2023,
     ("violence", "gender", "demographic"),
     "Broader category: ~89,000 women killed by partners or family in 2023 (UNODC) / ~3.9B women — "
     "honor killings are a subset.",
     "~89,000 / 3.9B women"),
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
                slug=f"honor:{slug}",
                name=name,
                category="femicide",
                micromorts=mm,
                exposure="per_year",
                exposure_detail=note,
                region=region,
                year=year,
                source_id=src_ids[src_key],
                original_value=original,
                original_unit="deaths per million women per year",
                confidence="low",
            )
            add_tags(conn, risk_id, list(tags))
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"honor_killings: ingested {ingest(conn)} entries.")
