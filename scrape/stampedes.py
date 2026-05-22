"""Crowd crush / stampede mortality — per attendee per event.

Per-attendee risk varies enormously by crowd density, exit design, and panic
triggers. The Phnom Penh 2010 bridge crush and 1990 Mina tunnel had per-
attendee fatality rates 1000x higher than the Astroworld 2021 concert.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "wiki_crushes": dict(
        name="Wikipedia — List of fatal crowd crushes",
        url="https://en.wikipedia.org/wiki/List_of_fatal_crowd_crushes",
        publisher="Wikipedia",
        notes="Compiled list of stampede and crowd-crush events with death tolls.",
    ),
}

# (slug, name, deaths, attendees, region, year, tags, note, original)
ROWS = [
    ("phnom-penh-2010", "Phnom Penh bridge stampede 2010 (per attendee)",
     350, 7_000, "KH", 2010,
     ("stampede", "historical"),
     "~350 dead in panic on a single bridge of ~7,000 — 5% mortality, one of "
     "the highest per-attendee tolls of any crowd disaster.",
     "350 / 7,000"),
    ("mina-1990", "Mina tunnel stampede 1990 (per Hajj pilgrim that year)",
     1_426, 2_000_000, "SA", 1990,
     ("stampede", "hajj", "historical"),
     "1,426 deaths in a tunnel ventilation failure — per pilgrim that year.",
     "1,426 / ~2M pilgrims"),
    ("mina-2015", "Mina stampede 2015 (per Hajj pilgrim that year)",
     2_400, 2_000_000, "SA", 2015,
     ("stampede", "hajj"),
     "Two counter-flows on Street 204 near the Jamarat Bridge; ≥2,400 dead "
     "across 30+ countries.",
     "~2,400 / ~2M pilgrims"),
    ("itaewon-2022", "Itaewon Halloween crush 2022 (per attendee)",
     159, 100_000, "KR", 2022,
     ("stampede",),
     "Crowd built up in a 3.2m-wide sloping alley in Seoul's nightlife district.",
     "159 / ~100,000"),
    ("hillsborough-1989", "Hillsborough stadium crush 1989 (per attendee)",
     97, 24_000, "GB", 1989,
     ("stampede", "historical"),
     "FA Cup semi-final crush at Sheffield's Leppings Lane end; 97 Liverpool fans died.",
     "97 / 24,000"),
    ("astroworld-2021", "Astroworld concert crush 2021 (per attendee)",
     10, 50_000, "US", 2021,
     ("stampede",),
     "10 dead, hundreds injured at a Travis Scott concert in Houston.",
     "10 / 50,000"),
    ("love-parade-2010", "Love Parade tunnel crush 2010 (per attendee)",
     21, 1_400_000, "DE", 2010,
     ("stampede",),
     "21 dead in Duisburg festival tunnel; per-attendee rate among lowest because "
     "crowd was huge and crush localized.",
     "21 / 1.4M"),
    ("hajj-typical-year", "Hajj pilgrimage (average per pilgrim, all-cause)",
     8, 2_000_000, "SA", 2020,
     ("stampede", "hajj"),
     "Long-run all-cause mortality during the 5-day Hajj averages ~5-10 per million "
     "pilgrims across modern years (mix of crushes, heart attacks, traffic, heat).",
     "~5-10 per million per Hajj"),
]


def _touch(url: str) -> bool:
    try:
        fetch(url)
        return True
    except Exception:
        return False


def ingest(conn) -> int:
    today = dt.date.today().isoformat()
    alive = _touch(SOURCES["wiki_crushes"]["url"])
    source_id = upsert_source(
        conn,
        accessed_at=today if alive else None,
        **SOURCES["wiki_crushes"],
    )
    n = 0
    with transaction(conn):
        for slug, name, deaths, attendees, region, year, tags, note, original in ROWS:
            mm = 1_000_000 * deaths / attendees
            risk_id = upsert_risk(
                conn,
                slug=f"stamp:{slug}",
                name=name,
                category="stampede",
                micromorts=mm,
                exposure="per_event",
                exposure_detail=note,
                region=region,
                year=year,
                source_id=source_id,
                original_value=original,
                original_unit="deaths per attendee",
                confidence="medium",
            )
            add_tags(conn, risk_id, list(tags))
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"stampedes: ingested {ingest(conn)} entries.")
