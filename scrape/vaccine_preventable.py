"""Vaccine-preventable diseases — death risk per infection / case if you are
*not* protected.

This category is the deliberate counterpart to the `vaccine` category: each
disease here is one a vaccine prevents, expressed per_event so you can stand
the disease risk (this category) next to the vaccine risk (the `vaccine`
category) and compare them directly. The headline comparison the data is built
for is COVID-19 disease vs. COVID-19 vaccination.

Values are estimated deaths per infection/case in an unvaccinated person.
COVID-19 figures are pre-vaccine infection-fatality estimates and are strongly
age-dependent, so several ages are listed individually.

Sources: WHO and CDC disease fact sheets / Pink Book chapters; COVID-19
infection-fatality estimates from the Wikipedia micromort table (Dec 2020) and
the Levin et al. (2020) / O'Driscoll et al. (2021) age-stratified IFR
meta-analyses.
"""
from __future__ import annotations

import datetime as dt

from micromort.db import add_tags, transaction, upsert_risk, upsert_source

SOURCES = {
    "covid_ifr": dict(
        name="COVID-19 infection-fatality rate (age-stratified meta-analyses)",
        url="https://www.nature.com/articles/s41586-020-2918-0",
        publisher="Levin et al. 2020 / O'Driscoll et al. 2021 / Wikipedia micromort table",
        notes="Pre-vaccine, pre-Omicron infection-fatality estimates.",
    ),
    "who_yellow_fever": dict(
        name="WHO — Yellow fever fact sheet",
        url="https://www.who.int/news-room/fact-sheets/detail/yellow-fever",
        publisher="World Health Organization",
    ),
    "who_measles": dict(
        name="WHO — Measles fact sheet",
        url="https://www.who.int/news-room/fact-sheets/detail/measles",
        publisher="World Health Organization",
    ),
    "cdc_pinkbook": dict(
        name="CDC Pink Book — Vaccine-preventable diseases",
        url="https://www.cdc.gov/pinkbook/hcp/table-of-contents/index.html",
        publisher="US CDC",
    ),
    "wiki_smallpox": dict(
        name="Wikipedia — Smallpox",
        url="https://en.wikipedia.org/wiki/Smallpox",
        publisher="Wikipedia",
    ),
    "cdc_flu": dict(
        name="CDC — Disease burden of influenza",
        url="https://www.cdc.gov/flu/about/burden/index.html",
        publisher="US CDC",
    ),
}

