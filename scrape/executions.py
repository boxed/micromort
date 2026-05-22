"""State execution & political-killing mortality.

Covers both judicial executions in the modern era and large-scale political
killing campaigns. Some of the highest per-resident-year mortality figures
ever recorded sit in this category (Khmer Rouge, Stalin's Terror).
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source
from scrape._http import fetch

SOURCES = {
    "ai_executions": dict(
        name="Amnesty International — Death Penalty annual report 2024",
        url="https://www.amnesty.org/en/what-we-do/death-penalty/",
        publisher="Amnesty International",
        notes="Annual recorded judicial executions by country.",
    ),
    "wiki_purges": dict(
        name="Wikipedia — Great Purge / Cultural Revolution / Cambodian genocide",
        url="https://en.wikipedia.org/wiki/Great_Purge",
        publisher="Wikipedia",
        notes="Historical death tolls of state-sponsored political killing campaigns.",
    ),
}

# (source, slug, name, micromorts, exposure, region, year, tags, note, original)
ROWS = [
    # --- Modern judicial executions ---------------------------------------
    ("ai_executions", "us-modern-per-resident",
     "Judicial execution (US, per resident per year)",
     0.06, "per_year", "US", 2024,
     ("execution", "judicial"),
     "~20 executions/year recently / 333M = 0.06 per million per year.",
     "~20 per year / 333M"),
    ("ai_executions", "iran-2024-per-resident",
     "Judicial execution (Iran, per resident per year)",
     11.4, "per_year", "IR", 2024,
     ("execution", "judicial"),
     "~1,000 documented executions/year recently / 88M pop.",
     "~1,000 per year / 88M"),
    ("ai_executions", "china-modern-per-resident",
     "Judicial execution (China, per resident per year)",
     1.4, "per_year", "CN", 2024,
     ("execution", "judicial"),
     "Estimated ~2,000/year (Amnesty calls it 'thousands'; actual figure is a state secret) / 1.4B.",
     "~2,000 per year / 1.4B"),
    ("ai_executions", "saudi-arabia-2024-per-resident",
     "Judicial execution (Saudi Arabia, per resident per year)",
     8.0, "per_year", "SA", 2024,
     ("execution", "judicial"),
     "~290 executions in 2024 / 36M pop.",
     "~290 per year / 36M"),

    # --- Historical political killings (per resident, over campaign period)
    ("wiki_purges", "stalin-great-purge-1937-38",
     "Stalin's Great Purge (per Soviet resident, 1937-38 campaign)",
     4_100.0, "lifetime", "SU", 1938,
     ("execution", "political", "historical"),
     "~700,000 executed in 1937-38 / ~170M Soviet pop ≈ 4,100 µmt over the 2-year campaign.",
     "~700,000 / 170M"),
    ("wiki_purges", "cultural-revolution",
     "Cultural Revolution (per Chinese resident, 1966-76)",
     2_000.0, "lifetime", "CN", 1976,
     ("execution", "political", "historical"),
     "Estimated 1-2M deaths over the decade / ~750M pop ≈ 2,000 µmt lifetime exposure.",
     "~1.5M / 750M"),
    ("wiki_purges", "khmer-rouge",
     "Khmer Rouge (per Cambodian resident, 1975-79)",
     213_000.0, "lifetime", "KH", 1978,
     ("execution", "political", "historical", "genocide"),
     "~1.7M deaths from execution, starvation, forced labour, disease / ~8M pop = 21% mortality. "
     "One of the highest per-resident death tolls of any modern political event.",
     "~1.7M / 8M"),
    ("wiki_purges", "rwandan-genocide-1994",
     "Rwandan genocide (per Rwandan resident, 1994)",
     143_000.0, "lifetime", "RW", 1994,
     ("execution", "political", "historical", "genocide"),
     "~800,000 deaths in 100 days / ~5.6M pop ≈ 14% mortality.",
     "~800,000 / 5.6M"),
    ("wiki_purges", "holocaust",
     "Holocaust (per European Jewish resident, 1939-45)",
     633_000.0, "lifetime", "DE", 1945,
     ("execution", "political", "historical", "genocide"),
     "~6M Jewish deaths / ~9.5M pre-war European Jewish population ≈ 63% mortality.",
     "~6M / 9.5M"),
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
                slug=f"exec:{slug}",
                name=name,
                category="execution",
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
    print(f"executions: ingested {ingest(conn)} entries.")
