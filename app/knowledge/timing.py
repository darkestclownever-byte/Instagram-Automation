"""Posting-time benchmark data (audience local time) + niche adjustments.

Curves are a consensus built from public Reels studies:
  • Iconosquare (1.6M posts, 2026): weekend 8–11 pm strongest for Reels
  • Buffer (9.6M posts): evenings 6–11 pm, Thursday morning wins
  • Later (975k Reels): 00:00–06:00 off-peak window
  • Adobe Express (22k Reels): midnight / 3 am views, noon = most crowded hour
  • Instastatistics aggregate: morning + evening double peaks

Treat them as priors, not gospel — the app re-ranks them with your own
published-reel performance as soon as you have data.
"""
from __future__ import annotations

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# weight per hour (0–23), 1.0 = strongest benchmark window
HOUR_CURVE: dict[str, list[float]] = {
    "Mon": [0.42, 0.30, 0.28, 0.30, 0.34, 0.46, 0.72, 0.84, 0.78, 0.70,
            0.58, 0.62, 0.72, 0.64, 0.52, 0.55, 0.60, 0.68, 0.82, 0.92,
            0.96, 0.90, 0.72, 0.55],
    "Tue": [0.40, 0.28, 0.26, 0.28, 0.32, 0.44, 0.70, 0.86, 0.82, 0.74,
            0.62, 0.64, 0.74, 0.68, 0.56, 0.60, 0.66, 0.72, 0.84, 0.90,
            0.94, 0.98, 0.76, 0.58],
    "Wed": [0.40, 0.28, 0.26, 0.28, 0.32, 0.44, 0.68, 0.84, 0.80, 0.72,
            0.66, 0.78, 0.88, 0.76, 0.58, 0.60, 0.66, 0.74, 0.86, 0.92,
            0.96, 0.98, 0.74, 0.56],
    "Thu": [0.38, 0.26, 0.24, 0.26, 0.30, 0.42, 0.70, 0.92, 0.94, 0.98,
            0.68, 0.66, 0.70, 0.62, 0.54, 0.58, 0.64, 0.72, 0.82, 0.88,
            0.90, 0.84, 0.70, 0.54],
    "Fri": [0.36, 0.24, 0.22, 0.24, 0.28, 0.40, 0.62, 0.78, 0.76, 0.68,
            0.58, 0.56, 0.62, 0.64, 0.78, 0.86, 0.74, 0.66, 0.72, 0.80,
            0.82, 0.76, 0.68, 0.56],
    "Sat": [0.34, 0.24, 0.22, 0.22, 0.26, 0.34, 0.44, 0.52, 0.60, 0.72,
            0.86, 0.94, 0.86, 0.74, 0.62, 0.58, 0.58, 0.62, 0.70, 0.88,
            0.92, 0.84, 0.66, 0.48],
    "Sun": [0.36, 0.26, 0.22, 0.22, 0.26, 0.34, 0.44, 0.52, 0.62, 0.72,
            0.82, 0.92, 0.96, 0.86, 0.72, 0.62, 0.60, 0.64, 0.74, 0.90,
            0.94, 0.82, 0.64, 0.46],
}

# Where the competition is thickest (many reels published, so discovery is harder)
COMPETITION_PENALTY = {
    12: 0.10, 13: 0.06,          # noon is the single most crowded hour
    18: 0.02, 19: 0.03, 21: 0.03,  # evening rush
}
DAY_COMPETITION = {"Fri": 0.05, "Sat": 0.02}

