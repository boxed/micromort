"""Police officers killed in the line of duty — per-officer-year micromorts
by country.

The occupational danger *to* police of being murdered on duty, as opposed to
police.py (danger to civilians) and first_responders.py (US, all on-duty
deaths incl. accidents/illness). To stay comparable across countries the
metric here is the same everywhere: officers feloniously killed / murdered
on duty per 100k officers per year = (annual killings ÷ force strength).

Counting conventions still differ between countries (on-duty only vs. incl.
off-duty, felonious vs. all-cause), so per-row notes record the basis and
confidence is medium-to-low. Sources are national: SAPS annual reports,
StatCan, ONS, FBI LEOKA, the Australian National Police Memorial, French
interior-ministry figures.
"""
from __future__ import annotations

import datetime as dt

from micromort.convert import from_rate_per_100k
from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCE = dict(
    name="Police line-of-duty homicide rates — national police statistics (compiled)",
    url="https://en.wikipedia.org/wiki/List_of_countries_with_annual_rates_and_counts_for_killings_by_law_enforcement_officers",
    publisher="Various (SAPS, StatCan, ONS, FBI LEOKA, national memorials)",
    notes="Officers murdered on duty ÷ force strength; counting conventions vary by country.",
)

# (slug, country, region, rate per 100k officers/yr, year, confidence, note)
ROWS = [
    ("south-africa", "South Africa", "ZA", 18.9, 2022, "medium",
     "34 SAPS members murdered on duty (2022/23) ÷ ~179,600 officers; off-duty "
     "murders (often for service weapons) push the total much higher."),
    ("us", "United States", "US", 7.9, 2022, "medium",
     "~55 officers feloniously killed per year (FBI LEOKA long-run avg) ÷ "
     "~700,000 full-time sworn officers. Excludes accidents/illness (see the "
     "US all-on-duty rate of ~14)."),
    ("canada", "Canada", "CA", 2.6, 2020, "medium",
     "~1.8 officers murdered per year (past-decade avg) ÷ ~70,000 sworn officers."),
    ("france", "France", "FR", 2.5, 2018, "low",
     "~6 officers killed per year (highly variable; terrorism spikes some years) "
     "÷ ~250,000 police nationale + gendarmes."),
    ("australia", "Australia", "AU", 0.6, 2020, "medium",
     "5 officers killed by armed offenders since 2010 (~0.4/yr) ÷ ~58,500 sworn officers."),
    ("uk", "United Kingdom", "GB", 0.4, 2020, "medium",
     "~0.5 officers killed by a criminal act per year ÷ ~140,000 officers "
     "(England & Wales); forces are largely unarmed."),
]


def _touch() -> bool:
    try:
        fetch(SOURCE["url"])
        return True
    except Exception:
        return False


def ingest(conn) -> int:
    alive = _touch()
    source_id = upsert_source(
        conn,
        accessed_at=dt.date.today().isoformat() if alive else None,
        **SOURCE,
    )
    n = 0
    with transaction(conn):
        for suffix, country, region, rate, year, confidence, note in ROWS:
            risk_id = upsert_risk(
                conn,
                slug=f"lod:police-officer-{suffix}-{year}",
                name=f"Police officer murdered on duty — {country} ({year})",
                category="occupation",
                micromorts=from_rate_per_100k(rate),
                exposure="per_year",
                exposure_detail=note,
                population=f"{country} sworn officers",
                region=region,
                year=year,
                source_id=source_id,
                original_value=f"{rate}/100,000 officers/year",
                original_unit="line-of-duty homicides per 100k officers per year",
                confidence=confidence,
            )
            add_tags(conn, risk_id, ["occupation", "police", "homicide", "country"])
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"police line-of-duty by country: ingested {ingest(conn)} entries.")
