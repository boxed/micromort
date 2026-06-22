"""Two-level hierarchy mapping each `risks.category` to a parent group.

Mirrors `categoryGroups` in `src/Main.elm`. Used by `export.py` to attach a
`group` field to every risk in the JSON payload — handy for any consumer
that wants the hierarchy without re-implementing the mapping.
"""
from __future__ import annotations

GROUPS: list[tuple[str, list[str]]] = [
    ("Baselines",
     ["baseline today", "baseline 1700s", "baseline 1800s", "baseline 1900s",
      "baseline hunter-gatherer"]),
    ("Health & Medicine",
     ["disease", "cancer", "cardiovascular", "infectious", "pandemic",
      "childbirth", "pediatric", "surgery", "medical", "vaccine",
      "vaccine-preventable", "radiation"]),
    ("Lifestyle",
     ["lifestyle", "drugs", "food"]),
    ("Sports & Recreation",
     ["sports", "martial arts", "climbing", "motor sport", "parachute", "activity"]),
    ("Transport",
     ["transport", "aviation", "space"]),
    ("Environment & Hazards",
     ["environmental", "weather", "animal", "pollution", "falls", "drowning",
      "nuclear", "stampede"]),
    ("Violence & Conflict",
     ["violence", "suicide", "war", "terrorism", "execution", "femicide", "police"]),
    ("Work",
     ["occupation"]),
    ("Future",
     ["future"]),
]

CATEGORY_TO_GROUP: dict[str, str] = {
    cat: group
    for group, cats in GROUPS
    for cat in cats
}


def group_for(category: str) -> str:
    """Return the parent group for a category, or 'Other' if unmapped."""
    return CATEGORY_TO_GROUP.get(category, "Other")
