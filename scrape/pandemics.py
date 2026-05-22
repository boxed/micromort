"""Pandemic mortality rates — per resident across the pandemic.

COVID rows use WHO/Our-World-in-Data excess-mortality estimates rather than
reported deaths (often 2-3x higher). The 1918 Spanish flu reference row is
already in `scrape/historical_disasters.py` (`hist:spanish-flu-1918-19`).
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "who_excess": dict(
        name="WHO — Global excess deaths associated with COVID-19, 2020-21",
        url="https://www.who.int/news/item/05-05-2022-14.9-million-excess-deaths-were-associated-with-the-covid-19-pandemic-in-2020-and-2021",
        publisher="World Health Organization",
        notes="14.9M global excess deaths Jan 2020-Dec 2021; country breakdown by /100k.",
    ),
    "owid_covid": dict(
        name="Our World in Data — Excess mortality during COVID-19",
        url="https://ourworldindata.org/excess-mortality-covid",
        publisher="Our World in Data",
        notes="Country-level excess-mortality time series, updated through 2024.",
    ),
    "unaids": dict(
        name="UNAIDS — Global AIDS deaths over time",
        url="https://www.unaids.org/en/resources/fact-sheet",
        publisher="UNAIDS",
        notes="Peak ~2.0M AIDS deaths/year in 2004 globally.",
    ),
}

# (source, slug, name, micromorts, exposure, region, year, tags, note, original)
ROWS = [
    ("who_excess", "covid-world-2020-21",
     "COVID-19 pandemic (global excess mortality, 2020-21)",
     1_910.0, "lifetime", None, 2021,
     ("pandemic", "covid"),
     "14.9M excess deaths / 7.8B people over 2 years ≈ 955 µmt/yr, ~1,910 µmt across the period.",
     "14.9M / 7.8B over 2 years"),
    ("who_excess", "covid-us-2020-21",
     "COVID-19 pandemic (US, excess mortality 2020-21)",
     1_920.0, "lifetime", "US", 2021,
     ("pandemic", "covid"),
     "~640,000 US excess deaths by June 2021 / 333M pop. Higher than reported COVID death count "
     "by ~25-30%.",
     "640,000 / 333M"),
    ("who_excess", "covid-peru-2020-21",
     "COVID-19 pandemic (Peru, highest national excess mortality)",
     5_900.0, "lifetime", "PE", 2021,
     ("pandemic", "covid"),
     "590 excess deaths per 100,000 — highest national rate in WHO estimates.",
     "590 per 100,000"),
    ("who_excess", "covid-bulgaria-2020-21",
     "COVID-19 pandemic (Bulgaria, 2nd-highest excess mortality)",
     4_600.0, "lifetime", "BG", 2021,
     ("pandemic", "covid"),
     "460 excess deaths per 100,000 — second-highest among countries with reliable data.",
     "460 per 100,000"),
    ("who_excess", "covid-mexico-2020-21",
     "COVID-19 pandemic (Mexico, excess mortality 2020-21)",
     3_600.0, "lifetime", "MX", 2021,
     ("pandemic", "covid"),
     "360 excess deaths per 100,000.",
     "360 per 100,000"),
    ("who_excess", "covid-russia-2020-21",
     "COVID-19 pandemic (Russia, excess mortality 2020-21)",
     3_400.0, "lifetime", "RU", 2021,
     ("pandemic", "covid"),
     "~500k excess deaths / 145M ≈ 340 per 100,000.",
     "~500,000 / 145M"),
    ("who_excess", "covid-brazil-2020-21",
     "COVID-19 pandemic (Brazil, excess mortality 2020-21)",
     2_400.0, "lifetime", "BR", 2021,
     ("pandemic", "covid"),
     "~500k excess deaths / ~213M.",
     "~500,000 / 213M"),
    ("who_excess", "covid-india-2020-21",
     "COVID-19 pandemic (India, excess mortality 2020-21)",
     3_200.0, "lifetime", "IN", 2021,
     ("pandemic", "covid"),
     "~4.7M excess deaths / 1.4B (WHO estimate, ~10x India's official count).",
     "~4.7M / 1.4B"),

    ("unaids", "aids-world-2004-peak",
     "HIV/AIDS pandemic (global peak, ~2004)",
     310.0, "per_year", None, 2004,
     ("pandemic", "hiv", "historical"),
     "~2.0M AIDS deaths/year in 2004 / 6.4B = ~310 per million per year at peak.",
     "~2.0M / 6.4B at peak"),
    ("unaids", "aids-southern-africa-2005-peak",
     "HIV/AIDS (Southern Africa, mid-2000s peak)",
     15_000.0, "per_year", "ZA", 2005,
     ("pandemic", "hiv", "historical"),
     "Roughly 1.5% adult mortality/yr at the peak in worst-affected Southern African countries.",
     "~1.5% per year"),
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
                slug=f"pand:{slug}",
                name=name,
                category="pandemic",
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
    print(f"pandemics: ingested {ingest(conn)} entries.")
