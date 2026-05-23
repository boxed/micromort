"""Nuclear and radiation accident mortality.

These rows are widely cited but methodologically contested. Direct/acute
deaths are well-documented; long-run attributable cancer counts depend on
the linear no-threshold model and population averaging. Use with caution.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "who_chernobyl": dict(
        name="WHO — Health effects of the Chernobyl accident",
        url="https://www.who.int/docs/default-source/documents/publications/health-effects-of-the-chernobyl-accident.pdf",
        publisher="WHO / IAEA Chernobyl Forum",
        notes="2006 expert consensus: ~4,000 attributable deaths among most-exposed.",
    ),
    "wiki_chernobyl_deaths": dict(
        name="Wikipedia — Deaths due to the Chernobyl disaster",
        url="https://en.wikipedia.org/wiki/Deaths_due_to_the_Chernobyl_disaster",
        publisher="Wikipedia",
        notes="Compilation of direct and modelled long-run death estimates.",
    ),
    "rerf_lss": dict(
        name="RERF — Life Span Study of atomic bomb survivors (LSS)",
        url="https://www.rerf.or.jp/en/programs/research_activities_e/outline_e/proglss-en/",
        publisher="Radiation Effects Research Foundation",
        notes="120k-person cohort followed since 1950; 848 excess solid cancers 1958-1998.",
    ),
    "fukushima_review": dict(
        name="UNSCEAR / WHO — Fukushima health effects",
        url="https://www.unscear.org/unscear/en/areas-of-work/fukushima.html",
        publisher="UNSCEAR",
        notes="1 confirmed radiation death (worker); ~2,200 indirect evacuation-related deaths.",
    ),
}

# (source, slug, name, micromorts, exposure, region, year, tags, note, original)
ROWS = [
    # --- Chernobyl ---------------------------------------------------------
    ("wiki_chernobyl_deaths", "chernobyl-ars-onsite",
     "Chernobyl — onsite worker with acute radiation syndrome",
     209_000.0, "per_event", "UA", 1986,
     ("nuclear", "radiation", "acute"),
     "28 of 134 ARS cases died within months ≈ 21% mortality among those acutely exposed.",
     "28 / 134 ARS cases"),
    ("who_chernobyl", "chernobyl-liquidator-lifetime",
     "Chernobyl liquidator (per person, lifetime excess cancer death)",
     7_500.0, "lifetime", "UA", 1986,
     ("nuclear", "radiation", "occupation"),
     "WHO 2006: ~4,000 attributable cancer deaths expected among 530,000 liquidators "
     "+ 116,000 evacuees + 270,000 most-contaminated-area residents.",
     "~4,000 / ~530,000 liquidators"),
    ("who_chernobyl", "chernobyl-evacuee-lifetime",
     "Chernobyl evacuee (per person, lifetime excess cancer death)",
     5_000.0, "lifetime", "UA", 1986,
     ("nuclear", "radiation"),
     "Estimated ~5,000 µmt lifetime excess for the 116,000 evacuated from the 30km zone, "
     "based on WHO 2006 expert consensus.",
     "~600 / 116,000 (modelled)"),
    ("who_chernobyl", "chernobyl-contaminated-area-lifetime",
     "Chernobyl contaminated-area resident (per person, lifetime)",
     500.0, "lifetime", None, 1986,
     ("nuclear", "radiation"),
     "WHO: among the 5M people living in less-contaminated areas of Belarus/Russia/Ukraine, "
     "~5,000 excess deaths projected — about 1,000 µmt per person spread across them; "
     "we use 500 as the central estimate.",
     "~5,000 / 5M (modelled)"),

    # --- Fukushima ---------------------------------------------------------
    ("fukushima_review", "fukushima-worker-radiation",
     "Fukushima — plant worker (confirmed radiation death)",
     500.0, "lifetime", "JP", 2011,
     ("nuclear", "radiation", "occupation"),
     "1 confirmed lung-cancer death attributed to plant radiation exposure among "
     "~20,000 emergency workers ≈ 50 per million; with model-projected long-run risk ~500 µmt.",
     "1 confirmed / ~20,000 workers"),
    ("fukushima_review", "fukushima-evacuee-indirect",
     "Fukushima — evacuation-related mortality (per evacuee)",
     14_700.0, "lifetime", "JP", 2011,
     ("nuclear", "evacuation"),
     "~2,200 indirect deaths (stress, displaced elderly, suicide) among ~150,000 evacuees — "
     "vastly exceeds direct radiation toll.",
     "~2,200 / ~150,000 evacuees"),

    # --- Hiroshima / Nagasaki ---------------------------------------------
    ("rerf_lss", "hiroshima-nagasaki-survivor-lifetime",
     "Hiroshima/Nagasaki atomic-bomb survivor (excess solid cancer death, lifetime)",
     9_000.0, "lifetime", "JP", 1950,
     ("nuclear", "radiation", "historical"),
     "848 excess solid-cancer deaths attributed to radiation, 1958-1998, among ~94,000 "
     "exposed LSS cohort survivors ≈ 0.9% lifetime excess.",
     "848 / 94,000 cohort"),
    ("rerf_lss", "hiroshima-nagasaki-immediate",
     "Hiroshima + Nagasaki bombings (immediate deaths, exposed civilians)",
     500_000.0, "per_event", "JP", 1945,
     ("nuclear", "historical", "war"),
     "~150,000 (Hiroshima) + ~75,000 (Nagasaki) immediate + end-1945 deaths among ~450,000 "
     "exposed civilians — roughly 50% mortality among those in the cities at detonation.",
     "~225,000 / ~450,000 exposed"),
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
                slug=f"nuc:{slug}",
                name=name,
                category="nuclear",
                micromorts=mm,
                exposure=exposure,
                exposure_detail=note,
                region=region,
                year=year,
                source_id=src_ids[src_key],
                original_value=original,
                original_unit=exposure,
                confidence="low",
            )
            add_tags(conn, risk_id, list(tags))
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"nuclear: ingested {ingest(conn)} entries.")