# Per-niche shifts (hour → delta, day → delta)
NICHE_TIMING: dict[str, dict] = {
    "general": {"hours": {19: .02, 21: .02}, "days": {}, "note": "Broad lifestyle audience — evening double peak."},
    "fitness": {"hours": {5: .10, 6: .12, 7: .10, 18: .04, 20: .02},
                "days": {"Mon": .03, "Tue": .02}, "note": "Gym crowd 5–8 am aur post-work 6–8 pm active."},
    "health": {"hours": {6: .10, 7: .08, 21: .05}, "days": {}, "note": "Morning routine searches peak early."},
    "food": {"hours": {11: .06, 12: .10, 13: .06, 19: .08, 20: .06},
             "days": {"Sat": .04, "Sun": .04}, "note": "Lunch + dinner scroling windows."},
    "travel": {"hours": {10: .04, 11: .04, 19: .05, 20: .05},
               "days": {"Fri": .05, "Sat": .03}, "note": "Planning happens Fri–Sun."},
    "fashion": {"hours": {11: .05, 12: .05, 19: .05, 21: .05},
                "days": {"Wed": .03, "Sat": .03}, "note": "Midday + night outfit browsing."},
    "beauty": {"hours": {9: .05, 11: .05, 20: .05, 22: .03},
               "days": {}, "note": "Skincare routines get watched at night."},
    "business": {"hours": {8: .06, 9: .06, 18: .05, 20: .04},
                 "days": {"Mon": .05, "Tue": .04, "Wed": .02, "Sat": -.06, "Sun": -.05},
                 "note": "Weekday focus; weekend pe B2B reach girta hai."},
    "finance": {"hours": {8: .05, 9: .05, 19: .04, 21: .03},
                "days": {"Mon": .04, "Sun": .02, "Sat": -.03}, "note": "Money content weekdays better."},
    "tech": {"hours": {9: .05, 10: .05, 20: .05, 21: .04},
             "days": {"Tue": .03, "Thu": .03}, "note": "Work-hours browsing + late night."},
    "education": {"hours": {7: .06, 8: .05, 17: .05, 19: .05, 21: .05},
                  "days": {"Mon": .04, "Tue": .03, "Wed": .03}, "note": "Students pre-college + evening."},
    "motivation": {"hours": {6: .08, 7: .08, 8: .05, 21: .03},
                   "days": {"Mon": .06, "Sun": .02}, "note": "Monday morning mindset spike."},
    "entertainment": {"hours": {13: .03, 20: .05, 21: .06, 22: .05, 23: .03},
                      "days": {"Fri": .05, "Sat": .06, "Sun": .05}, "note": "Weekend nights = comedy prime time."},
    "music": {"hours": {20: .05, 21: .05, 22: .05, 23: .03},
              "days": {"Fri": .04, "Sat": .05}, "note": "Music discovery is a night habit."},
    "photography": {"hours": {17: .05, 18: .05, 19: .04, 20: .04},
                    "days": {"Sat": .04, "Sun": .03}, "note": "Golden-hour + evening browsing."},
    "gaming": {"hours": {21: .06, 22: .06, 23: .05, 0: .04},
               "days": {"Fri": .05, "Sat": .06}, "note": "Late-night lobbies."},
    "realestate": {"hours": {10: .05, 11: .05, 12: .03, 18: .04},
                   "days": {"Tue": .03, "Thu": .03, "Sun": .02}, "note": "Weekday decision windows."},
    "parenting": {"hours": {14: .04, 15: .04, 21: .05, 22: .03},
                  "days": {"Sat": .03, "Sun": .03}, "note": "Kids' nap time + after bedtime."},
    "devotion": {"hours": {5: .10, 6: .10, 7: .07, 18: .03},
                 "days": {"Sun": .05, "Tue": .03}, "note": "Early morning puja routine."},
}

# Off-peak (low competition) window — good for testing, per Later's Reels data
OFFPEAK_HOURS = {0: 0.05, 1: 0.04, 2: 0.04, 3: 0.05, 4: 0.05, 5: 0.04}

BENCHMARKS = [
    {"study": "Iconosquare", "sample": "1.58M posts / 8,136 accounts (2026)",
     "finding": "Weekend 8–11 pm Reels sabse strong (+7%); weekday 8 am–5 pm thoda kam."},
    {"study": "Buffer", "sample": "9.6M posts (2024–25)",
     "finding": "Evenings 6–11 pm; Thursday morning exception; Wed 12 pm & 6 pm top slots."},
    {"study": "Later", "sample": "975k Reels (2024)",
     "finding": "12 am–6 am low-competition window strong; Monday best day."},
    {"study": "Adobe Express", "sample": "22k Reels, top creators (2025)",
     "finding": "Midnight/3 am views highest; noon sabse crowded posting hour."},
    {"study": "Instagram platform docs", "sample": "Reels eligibility spec",
     "finding": "9:16 · 5–90s · H.264/AAC · ≤100 MB; API se 24h me 100 posts limit."},
]
