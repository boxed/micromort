"""Sun exposure / UV radiation → skin-cancer death risk (US).

Sunbathing and sun exposure kill mainly via melanoma. Non-melanoma skin
cancers (basal- and squamous-cell) are far more common but rarely fatal.
The CDC/WHO attribute ~90% of melanomas to ultraviolet exposure (sun +
indoor tanning), and IARC classifies UV-emitting tanning devices as a
Group 1 (definite) human carcinogen.

Mortality figures are SEER Cancer Stat Facts (melanoma) and ACS estimates;
relative-risk context for tanning beds is from the IARC 2006/2012 reviews.
"""
from __future__ import annotations

import datetime as dt

from micromort.convert import from_probability, from_rate_per_100k
from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCE = dict(
    name="SEER / ACS / IARC — melanoma & UV exposure",
    url="https://seer.cancer.gov/statfacts/html/melan.html",
    publisher="NCI SEER, American Cancer Society, WHO IARC",
    notes="Melanoma mortality from SEER Stat Facts; UV attribution ~90% (CDC); "
          "tanning-bed relative risks from IARC monograph 100D.",
)
YEAR = 2024

# (slug, name, micromorts, exposure, exposure_detail, population, original, unit, conf, desc, tags)
ROWS = [
    # --- Lifetime risk of dying from melanoma (SEER period life tables) ---
    (
        "melanoma-death-lifetime",
        "Melanoma death (lifetime, US)",
        from_probability(0.003),
        "lifetime", "Cumulative US lifetime probability of dying from melanoma",
        "US, both sexes", "0.3% lifetime mortality risk", "lifetime mortality probability",
        "high",
        "Roughly 1 in 330. About 90% of melanomas are attributed to UV exposure (sun + tanning).",
        ("cancer", "lifetime", "skin", "uv", "sun"),
    ),
    (
        "melanoma-death-lifetime-male",
        "Melanoma death (lifetime, US men)",
        from_probability(0.004),
        "lifetime", "Cumulative US lifetime probability of dying from melanoma",
        None, "0.4% lifetime mortality risk", "lifetime mortality probability",
        "high",
        "Men have higher melanoma mortality than women, largely from later detection.",
        ("cancer", "lifetime", "skin", "uv", "sun", "demographic"),
    ),
    (
        "melanoma-death-lifetime-female",
        "Melanoma death (lifetime, US women)",
        from_probability(0.002),
        "lifetime", "Cumulative US lifetime probability of dying from melanoma",
        None, "0.2% lifetime mortality risk", "lifetime mortality probability",
        "high",
        None,
        ("cancer", "lifetime", "skin", "uv", "sun", "demographic"),
    ),
    # --- Annual age-adjusted melanoma death rates (SEER 2017–2021) ---
    (
        "melanoma-death-annual",
        "Melanoma death (annual, US)",
        from_rate_per_100k(2.0),
        "per_year", "Age-adjusted US melanoma mortality",
        "US, age-adjusted (2000 std)", "2.0/100,000", "age-adjusted deaths per 100k per year",
        "high",
        "~8,000 US melanoma deaths per year on ~100,000 new diagnoses.",
        ("cancer", "skin", "uv", "sun"),
    ),
    (
        "melanoma-death-annual-male",
        "Melanoma death (annual, US men)",
        from_rate_per_100k(2.8),
        "per_year", "Age-adjusted US melanoma mortality, men",
        "US men, age-adjusted", "2.8/100,000", "age-adjusted deaths per 100k per year",
        "high",
        None,
        ("cancer", "skin", "uv", "sun", "demographic"),
    ),
    (
        "melanoma-death-annual-female",
        "Melanoma death (annual, US women)",
        from_rate_per_100k(1.4),
        "per_year", "Age-adjusted US melanoma mortality, women",
        "US women, age-adjusted", "1.4/100,000", "age-adjusted deaths per 100k per year",
        "high",
        None,
        ("cancer", "skin", "uv", "sun", "demographic"),
    ),
    # --- Non-melanoma skin cancer (basal/squamous): common, rarely lethal ---
    (
        "nmsc-death-annual",
        "Non-melanoma skin cancer death (annual, US)",
        from_rate_per_100k(0.6),
        "per_year", "Estimated US basal/squamous-cell skin-cancer mortality",
        "US, all ages", "~2,000 deaths/year", "deaths per year over US population",
        "low",
        "Basal- and squamous-cell cancers are the most common cancers overall (~5M cases/yr) "
        "but kill an estimated ~2,000 Americans annually, mostly from advanced squamous-cell.",
        ("cancer", "skin", "uv", "sun"),
    ),
    # --- Sun/UV-attributable share of melanoma death ---
    (
        "melanoma-death-uv-attributable",
        "Melanoma death from UV/sun (lifetime, US)",
        from_probability(0.003 * 0.90),
        "lifetime", "Lifetime melanoma death risk attributable to UV exposure (~90% share)",
        "US, both sexes", "~0.27% lifetime", "UV-attributable fraction of lifetime melanoma death",
        "medium",
        "CDC attributes ~90% of melanomas to UV. This is the avoidable portion of lifetime "
        "melanoma mortality — i.e. sun protection / avoiding tanning beds targets this slice.",
        ("cancer", "lifetime", "skin", "uv", "sun"),
    ),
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
        for (suffix, name, mm, exposure, detail, pop, orig_v, orig_u,
             conf, desc, tags) in ROWS:
            risk_id = upsert_risk(
                conn,
                slug=f"sun:{suffix}-us-{YEAR}",
                name=name,
                description=desc,
                category="cancer",
                micromorts=mm,
                exposure=exposure,
                exposure_detail=detail,
                population=pop,
                region="US",
                year=YEAR,
                source_id=source_id,
                original_value=orig_v,
                original_unit=orig_u,
                confidence=conf,
            )
            add_tags(conn, risk_id, list(tags))
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"sun exposure: ingested {ingest(conn)} entries.")
