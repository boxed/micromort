"""More sports: motor sport, bull riding, cheerleading, half marathon, NCAA lacrosse.

Motor-sport rates are computed per driver-race (one driver competing in one
event) using published death counts and approximate participant counts.
Rates have improved enormously over time, so era-specific rows are split out
where the difference is large.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "f1_fatalities": dict(
        name="Wikipedia — List of Formula One fatalities",
        url="https://en.wikipedia.org/wiki/List_of_Formula_One_fatalities",
        publisher="Wikipedia",
        notes="32 driver deaths during championship events since 1950.",
    ),
    "nascar_fatalities": dict(
        name="Wikipedia — List of NASCAR fatalities",
        url="https://en.wikipedia.org/wiki/List_of_NASCAR_fatalities",
        publisher="Wikipedia",
        notes="28 deaths since 1952; no Cup-Series death since Earnhardt in 2001.",
    ),
    "indycar_fatalities": dict(
        name="Flow Racers — IndyCar driver deaths analysis",
        url="https://flowracers.com/blog/f1-indycar-nascar-most-dangerous/",
        publisher="Flow Racers",
        notes="95 deaths since 1916 across ~1,300 IndyCar races.",
    ),
    "iomtt_fatalities": dict(
        name="Wikipedia — List of Isle of Man TT Mountain Course fatalities",
        url="https://en.wikipedia.org/wiki/List_of_Isle_of_Man_TT_Mountain_Course_fatalities",
        publisher="Wikipedia",
        notes="269 deaths since 1907 (TT + Manx GP); ~2.3 deaths/year.",
    ),
    "rodeo_2018": dict(
        name="Butterwick et al. — Analysis of 4 Years of Injury in Professional Rodeo",
        url="https://pubmed.ncbi.nlm.nih.gov/30169344/",
        publisher="Journal of Athletic Training",
        notes="Bull-riding injury and fatality density per ride / per year.",
    ),
    "nccsir_cheer": dict(
        name="NCCSIR — Catastrophic cheerleading injuries (US)",
        url="https://pmc.ncbi.nlm.nih.gov/articles/PMC6299346/",
        publisher="UNC NCCSIR / AJSM",
        notes="HS + college cheerleading catastrophic injury & fatality rates.",
    ),
    "racer_2024": dict(
        name="Kim et al. — Cardiac arrest during long-distance running races 2010-23",
        url="https://pmc.ncbi.nlm.nih.gov/articles/PMC11955904/",
        publisher="JAMA / RACER Registry",
        notes="29.8M finishers; half-marathon vs full-marathon mortality split.",
    ),
    "harmon_2015": dict(
        name="Harmon et al. — Incidence and frequency of SCD in NCAA athletes (2015)",
        url="https://www.ahajournals.org/doi/10.1161/circulationaha.115.015431",
        publisher="Circulation",
        notes="2004-2008 NCAA cohort, ~2M athlete-years.",
    ),
}

# (source_key, slug_prefix, slug, name, micromorts, exposure, region, year, tags, note, original)
ROWS = [
    # --- Motor sport: Formula 1 --------------------------------------------
    ("f1_fatalities", "motor", "f1-1950s-driver-race",
     "Formula 1 (1950s decade, per driver-race)",
     9400.0, "per_event", None, 1955,
     ("motorsport", "racing", "historical"),
     "~15 driver deaths in ~80 races × ~20 starters ≈ 9,400 µmt per driver-race "
     "in the 1950s — the deadliest era of F1.",
     "~15 deaths / 1,600 driver-races"),
    ("f1_fatalities", "motor", "f1-1970s-driver-race",
     "Formula 1 (1970s decade, per driver-race)",
     5000.0, "per_event", None, 1975,
     ("motorsport", "racing", "historical"),
     "~12 deaths in ~150 races × ~24 starters ≈ 3,300-5,000 µmt per driver-race; "
     "ladder of safety reforms began here.",
     "~12 deaths / ~3,000 driver-races"),
    ("f1_fatalities", "motor", "f1-modern-driver-race",
     "Formula 1 (modern era 2015-25, per driver-race)",
     250.0, "per_event", None, 2024,
     ("motorsport", "racing"),
     "1 race-day death (Bianchi 2014, succumbed 2015) in ~210 races × 20 ≈ "
     "240 µmt per driver-race; near-zero past decade.",
     "~1 death / ~4,200 driver-races"),

    # --- Motor sport: NASCAR Cup -------------------------------------------
    ("nascar_fatalities", "motor", "nascar-cup-historical-driver-race",
     "NASCAR Cup Series (1952-2025 average, per driver-race)",
     560.0, "per_event", "US", 2024,
     ("motorsport", "racing"),
     "28 deaths over ~2,600 races × ~40 starters ≈ 560 µmt per driver-race "
     "historical average.",
     "28 deaths / ~50,000 driver-races"),
    ("nascar_fatalities", "motor", "nascar-cup-modern-driver-race",
     "NASCAR Cup Series (post-Earnhardt 2001-25, per driver-race)",
     30.0, "per_event", "US", 2024,
     ("motorsport", "racing"),
     "0 Cup-Series deaths in ~860 races × 40 starters since 2001 — upper-bound "
     "estimate; rate is effectively zero in the SAFER-barrier era.",
     "0 deaths / ~34,000 driver-races (upper bound)"),

    # --- Motor sport: IndyCar ----------------------------------------------
    ("indycar_fatalities", "motor", "indycar-historical-driver-race",
     "IndyCar (1916-2025 average, per driver-race)",
     2900.0, "per_event", "US", 2024,
     ("motorsport", "racing"),
     "95 deaths over ~1,300 races × ~25 starters ≈ 2,900 µmt per driver-race; "
     "historically the deadliest of the three big open-wheel/stock-car series.",
     "95 deaths / ~32,500 driver-races"),

    # --- Motor sport: Isle of Man TT ---------------------------------------
    ("iomtt_fatalities", "motor", "iomtt-rider-event",
     "Isle of Man TT (per rider per event)",
     15500.0, "per_year", "IM", 2024,
     ("motorsport", "motorcycle", "racing"),
     "~2.3 deaths/yr ÷ ~150 active competitors ≈ 1.5% per rider per event. "
     "Among the deadliest mainstream sporting events on Earth.",
     "~2.3 deaths/yr per ~150 starters"),

    # --- Bull riding -------------------------------------------------------
    ("rodeo_2018", "sport", "bull-riding-ride",
     "Bull riding (per ride, professional rodeo)",
     20.0, "per_event", "US", 2018,
     ("sport", "rodeo", "extreme-sports"),
     "0.02 deaths per 1,000 rides on the pro circuit — comparable to MMA/UFC per bout.",
     "0.02 per 1,000 rides"),
    ("rodeo_2018", "sport", "bull-riding-year",
     "Bull riding (per professional, per year)",
     50.0, "per_year", "US", 2018,
     ("sport", "rodeo", "extreme-sports"),
     "Mortality 4.05-7.29 per 100,000 participant-exposures; ~1-2 deaths/year "
     "on the pro and semi-pro circuits.",
     "~5 per 100,000 participants"),

    # --- Cheerleading ------------------------------------------------------
    ("nccsir_cheer", "sport", "cheerleading-participation",
     "Cheerleading (per participation, high-school + collegiate)",
     1.1, "per_event", "US", 2014,
     ("sport", "school", "cheerleading"),
     "0.11 fatalities per 100,000 participations (NCCSIR). Catastrophic injury "
     "rate fell ~74% after the 2006-07 ban on hard-surface basket tosses.",
     "0.11 per 100,000 participations"),

    # --- Half marathon -----------------------------------------------------
    ("racer_2024", "sport", "half-marathon-finisher-mortality",
     "Half marathon (overall mortality per finisher, 2010-23)",
     4.7, "per_event", "US", 2023,
     ("sport", "running", "endurance"),
     "0.47 deaths per 100,000 half-marathon finishers — about 2x the recent "
     "full-marathon rate but well below pre-AED-era figures.",
     "0.47 per 100,000 finishers"),

    # --- NCAA lacrosse SCD -------------------------------------------------
    ("harmon_2015", "sport", "ncaa-lacrosse-scd-year",
     "NCAA lacrosse (sudden cardiac death per player-year)",
     42.8, "per_year", "US", 2015,
     ("sport", "lacrosse", "college", "cardiac"),
     "1 SCD per 23,357 NCAA lacrosse athlete-years (Harmon 2015 cohort) — "
     "higher than football, lower than basketball.",
     "1 in 23,357 athlete-years"),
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
        for src_key, prefix, slug, name, mm, exposure, region, year, tags, note, original in ROWS:
            risk_id = upsert_risk(
                conn,
                slug=f"{prefix}:{slug}",
                name=name,
                category="motor sport" if prefix == "motor" else "sports",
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
    print(f"sports_more: ingested {ingest(conn)} entries.")
