"""Suicide mortality by country — per-year micromorts.

Source: WHO Global Health Estimates + Wikipedia 'List of countries by
suicide rate' (compiled from WHO data, most recent available year).

Note: These are baseline-type population averages, not "per attempt"
event probabilities.
"""
from __future__ import annotations

import datetime as dt

from micromort.convert import from_rate_per_100k
from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCE = dict(
    name="WHO Global Health Estimates — Suicide mortality by country",
    url="https://www.who.int/data/gho/data/themes/mental-health/suicide-rates",
    publisher="World Health Organization",
)
YEAR = 2022

# (slug, country, rate per 100k/yr)
# Age-standardised suicide mortality rate, both sexes, WHO Global Health
# Estimates (most recent year available). Values are population averages,
# not per-attempt probabilities.
ROWS = [
    ("world",          "World (average)",         9.1),
    # --- Highest rates ----------------------------------------------------
    ("lesotho",        "Lesotho",                72.4),
    ("guyana",         "Guyana",                 40.3),
    ("south-korea",    "South Korea",            28.6),
    ("kiribati",       "Kiribati",               28.3),
    ("micronesia",     "Micronesia (FSM)",       28.2),
    ("lithuania",      "Lithuania",              26.1),
    ("suriname",       "Suriname",               25.4),
    ("south-africa",   "South Africa",           23.5),
    ("russia",         "Russia",                 25.1),
    ("eswatini",       "Eswatini",               21.2),
    ("belarus",        "Belarus",                21.0),
    ("ukraine",        "Ukraine",                19.7),
    ("zimbabwe",       "Zimbabwe",               17.6),
    ("latvia",         "Latvia",                 17.3),
    ("hungary",        "Hungary",                17.0),
    # --- Mid-high rates ---------------------------------------------------
    ("japan",          "Japan",                  15.4),
    ("estonia",        "Estonia",                14.4),
    ("us",             "United States",          14.2),
    ("belgium",        "Belgium",                13.9),
    ("finland",        "Finland",                13.4),
    ("croatia",        "Croatia",                13.3),
    ("india",          "India",                  12.9),
    ("sweden",         "Sweden",                 12.4),
    ("germany",        "Germany",                12.3),
    ("france",         "France",                 12.3),
    ("new-zealand",    "New Zealand",            11.6),
    ("austria",        "Austria",                11.4),
    ("australia",      "Australia",              11.3),
    ("poland",         "Poland",                 11.3),
    ("iceland",        "Iceland",                10.9),
    ("netherlands",    "Netherlands",            10.6),
    ("czechia",        "Czechia",                10.4),
    ("canada",         "Canada",                 10.3),
    ("norway",         "Norway",                 10.1),
    # --- Mid rates --------------------------------------------------------
    ("switzerland",    "Switzerland",             9.5),
    ("denmark",        "Denmark",                 9.4),
    ("argentina",      "Argentina",               9.0),
    ("ireland",        "Ireland",                 8.9),
    ("uk",             "United Kingdom",          7.9),
    ("brazil",         "Brazil",                  7.4),
    ("portugal",       "Portugal",                7.2),
    ("china",          "China",                   6.7),
    ("spain",          "Spain",                   6.3),
    ("italy",          "Italy",                   5.9),
    ("israel",         "Israel",                  5.6),
    ("mexico",         "Mexico",                  5.4),
    ("greece",         "Greece",                  4.9),
    ("iran",           "Iran",                    4.1),
    # --- Lower rates ------------------------------------------------------
    ("philippines",    "Philippines",             3.7),
    ("saudi-arabia",   "Saudi Arabia",            3.7),
    ("egypt",          "Egypt",                   2.5),
    ("turkey",         "Turkey",                  2.3),
    ("indonesia",      "Indonesia",               2.0),
    ("jordan",         "Jordan",                  1.7),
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
        for suffix, country, rate in ROWS:
            risk_id = upsert_risk(
                conn,
                slug=f"who-suicide:{suffix}-{YEAR}",
                name=f"Suicide — {country} ({YEAR})",
                category="suicide",
                micromorts=from_rate_per_100k(rate),
                exposure="per_year",
                exposure_detail="Population-average suicide rate per 100k per year",
                region=country,
                year=YEAR,
                source_id=source_id,
                original_value=f"{rate}/100,000/year",
                original_unit="suicides per 100k per year",
                confidence="high",
            )
            add_tags(conn, risk_id, ["suicide", "violence", "country"])
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"WHO suicide: ingested {ingest(conn)} entries.")
