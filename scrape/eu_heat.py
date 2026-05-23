"""Heat-related deaths — Europe, UK, US.

Per-resident-per-year micromorts from heat. European country and EU-wide
figures come from the ISGlobal / Nature Medicine modelled excess-mortality
study covering summer 2024 (Jun-Sep, 654 regions in 32 countries). UK figure
is the UKHSA monitoring report (England, 4 heat episodes 2024). US figures
are CDC death-certificate counts plus a published modelled estimate that
corrects for under-coding.

Heat deaths happen overwhelmingly in summer, so summer totals are treated as
annual totals here.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "isglobal_2024": dict(
        name="ISGlobal / Nature Medicine — Heat-related mortality in Europe 2024",
        url="https://www.nature.com/articles/s41591-025-03954-7",
        publisher="Nature Medicine (Ballester et al., ISGlobal)",
        notes="Modelled excess mortality, 654 regions in 32 European countries, "
              "1 Jun – 30 Sep 2024.",
    ),
    "who_europe_heat": dict(
        name="WHO Europe — Heat claims more than 175,000 lives annually",
        url="https://www.who.int/europe/news/item/01-08-2024-statement--heat-claims-more-than-175-000-lives-annually-in-the-who-european-region--with-numbers-set-to-soar",
        publisher="WHO Regional Office for Europe",
        notes="WHO European Region (53 countries); 2000-2019 average.",
    ),
    "ukhsa_2024": dict(
        name="UK Health Security Agency — Heat mortality monitoring report, England 2024",
        url="https://www.gov.uk/government/statistics/heat-mortality-monitoring-report-england-2024/heat-mortality-monitoring-report-england-2024",
        publisher="UK Health Security Agency",
        notes="England only; 4 heat episodes in 2024.",
    ),
    "cdc_heat": dict(
        name="CDC — Heat-related deaths (US, death-certificate counts)",
        url="https://www.cdc.gov/nceh/features/extreme-heat/index.html",
        publisher="US CDC / NCHS",
        notes="Underlying-cause-of-death certificate counts; known to undercount.",
    ),
    "lee_modelled_us": dict(
        name="Lee et al. — Modelled US heat-related mortality (eClinicalMedicine 2024)",
        url="https://www.thelancet.com/journals/eclinm/article/PIIS2589-5370(24)00444-9/fulltext",
        publisher="The Lancet eClinicalMedicine",
        notes="Excess-mortality modelling; estimates ~11,000 US heat deaths in 2023.",
    ),
}

# (source_key, slug, name, deaths, population, region, year, tags, note)
ROWS = [
    # --- ISGlobal summer 2024, country breakdown ---------------------------
    ("isglobal_2024", "eu32-2024",
     "Heat (Europe, 32-country average, summer 2024)",
     62_775, 543_000_000, "EU-32", 2024,
     ("weather", "heat", "europe"),
     "62,775 modelled excess deaths Jun–Sep 2024 across 32 countries; "
     "8.1% below 2022 (~67,900) and 23.6% above 2023 (~50,800)."),
    ("isglobal_2024", "italy-2024",
     "Heat (Italy, summer 2024)",
     19_000, 58_900_000, "IT", 2024,
     ("weather", "heat", "europe"),
     "~19,000 modelled excess deaths — highest in Europe."),
    ("isglobal_2024", "spain-2024",
     "Heat (Spain, summer 2024)",
     6_743, 48_600_000, "ES", 2024,
     ("weather", "heat", "europe"),
     "6,743 modelled excess deaths."),
    ("isglobal_2024", "germany-2024",
     "Heat (Germany, summer 2024)",
     6_282, 83_400_000, "DE", 2024,
     ("weather", "heat", "europe"),
     "6,282 modelled excess deaths."),
    ("isglobal_2024", "greece-2024",
     "Heat (Greece, summer 2024)",
     6_000, 10_400_000, "GR", 2024,
     ("weather", "heat", "europe"),
     "~6,000 modelled excess deaths — highest per-capita rate in Europe."),
    ("isglobal_2024", "romania-2024",
     "Heat (Romania, summer 2024)",
     4_900, 19_100_000, "RO", 2024,
     ("weather", "heat", "europe"),
     "~4,900 modelled excess deaths."),
    ("isglobal_2024", "france-2024",
     "Heat (France, summer 2024)",
     2_451, 68_400_000, "FR", 2024,
     ("weather", "heat", "europe"),
     "2,451 modelled excess deaths."),

    # --- WHO European Region long-term baseline ----------------------------
    ("who_europe_heat", "who-europe-avg",
     "Heat (WHO European Region, 53-country annual avg)",
     175_000, 900_000_000, "WHO-EUR", 2019,
     ("weather", "heat", "europe", "baseline"),
     "~175,000 heat deaths/yr (WHO Europe, 2000-2019 avg, 53 countries)."),

    # --- UK / England (UKHSA monitoring report) ----------------------------
    ("ukhsa_2024", "england-2024",
     "Heat (England, 2024 monitored episodes)",
     1_311, 57_700_000, "GB-ENG", 2024,
     ("weather", "heat"),
     "1,311 heat-associated deaths across 4 episodes; 282 above prediction."),
    ("ukhsa_2024", "england-2022",
     "Heat (England, 2022 record summer)",
     2_985, 56_500_000, "GB-ENG", 2022,
     ("weather", "heat"),
     "2,985 deaths across 5 episodes — the 40°C summer."),

    # --- US comparison points ----------------------------------------------
    ("cdc_heat", "us-cdc-2023",
     "Heat (US, CDC death-certificate count 2023)",
     2_415, 334_900_000, "US", 2023,
     ("weather", "heat"),
     "Record CDC count; experts note this almost certainly undercounts."),
    ("cdc_heat", "us-cdc-2024",
     "Heat (US, CDC death-certificate count 2024)",
     2_394, 334_900_000, "US", 2024,
     ("weather", "heat"),
     "Slight decline from 2023's record."),
    ("lee_modelled_us", "us-modelled-2023",
     "Heat (US, modelled excess mortality 2023)",
     11_000, 334_900_000, "US", 2023,
     ("weather", "heat"),
     "~11,000 modelled US heat deaths 2023 (Lee et al.); 4-5x the CDC count."),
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
        for src_key, slug, name, deaths, pop, region, year, tags, note in ROWS:
            mm = 1_000_000 * deaths / pop
            risk_id = upsert_risk(
                conn,
                slug=f"heat:{slug}",
                name=name,
                category="weather",
                micromorts=mm,
                exposure="per_year",
                exposure_detail=note,
                region=region,
                year=year,
                source_id=src_ids[src_key],
                original_value=f"~{deaths:,} deaths/yr / {pop:,} pop",
                original_unit="deaths per year per population",
                confidence="medium",
            )
            add_tags(conn, risk_id, list(tags))
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"eu_heat: ingested {ingest(conn)} entries.")
