"""Firearm homicide rates — per-resident-year micromorts by country.

"How dangerous is it to be shot dead in country X." Intentional firearm
homicides per 100k population per year, from UNODC national statistics
(latest year available per country; compiled in the Wikipedia firearm-death
table). Companion to unodc_homicide.py (all-method homicide) and
cdc_firearms.py (US, all intents).
"""
from __future__ import annotations

import datetime as dt

from micromort.convert import from_rate_per_100k
from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCE = dict(
    name="UNODC — firearm-related homicide rates by country",
    url="https://en.wikipedia.org/wiki/List_of_countries_by_firearm-related_death_rate",
    publisher="United Nations Office on Drugs and Crime",
    notes="Intentional firearm homicides per 100k; latest year per country.",
)

# (slug, country, rate per 100k, data year)
ROWS = [
    ("jamaica",      "Jamaica",          44.706, 2022),
    ("honduras",     "Honduras",         28.721, 2021),
    ("colombia",     "Colombia",         18.127, 2022),
    ("mexico",       "Mexico",           17.497, 2022),
    ("brazil",       "Brazil",           15.945, 2020),
    ("panama",       "Panama",           10.227, 2021),
    ("el-salvador",  "El Salvador",       4.782, 2022),
    ("us",           "United States",     4.054, 2020),
    ("guatemala",    "Guatemala",         3.436, 2021),
    ("argentina",    "Argentina",         2.305, 2022),
    ("new-zealand",  "New Zealand",       1.230, 2019),  # incl. Christchurch attack
    ("philippines",  "Philippines",       1.103, 2019),
    ("canada",       "Canada",            0.889, 2022),
    ("sweden",       "Sweden",            0.597, 2022),
    ("netherlands",  "Netherlands",       0.216, 2022),
    ("italy",        "Italy",             0.202, 2022),
    ("austria",      "Austria",           0.145, 2022),
    ("switzerland",  "Switzerland",       0.137, 2022),
    ("spain",        "Spain",             0.105, 2022),
    ("australia",    "Australia",         0.103, 2022),
    ("france",       "France",            0.100, 2017),
    ("finland",      "Finland",           0.091, 2019),
    ("germany",      "Germany",           0.065, 2020),
    ("uk",           "United Kingdom",    0.047, 2021),
    ("japan",        "Japan",             0.003, 2019),
    ("south-korea",  "South Korea",       0.000, 2021),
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
        for suffix, country, rate, year in ROWS:
            risk_id = upsert_risk(
                conn,
                slug=f"unodc:firearm-homicide-{suffix}-{year}",
                name=f"Firearm homicide — {country} ({year})",
                category="violence",
                micromorts=from_rate_per_100k(rate),
                exposure="per_year",
                exposure_detail="Intentional firearm homicides per 100k population per year",
                region=country,
                year=year,
                source_id=source_id,
                original_value=f"{rate}/100,000/year",
                original_unit="firearm homicides per 100k per year",
                confidence="high",
            )
            add_tags(conn, risk_id, ["firearms", "homicide", "violence", "country"])
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"firearm homicide by country: ingested {ingest(conn)} entries.")
