"""Sports fatality / SCD risks not already covered by other modules.

Covers: soccer/association football, amateur & modern-pro boxing, NCAA &
high-school American football, NCAA basketball, rugby union catastrophic
injury, and overall marathon mortality (vs the cardiac-only marathon rows
already in `scrape/cardiac.py`).

Avoids duplicating existing rows:
- `combat:boxing-pro-fight`, `combat:nfl-career-cte-lifetime` (combat module)
- `cardiac:marathon-*` (cardiac module)
- `xtr:free-diving` (extreme_more module)
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "fifa_sdr": dict(
        name="FIFA Sudden Death Registry (FIFA-SDR), 2014-2018",
        url="https://pubmed.ncbi.nlm.nih.gov/33199361/",
        publisher="FIFA F-MARC / Br J Sports Med",
        notes="Prospective worldwide registry; 617 SCDs in football 2014-2018.",
    ),
    "harmon_ncaa": dict(
        name="Harmon et al. — SCD in NCAA Athletes: A 20-Year Study (Circulation 2023)",
        url="https://www.ahajournals.org/doi/10.1161/CIRCULATIONAHA.123.065908",
        publisher="Circulation / AHA",
        notes="20-year cohort of NCAA athletes; SCD incidence by sport / division.",
    ),
    "nccsir_football": dict(
        name="NCCSIR — Annual Survey of Catastrophic Football Injuries 1977-2024",
        url="https://nccsir.unc.edu/wp-content/uploads/sites/5614/2024/10/Annual-Football-Catastrophic-2024-FINAL-WEB-1.pdf",
        publisher="UNC National Center for Catastrophic Sport Injury Research",
        notes="Direct + indirect football fatalities, HS and college.",
    ),
    "boxing_neurotrauma": dict(
        name="Neurotrauma in professional and amateur boxing (2024 review)",
        url="https://pmc.ncbi.nlm.nih.gov/articles/PMC10951782/",
        publisher="Journal of Neurotrauma / PMC",
        notes="Synthesizes per-1000-boxer-year fatality rates for pro vs amateur.",
    ),
    "rugby_quarrie": dict(
        name="Quarrie et al. — Catastrophic injury in rugby union (BJSM 2007)",
        url="https://pubmed.ncbi.nlm.nih.gov/19026015/",
        publisher="British Journal of Sports Medicine",
        notes="NZ catastrophic-injury rate per 100,000 player-years.",
    ),
    "rugby_berry": dict(
        name="Berry et al. — Acute spinal cord injuries in Australian rugby",
        url="https://pubmed.ncbi.nlm.nih.gov/16306517/",
        publisher="Medical Journal of Australia",
        notes="Australian permanent acute spinal-cord injury rate.",
    ),
    "racer_2024": dict(
        name="Kim et al. — Cardiac arrest during long-distance running races 2010-23 (RACER update)",
        url="https://pmc.ncbi.nlm.nih.gov/articles/PMC11955904/",
        publisher="JAMA / RACER Registry",
        notes="29.8M finishers 2010-2023; 176 cardiac arrests, 59 deaths.",
    ),
    "racer_original": dict(
        name="Kim et al. — Cardiac arrest during long-distance running races (NEJM 2012)",
        url="https://www.nejm.org/doi/full/10.1056/NEJMoa1106468",
        publisher="New England Journal of Medicine",
        notes="Original RACER registry, 2000-2010.",
    ),
}

# (source_key, slug, name, micromorts, exposure, region, year, tags, note, original)
ROWS = [
    # --- Soccer / association football -------------------------------------
    ("fifa_sdr", "soccer-pro-scd-year",
     "Soccer (professional player, sudden cardiac death per year)",
     10.4, "per_year", None, 2018,
     ("sport", "soccer", "cardiac"),
     "FIFA-SDR: 1.04 SCDs per 100,000 player-years in modern professional "
     "soccer. 95% of the 617 football SCDs in the registry were amateurs — "
     "the burden is overwhelmingly outside the pro game.",
     "1.04 per 100,000 player-years"),

    # --- NCAA athletes (Harmon 20-year study) ------------------------------
    ("harmon_ncaa", "ncaa-all-scd-year",
     "NCAA athlete (any sport, sudden cardiac death per year)",
     15.7, "per_year", "US", 2022,
     ("sport", "college", "cardiac"),
     "20-year mean: 1 SCD per 63,682 athlete-years across all NCAA sports.",
     "1 in 63,682 athlete-years"),
    ("harmon_ncaa", "ncaa-football-scd-year",
     "NCAA football (sudden cardiac death per player-year)",
     31.5, "per_year", "US", 2022,
     ("sport", "american-football", "college", "cardiac"),
     "1 SCD per 31,743 NCAA football player-years.",
     "1 in 31,743 player-years"),
    ("harmon_ncaa", "ncaa-basketball-scd-year",
     "NCAA basketball (sudden cardiac death per player-year)",
     52.2, "per_year", "US", 2022,
     ("sport", "basketball", "college", "cardiac"),
     "1 SCD per 19,164 NCAA basketball player-years — highest rate by sport.",
     "1 in 19,164 player-years"),
    ("harmon_ncaa", "ncaa-d1-mbb-scd-career",
     "NCAA Division I men's basketball (sudden cardiac death over 4-year career)",
     500.0, "lifetime", "US", 2022,
     ("sport", "basketball", "college", "cardiac"),
     "1 SCD in ~2,000 D-I male basketball players over a 4-year career — "
     "highest of any sport / division / sex combination in Harmon 2023.",
     "1 in 2,000 over 4-year career"),

    # --- High-school American football (NCCSIR) ----------------------------
    ("nccsir_football", "hs-football-year",
     "High-school American football (any fatality per player-year)",
     11.1, "per_year", "US", 2010,
     ("sport", "american-football", "school"),
     "~12.2 fatalities/yr ÷ 1.1M HS participants = 1.1 per 100,000.",
     "1.1 per 100,000 participants/yr"),
    ("nccsir_football", "hs-football-direct-year",
     "High-school American football (direct/traumatic fatality per player-year)",
     3.0, "per_year", "US", 2010,
     ("sport", "american-football", "school"),
     "~4.0 direct fatalities/yr (head/spine trauma).",
     "0.3 per 100,000 participants/yr"),
    ("nccsir_football", "hs-football-indirect-year",
     "High-school American football (indirect fatality: cardiac/heat per player-year)",
     7.0, "per_year", "US", 2010,
     ("sport", "american-football", "school", "heat"),
     "~8.2 indirect fatalities/yr (cardiac, exertional heat, sickle-cell).",
     "0.7 per 100,000 participants/yr"),

    # --- Boxing (amateur + historical pro) ---------------------------------
    ("boxing_neurotrauma", "boxing-amateur-year",
     "Amateur boxing (fatality per boxer-year)",
     18.0, "per_year", None, 2024,
     ("sport", "boxing", "combat"),
     "Amateur (AIBA/USA Boxing): 0.018 deaths per 1,000 athlete-years; "
     "headgear, short rounds, strict medicals.",
     "0.018 per 1,000 boxer-years"),
    ("boxing_neurotrauma", "boxing-pro-year",
     "Professional boxing (fatality per boxer-year, modern)",
     120.0, "per_year", None, 2024,
     ("sport", "boxing", "combat"),
     "0.12 deaths per 1,000 pro boxer-years (modern); ~6.7x higher than amateurs.",
     "0.12 per 1,000 boxer-years"),
    ("boxing_neurotrauma", "boxing-pro-1980s-year",
     "Professional boxing (fatality per boxer-year, 1980s)",
     270.0, "per_year", None, 1985,
     ("sport", "boxing", "combat", "historical"),
     "0.27 per 1,000 boxer-years in the 1980s — rate has more than halved since.",
     "0.27 per 1,000 boxer-years"),

    # --- Rugby union catastrophic injury -----------------------------------
    ("rugby_quarrie", "rugby-union-nz-catastrophic-year",
     "Rugby union (NZ, catastrophic injury per player-year)",
     42.0, "per_year", "NZ", 2007,
     ("sport", "rugby"),
     "4.2 catastrophic injuries (death / permanent disability) per 100,000 "
     "player-years in New Zealand rugby union.",
     "4.2 per 100,000 player-years"),
    ("rugby_berry", "rugby-union-au-spinal-year",
     "Rugby union (Australia, permanent spinal-cord injury per player-year)",
     32.0, "per_year", "AU", 2005,
     ("sport", "rugby"),
     "3.2 permanent acute spinal-cord injuries per 100,000 players in "
     "Australia 1997-2002.",
     "3.2 per 100,000 player-years"),

    # --- Marathon overall mortality (not just cardiac) ---------------------
    ("racer_2024", "marathon-finisher-overall-mortality",
     "Marathon (overall mortality per finisher, 2010-23)",
     2.0, "per_event", "US", 2023,
     ("sport", "running", "endurance"),
     "59 deaths / 29.8 million finishers = 0.20 per 100,000 finishers — much "
     "lower than the 2000-2010 RACER cohort thanks to better on-course AED "
     "response.",
     "0.20 per 100,000 finishers"),
    ("racer_original", "marathon-finisher-mortality-2000s",
     "Marathon (overall mortality per finisher, 2000-09)",
     7.5, "per_event", "US", 2009,
     ("sport", "running", "endurance", "historical"),
     "0.75 deaths per 100,000 finishers in the original NEJM RACER study.",
     "0.75 per 100,000 finishers"),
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
                slug=f"sport:{slug}",
                name=name,
                category="martial arts" if "combat" in tags else "sports",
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
    print(f"sports_extra: ingested {ingest(conn)} entries.")
