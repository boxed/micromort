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
    "intl": dict(
        name="Killings by law enforcement officers — international rates",
        url="https://en.wikipedia.org/wiki/List_of_countries_with_annual_rates_and_counts_for_killings_by_law_enforcement_officers",
        publisher="Various national sources (compiled)",
        notes="Per-resident annual rates from national bodies; latest year per country.",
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
    # International per-resident rates (killings by law enforcement). Original
    # figures published per 10 million; stored as micromorts/year (= /10).
    ("intl", "venezuela-2019",
     "Police killing (Venezuela, per resident per year)",
     183.0, "VE", 2019,
     ("police",),
     "~1,830 per 10M residents — among the highest recorded nationally.",
     "1,829.9 per 10M/year"),
    ("intl", "el-salvador-2017",
     "Police killing (El Salvador, per resident per year)",
     170.4, "SV", 2017,
     ("police",),
     "~1,704 per 10M residents.",
     "1,703.8 per 10M/year"),
    ("intl", "philippines-2016-2021",
     "Police killing (Philippines, per resident per year)",
     55.7, "PH", 2019,
     ("police",),
     "Elevated by the 2016–2021 anti-drug campaign; ~557 per 10M residents.",
     "556.5 per 10M/year"),
    ("intl", "brazil-2019",
     "Police killing (Brazil, per resident per year)",
     27.6, "BR", 2019,
     ("police",),
     "~276 per 10M residents.",
     "276.2 per 10M/year"),
    ("intl", "south-africa-2018",
     "Police killing (South Africa, per resident per year)",
     7.7, "ZA", 2018,
     ("police",),
     "~77 per 10M residents (deaths as a result of police action).",
     "76.9 per 10M/year"),
    ("intl", "colombia-2017",
     "Police killing (Colombia, per resident per year)",
     3.4, "CO", 2017,
     ("police",),
     "~34 per 10M residents.",
     "34.1 per 10M/year"),
    ("intl", "canada-2022",
     "Police killing (Canada, per resident per year)",
     1.86, "CA", 2022,
     ("police",),
     "~19 per 10M residents.",
     "18.6 per 10M/year"),
    ("intl", "netherlands-2016-2024",
     "Police killing (Netherlands, per resident per year)",
     0.78, "NL", 2020,
     ("police",),
     "~8 per 10M residents (2016–2024 average).",
     "7.8 per 10M/year"),
    ("intl", "australia-2020",
     "Police killing (Australia, per resident per year)",
     0.65, "AU", 2020,
     ("police",),
     "~7 per 10M residents.",
     "6.5 per 10M/year"),
    ("intl", "france-2021",
     "Police killing (France, per resident per year)",
     0.55, "FR", 2021,
     ("police",),
     "~6 per 10M residents.",
     "5.5 per 10M/year"),
    ("intl", "belgium-2021",
     "Police killing (Belgium, per resident per year)",
     0.43, "BE", 2021,
     ("police",),
     "~4 per 10M residents.",
     "4.3 per 10M/year"),
    ("intl", "new-zealand-2018",
     "Police killing (New Zealand, per resident per year)",
     0.21, "NZ", 2018,
     ("police",),
     "~2 per 10M residents.",
     "2.1 per 10M/year"),
    ("intl", "norway-2016",
     "Police killing (Norway, per resident per year)",
     0.19, "NO", 2016,
     ("police",),
     "~2 per 10M residents.",
     "1.9 per 10M/year"),
    ("intl", "finland-2018",
     "Police killing (Finland, per resident per year)",
     0.18, "FI", 2018,
     ("police",),
     "~2 per 10M residents.",
     "1.8 per 10M/year"),
    ("intl", "sweden-2019",
     "Police killing (Sweden, per resident per year)",
     0.10, "SE", 2019,
     ("police",),
     "~1 per 10M residents.",
     "1.0 per 10M/year"),
    ("intl", "japan-2018",
     "Police killing (Japan, per resident per year)",
     0.02, "JP", 2018,
     ("police",),
     "~0.2 per 10M residents — among the lowest recorded.",
     "0.2 per 10M/year"),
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