# (slug, name, micromorts, source_key, original_value, tags, note)
ROWS = [
    # --- COVID-19: pairs against the COVID vaccine entries ----------------
    ("covid-avg", "COVID-19 (per infection, all-ages avg, pre-vaccine)",
     5_000.0, "covid_ifr", "~0.5% IFR", ("covid",),
     "Population-average pre-vaccine infection-fatality ≈0.5–1%; compare ~0.1–2.9 µmt/dose for the vaccines."),
    ("covid-age10", "COVID-19 infection, age 10",
     20.0, "covid_ifr", "Dec 2020 estimate", ("covid",),
     "Per infection, age 10, pre-vaccine."),
    ("covid-age25", "COVID-19 infection, age 25",
     100.0, "covid_ifr", "Dec 2020 estimate", ("covid",),
     "Per infection, age 25, pre-vaccine."),
    ("covid-age55", "COVID-19 infection, age 55",
     4_000.0, "covid_ifr", "Dec 2020 estimate", ("covid",),
     "Per infection, age 55, pre-vaccine."),
    ("covid-age65", "COVID-19 infection, age 65",
     14_000.0, "covid_ifr", "Dec 2020 estimate", ("covid",),
     "Per infection, age 65, pre-vaccine."),
    ("covid-age75", "COVID-19 infection, age 75",
     46_000.0, "covid_ifr", "Dec 2020 estimate", ("covid",),
     "Per infection, age 75, pre-vaccine."),
    ("covid-age85", "COVID-19 infection, age 85",
     150_000.0, "covid_ifr", "Dec 2020 estimate", ("covid",),
     "Per infection, age 85, pre-vaccine."),

    # --- Smallpox: pairs against the smallpox vaccine ---------------------
    ("smallpox", "Smallpox (Variola major, per case, pre-eradication)",
     300_000.0, "wiki_smallpox", "~30% case-fatality", ("historical", "eradicated"),
     "Average CFR ~30% before eradication (1980)."),

    # --- Yellow fever: pairs against the yellow fever vaccine -------------
    ("yellow-fever", "Yellow fever (per symptomatic case)",
     75_000.0, "who_yellow_fever", "~7.5% of symptomatic cases", ("travel",),
     "~15% of symptomatic cases enter the toxic phase, ~half of those die (toxic-phase CFR 30–50%)."),

    # --- MMR trio: pairs against the MMR vaccine --------------------------
    ("measles-hic", "Measles (per case, high-income setting)",
     1_000.0, "who_measles", "~0.1% case-fatality", (),
     "≈0.1% CFR with modern supportive care."),
    ("measles-lic", "Measles (per case, low-income/unvaccinated setting)",
     100_000.0, "who_measles", "~10% case-fatality", (),
     "5–15% CFR in vulnerable populations without care."),
    ("mumps", "Mumps (per case)",
     100.0, "cdc_pinkbook", "~1 in 10,000 cases", (),
     "Death is rare, almost always via mumps encephalitis."),
    ("rubella", "Rubella (per case)",
     50.0, "cdc_pinkbook", "very low direct CFR", (),
     "Rubella itself rarely kills; the real danger is congenital rubella syndrome when "
     "a pregnant woman is infected, which is not captured by this per-case figure."),

    # --- Influenza: pairs against the flu vaccine -------------------------
    ("influenza", "Influenza (seasonal, per symptomatic case)",
     1_000.0, "cdc_flu", "~0.1% case-fatality", (),
     "Seasonal-average ≈0.1%; strongly age-dependent — far higher in the elderly, far lower in children."),

    # --- Other classic vaccine-preventable diseases ----------------------
    ("polio", "Poliomyelitis (paralytic case)",
     50_000.0, "cdc_pinkbook", "2–10% case-fatality", (),
     "Paralytic polio CFR 2–10% (higher for bulbar disease); midpoint shown."),
    ("tetanus", "Tetanus (per case, no medical care)",
     500_000.0, "cdc_pinkbook", "~50% case-fatality", (),
     "Generalised tetanus CFR ≈50% without modern care; ~10% with intensive care."),
    ("diphtheria", "Diphtheria (per case)",
     70_000.0, "cdc_pinkbook", "5–10% case-fatality", (),
     "Respiratory diphtheria CFR 5–10%, higher in the very young and old."),
    ("pertussis-infant", "Pertussis / whooping cough (infant case)",
     10_000.0, "cdc_pinkbook", "~1% of infant cases", (),
     "Case-fatality ~1% in unvaccinated infants under 1 year; negligible in healthy adults."),
]


def ingest(conn) -> int:
    today = dt.date.today().isoformat()
    src_ids: dict[str, int] = {}
    for key, meta in SOURCES.items():
        src_ids[key] = upsert_source(conn, accessed_at=today, **meta)

    n = 0
    with transaction(conn):
        for slug, name, micromorts, src_key, original_value, tags, note in ROWS:
            risk_id = upsert_risk(
                conn,
                slug=f"vpd:{slug}",
                name=name,
                category="vaccine-preventable",
                micromorts=micromorts,
                exposure="per_event",
                exposure_detail=note,
                source_id=src_ids[src_key],
                original_value=original_value,
                original_unit="deaths per infection/case",
                confidence="medium",
            )
            add_tags(conn, risk_id, ["vaccine-preventable", *tags])
            n += 1
    return n


if __name__ == "__main__":
    from micromort.db import connect, init_schema
    conn = connect()
    init_schema(conn)
    print(f"vaccine_preventable: ingested {ingest(conn)} entries.")
