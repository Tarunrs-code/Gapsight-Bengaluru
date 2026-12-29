"""Transparent keyword triage. It SUGGESTS a priority; an officer decides.

This is a rule-based baseline, not a trained model. It is isolated here so a
real classifier can replace `suggest_priority` later without touching routes.
"""

CATEGORIES = [
    "Roads & potholes", "Water supply", "Sewage & drainage", "Garbage & sanitation",
    "Streetlights & electricity", "Healthcare facility", "School / education",
    "Public toilets", "Parks & public spaces", "Footpaths & encroachment", "Other",
]

HIGH_TERMS = ("fire", "exposed wire", "live wire", "electrocut", "collapse", "open manhole",
              "sewage overflow", "flood", "injur", "accident", "contaminat", "no water for",
              "dangerous", "danger", "emergency", "outbreak", "dead")
MEDIUM_TERMS = ("broken", "damaged", "blocked", "overflow", "outage", "leak", "unsafe",
                "pothole", "not working", "stagnant", "stink", "mosquito", "garbage pile", "dark")


def suggest_priority(description, category=""):
    text = (description + " " + category).lower()
    hits_high = [t for t in HIGH_TERMS if t in text]
    hits_med = [t for t in MEDIUM_TERMS if t in text]
    if hits_high:
        return "HIGH", hits_high
    if hits_med:
        return "MEDIUM", hits_med
    return "LOW", []
