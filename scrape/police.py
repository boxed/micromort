"""Police use-of-force and civilian deaths during encounters.

Per-resident annual rates dominated by US data. Mapping Police Violence
publishes the most-complete US figures; the UK and Germany are included
as low-rate comparators.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "mpv": dict(
        name="Mapping Police Violence — annual fatal-shooting database",
        url="https://mappingpoliceviolence.org/",
        publisher="Mapping Police Violence",
        notes="US police killings; race-disaggregated annual counts.",
    ),
    "wapo": dict(
        name="Washington Post — Police shootings database 2015-2024",
        url="https://www.washingtonpost.com/graphics/investigations/police-shootings-database/",
        publisher="The Washington Post",
        notes="Fatal police shootings only (subset of all police killings).",
    ),
    "uk_iopc": dict(
        name="UK IOPC — Annual deaths during or following police contact",
        url="https://www.policeconduct.gov.uk/research-and-learning/statistics/deaths-during-or-following-police-contact",
        publisher="UK Independent Office for Police Conduct",
        notes="UK police-contact deaths; police shootings extremely rare.",
    ),
}

# (source, slug, name, micromorts/year, region, year, tags, note, original)
ROWS = [
    ("mpv", "us-all-2024",
     "Police killing (US, per resident per year, 2024)",
     3.8, "US", 2024,
     ("police",),
     "1,270 police killings in 2024 / 333M ≈ 3.8 per million/year.",
     "1,270 / 333M"),
    ("mpv", "us-black-2024",
     "Police killing (US Black resident, per year)",
     7.6, "US", 2024,
     ("police", "demographic"),
     "Black Americans killed by police at ~2x the overall rate per resident; ~24% of "
     "victims, 12% of population.",
     "~7.6 per million Black residents/year"),
    ("mpv", "us-white-2024",
     "Police killing (US White resident, per year)",
     2.6, "US", 2024,
     ("police", "demographic"),
     "Lower than the all-resident rate.",
     "~2.6 per million White residents/year"),
    ("wapo", "us-shot-only-2024",
     "Police shooting fatality (US, per resident per year, 2024)",
     3.0, "US", 2024,
     ("police", "firearms"),
     "~1,000 fatal police shootings/year / 333M. Excludes non-shooting deaths "
     "(asphyxiation, taser, vehicle).",
     "~1,000 / 333M"),
    ("uk_iopc", "uk-2023",
     "Police-contact death (UK, per resident per year)",
     0.4, "GB", 2023,
     ("police",),
     "~25 deaths in or following police contact / 67M; police shootings extremely rare "
     "(typically 0-3/year in the UK).",
     "~25 / 67M"),
    ("mpv", "germany-2023",
     "Police killing (Germany, per resident per year)",
     0.13, "DE", 2023,
     ("police",),
     "~11 fatal police shootings/year / 83M.",
     "~11 / 83M"),
    ("uk_iopc", "us-per-encounter-modelled",
     "Police encounter (US, per stop/encounter)",
     0.025, "US", 2023,
     ("police",),
     "~1,000 fatalities across an estimated ~40 million annual police-civilian encounters.",
     "~1,000 / ~40 million encounters"),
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
            exposure = "per_event" if "encounter" in slug else "per_year"
            risk_id = upsert_risk(
                conn,
                slug=f"pol:{slug}",
                name=name,
                category="police",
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
    print(f"police: ingested {ingest(conn)} entries.")
