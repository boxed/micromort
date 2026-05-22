"""Terrorism fatality rates — per resident per year.

Most years and most places, terrorism kills near-zero people; the long-run
averages here include the rare large-attack years. Israel and US figures
are widely cited as comparison points; global rate is from OWID/GTI.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "johnston_archive": dict(
        name="Johnston's Archive — Death rates from terrorism (US & Israel)",
        url="https://www.johnstonsarchive.net/terrorism/terror-rate.html",
        publisher="Johnston's Archive",
        notes="Annual terrorism deaths per million population, 1985-2013.",
    ),
    "cato_2025": dict(
        name="Cato — Politically Motivated Killers: 51 Years of Terrorist Murders on US Soil",
        url="https://www.cato.org/policy-analysis/politically-motivated-killers-51-years-terrorist-murders-us-soil-1975-2025",
        publisher="Cato Institute",
        notes="Long-run US terrorism murder risk: ~1 in 4 million per year.",
    ),
    "owid_terrorism": dict(
        name="Our World in Data — Death rate from terrorism",
        url="https://ourworldindata.org/grapher/terrorism-deaths",
        publisher="Our World in Data / GTD",
        notes="Country-year terrorism death counts; global ~30-40k/year recent years.",
    ),
}

# (source, slug, name, micromorts/year, region, year, tags, note, original)
ROWS = [
    ("johnston_archive", "us-1985-2013-avg",
     "Terrorism (US, 1985-2013 annual avg)",
     0.44, "US", 2013,
     ("terrorism",),
     "0.44 terrorism deaths per million US residents/year, 1985-2013 average — "
     "dominated by 9/11.",
     "0.44 per million per year"),
    ("cato_2025", "us-2025-long-run",
     "Terrorism (US, 1975-2025 long-run risk)",
     0.25, "US", 2025,
     ("terrorism",),
     "~1 in 4,000,000 annual probability of being killed in a US politically-motivated attack.",
     "1 in 4,000,000 per year"),
    ("johnston_archive", "us-2001-2002-peak",
     "Terrorism (US, 2001-2002 peak)",
     10.6, "US", 2002,
     ("terrorism", "historical"),
     "9/11 year: 10.6 deaths per million US residents (highest single year for the US).",
     "10.6 per million per year"),
    ("johnston_archive", "israel-1985-2013-avg",
     "Terrorism (Israel, 1985-2013 annual avg)",
     11.9, "IL", 2013,
     ("terrorism",),
     "27x the US rate over the same period.",
     "11.9 per million per year"),
    ("johnston_archive", "israel-2001-2002-peak",
     "Terrorism (Israel, 2001-2002 peak)",
     67.0, "IL", 2002,
     ("terrorism", "historical"),
     "Second Intifada peak; ~6x the long-run Israeli average.",
     "67 per million per year"),
    ("owid_terrorism", "world-recent-avg",
     "Terrorism (global, recent annual avg)",
     4.0, None, 2023,
     ("terrorism",),
     "~30,000-40,000 deaths/year globally / ~8B people ≈ 4-5 per million/year. "
     "Highly concentrated in conflict zones (Iraq, Syria, Afghanistan, Sahel).",
     "~4-5 per million per year"),
    ("owid_terrorism", "iraq-2014-peak",
     "Terrorism (Iraq, 2014 peak)",
     350.0, "IQ", 2014,
     ("terrorism", "historical"),
     "ISIS peak: ~13,000 terrorism deaths / ~36M pop ≈ 360 per million/year — one of the "
     "highest national rates ever recorded.",
     "~360 per million per year"),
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
                slug=f"terror:{slug}",
                name=name,
                category="terrorism",
                micromorts=mm,
                exposure="per_year",
                exposure_detail=note,
                region=region,
                year=year,
                source_id=src_ids[src_key],
                original_value=original,
                original_unit="deaths per million per year",
                confidence="medium",
            )
            add_tags(conn, risk_id, list(tags))
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"terrorism: ingested {ingest(conn)} entries.")
